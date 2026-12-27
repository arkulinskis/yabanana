"""Songs: the stage (random songs for the home page), reading a song, the writer's studio (create, save, publish,
remix, delete), charts, writer profiles and the Bunch (songs you upvoted).

Visibility: a published song that isn't hidden is public. Drafts and hidden songs are seen only by their owner
(and admins). Never return emails: authors are {id, name, scene}.
"""
import random
import re
from collections import Counter
import datetime as dt

import anvil.server
from anvil.tables import app_tables
import anvil.tables as tables
import anvil.tables.query as q

from . import common as C
from . import DemoData
from . import Merge

SCENES = ("rap", "poetry", "pop")
# Beat keys (web/pages/_beats.html defines the sound) -> default tempo. Any beat works in any scene.
BEATS = {"boombap": 90, "trap": 140, "drill": 142, "lofi": 78, "fourfloor": 120, "ballad": 72, "dembow": 96, "disco": 116,
         "iambic": 96, "trochaic": 104, "dactyl": 92, "anapest": 100}
# The mood packs (theme/assets/yb-beats.js YB.PACKS). Everyone may listen; the PAID ones go into a song with lifetime access.
PACKS = {"after": {"nightbus": 84, "velvet": 98, "rooftop": 92, "candle": 58},
         "block": {"sunbounce": 104, "brasslane": 96, "skatefunk": 112, "jumprope": 126},
         "thunder": {"undertow": 136, "ironworks": 148, "wolfmoon": 76, "lastlight": 88}}
PAID_PACKS = ("block", "thunder")
PAID_BEATS = {k for p in PAID_PACKS for k in PACKS[p]}
for _p in PACKS.values():
    BEATS.update(_p)
LANGS = ("en", "fr")  # songs.lang: which rhymes and syllable rules; empty = the browser looks at the words
DEFAULT_BEAT = {"rap": "boombap", "pop": "fourfloor", "poetry": "iambic"}
BARS_PER_LINE = {"dactyl": 2}  # beats whose line spans two bars (`lines` in theme/assets/yb-beats.js)
ASK_MAX = 140  # "Ask your reviewers": the writer's one question, pinned on the song page
LONELY = 6  # songs in the Stage's "Waiting for a first review" rail
ACTIVE_REVIEWER = dt.timedelta(days=14)  # writers who reviewed someone in this window go first in that rail
KINDS = ("Intro", "Verse", "Pre-chorus", "Chorus", "Hook", "Bridge", "Outro", "Stanza", "Couplet", "Refrain", "Spoken")
MOODS = ("Hype", "Defiant", "Tender", "Heartbroken", "Dreamy", "Nostalgic", "Playful", "Dark", "Hopeful")
# Review criteria per scene (r1, r2, r3).
CRITERIA = {"rap": ["Flow", "Wordplay", "Punch"], "poetry": ["Rhythm", "Imagery", "Resonance"],
            "pop": ["Hook", "Story", "Singability"]}
PROMOS_PER_WEEK = 3
WEEK = dt.timedelta(days=7)
BIN = "trash"  # songs.status of a deleted song: kept BIN_DAYS for its owner only, then gone for good
BIN_DAYS = 30
SEC_MAX, SONG_MAX, SECS_MAX = 3000, 12000, 24
SEC_ID = re.compile(r"^[a-z0-9]{1,16}$")


# ----------------------------------------------------------------------------------------------- helpers
def author(u):
    if u is None:
        return {"id": None, "name": "A former writer", "scene": ""}
    return {"id": u.get_id(), "name": C.name_of(u), "scene": u["scene"] or ""}


def lines_of(sections):
    out = []
    for s in sections or []:
        out += [ln.strip() for ln in (s.get("text") or "").split("\n") if ln.strip()]
    return out


def is_public(r):
    return r is not None and r["status"] == "published" and not r["hidden"]


def can_see(r, me):
    if r is None or r["status"] == BIN:
        return False
    return is_public(r) or (me is not None and (can_write(r, me) or C.is_admin(me)))


# ---- the people of a song: its owner, and co-writers (Together.py; table song_writers, songs.co = "has some")
def writer_rows(r):
    """Everyone invited in, also people who left (their lines keep their name)."""
    t = C.table("song_writers") if C.col(r, "co", False) else None
    return [w for w in t.search(song=r) if w["user"] is not None] if t is not None else []


def can_write(r, me):
    """May this person open and change the song in the studio?"""
    return me is not None and (r["owner"] == me or any(w["user"] == me and not w["left"] for w in writer_rows(r)))


def wrote(r, me):
    """Is this (also) their song? They can't upvote, review or promote it, also after leaving."""
    return me is not None and (r["owner"] == me or any(w["user"] == me for w in writer_rows(r)))


def guest_name(by):
    """A friend's name on lines that came through "Verse for a friend" (Friend.py): by = "guest:Leo", or "guest:" when the
    friend didn't want their name on the song."""
    return (by[6:] or "a friend") if by.startswith("guest:") else ""


def co_authors(r):
    """The names next to the owner's: co-writers, people who left but still have lines in the song, and friends who sent
    lines and said their name may be on it."""
    rows = writer_rows(r)
    ids = {i for s in (r["sections"] or []) for b in (s.get("by") or []) for i in b.split("+")}
    return [author(w["user"]) for w in rows if w["user"] != r["owner"] and (not w["left"] or w["user"].get_id() in ids)] + [
        {"id": None, "name": i[6:], "scene": ""} for i in sorted(ids) if i.startswith("guest:") and i[6:]]


def public_songs(scene=None):
    kw = {"status": "published", "hidden": False}
    if scene in SCENES:
        kw["scene"] = scene
    return app_tables.songs.search(**kw)


def my_upvoted(me):
    if me is None:
        return set()
    return {u["song"].get_id() for u in app_tables.upvotes.search(user=me) if u["song"] is not None}


def boosts_by_song():
    """song id -> promotions in the last 7 days."""
    cut = C.now() - WEEK
    return Counter(p["song"].get_id() for p in app_tables.promotions.search(created=q.greater_than(cut)) if p["song"] is not None)


def song_dict(r, me, upvoted=None, full=False, boosts=None):
    sections = r["sections"] or []
    lines = lines_of(sections)
    mine = me is not None and r["owner"] == me
    remix = r["remix_of"]
    d = {"id": r.get_id(), "title": r["title"] or "Untitled", "scene": r["scene"] or "rap", "mood": r["mood"] or "",
         "beat": r["beat"] or DEFAULT_BEAT.get(r["scene"], "boombap"), "bpm": r["bpm"], "bars_per_line": r["bars_per_line"] or 1,
         "excerpt": lines[:4], "lines": len(lines), "status": r["status"], "created": C.iso(r["created"]),
         "updated": C.iso(r["updated"]), "published": C.iso(r["published"]), "author": author(r["owner"]),
         "upvotes": r["upvotes"] or 0, "upvoted": bool(upvoted and r.get_id() in upvoted), "mine": mine,
         "review_count": r["review_count"] or 0, "rating": r["rating"], "featured": bool(r["featured"]),
         "with": co_authors(r), "hidden": bool(r["hidden"]), "demo": bool(r["is_demo"]), "ask": C.col(r, "ask", ""),
         "remix_of": ({"id": remix.get_id(), "title": remix["title"], "author": author(remix["owner"])}
                      if remix is not None and can_see(remix, me) else None)}
    if boosts is not None:
        d["boosts"] = boosts.get(r.get_id(), 0)
    if full:
        d["sections"] = [{"kind": s.get("kind") or "Verse", "text": s.get("text") or ""} for s in sections]
        d["rev"] = C.col(r, "rev", 0)
        d["lang"] = C.col(r, "lang", "")
    return d


def song_or_fail(song_id, me):
    r = C.row_by_id(app_tables.songs, song_id)
    return r if can_see(r, me) else None


def promos_left(me):
    if me is None:
        return 0
    used = len(app_tables.promotions.search(user=me, created=q.greater_than(C.now() - WEEK)))
    return max(0, PROMOS_PER_WEEK - used)


def recount(song):
    """Refresh the counts stored on a song (upvotes, reviews, average rating)."""
    song["upvotes"] = len(app_tables.upvotes.search(song=song))
    revs = app_tables.reviews.search(song=song)
    song["review_count"] = len(revs)
    song["rating"] = round(sum((v["r1"] + v["r2"] + v["r3"]) / 3.0 for v in revs) / len(revs), 2) if len(revs) else None


def delete_children(song):
    extra = [C.table(n) for n in ("challenge_entries", "song_writers", "song_versions", "friend_verses")]
    for t in [app_tables.upvotes, app_tables.reviews, app_tables.promotions, app_tables.reports] + extra:
        if t is None:
            continue
        for row in t.search(song=song):
            row.delete()
    for child in app_tables.songs.search(remix_of=song):
        child["remix_of"] = None


# ----------------------------------------------------------------------------------------------- the stage (home)
@anvil.server.callable
def get_stage(scene=None):
    """Home page: random songs, the spotlight (staff picks + songs members promoted this week), fresh drops."""
    DemoData.ensure_loaded()
    me = C.me()
    up = my_upvoted(me)
    rows = list(public_songs(scene))
    boosts = boosts_by_song()
    pool = list(public_songs())
    latest = {}
    for p in app_tables.promotions.search(created=q.greater_than(C.now() - WEEK)):
        if p["song"] is not None:
            k = p["song"].get_id()
            latest[k] = max(latest.get(k) or p["created"], p["created"])
    spot = [r for r in pool if r["featured"] or boosts.get(r.get_id())]
    # staff picks first, then the most promoted, then the most recently promoted
    spot.sort(key=lambda r: (bool(r["featured"]), boosts.get(r.get_id(), 0), C.iso(latest.get(r.get_id())) or ""), reverse=True)
    fresh = sorted(pool, key=lambda r: r["published"] or r["created"], reverse=True)[:6]
    writers = {r["owner"].get_id() for r in pool if r["owner"] is not None}
    from . import Follows
    from . import Challenges
    weeks = Challenges.weeks_by_song()
    return {"songs": Challenges.tag([song_dict(r, me, up) for r in random.sample(rows, min(12, len(rows)))], weeks),
            "spotlight": Challenges.tag([song_dict(r, me, up, boosts=boosts) for r in spot[:8]], weeks),
            "fresh": [song_dict(r, me, up) for r in fresh],
            "lonely": Challenges.tag([song_dict(r, me, up) for r in lonely_songs(pool, me)], weeks),
            "following": [song_dict(r, me, up) for r in Follows.songs(me, pool)],
            "counts": {"songs": len(pool), "writers": len(writers),
                       "upvotes": sum((r["upvotes"] or 0) for r in pool)},
            "promos_left": promos_left(me),
            "challenge": Challenges.summary(me)}


def lonely_songs(pool, me):
    """Public songs nobody has reviewed yet (never the caller's own): writers who reviewed someone else in the last
    14 days first (give to get), then the newest."""
    cut = C.now() - ACTIVE_REVIEWER
    givers = {v["author"].get_id() for v in app_tables.reviews.search(created=q.greater_than(cut)) if v["author"] is not None}
    rows = [r for r in pool if not (r["review_count"] or 0) and not wrote(r, me)]
    rows.sort(key=lambda r: (r["owner"] is not None and r["owner"].get_id() in givers, C.iso(r["published"] or r["created"]) or ""),
              reverse=True)
    return rows[:LONELY]


@anvil.server.callable
def shuffle(scene=None, count=12):
    """Another random handful (the Shuffle button, the landing page)."""
    DemoData.ensure_loaded()
    me = C.me()
    up = my_upvoted(me)
    rows = list(public_songs(scene))
    count = max(1, min(int(count or 12), 24)) if isinstance(count, (int, float)) else 12
    return {"songs": [song_dict(r, me, up) for r in random.sample(rows, min(count, len(rows)))]}


# ----------------------------------------------------------------------------------------------- one song
def review_dict(v, me):
    return {"id": v.get_id(), "author": author(v["author"]), "r": [v["r1"], v["r2"], v["r3"]], "text": v["text"] or "",
            "fav_line": v["fav_line"] or "", "rework_line": C.col(v, "rework_line", ""), "created": C.iso(v["created"]),
            "mine": me is not None and v["author"] == me, "can_delete": me is not None and (v["author"] == me or C.is_admin(me))}


@anvil.server.callable
def get_song(song_id):
    me = C.me()
    r = song_or_fail(song_id, me)
    if r is None:
        return C.fail("This song isn't here. It may be a draft, or it was removed.")
    up = my_upvoted(me)
    revs = sorted(app_tables.reviews.search(song=r), key=lambda v: v["created"], reverse=True)
    mine = wrote(r, me)
    my_review = next((v for v in revs if me is not None and v["author"] == me), None)
    boosts = boosts_by_song()
    promoted = me is not None and len(app_tables.promotions.search(song=r, user=me, created=q.greater_than(C.now() - WEEK))) > 0
    more = [x for x in public_songs() if x["owner"] == r["owner"] and x != r][:4]
    favs = Counter(v["fav_line"] for v in revs if v["fav_line"])
    from . import Challenges
    return C.ok(song=song_dict(r, me, up, full=True, boosts=boosts), can_edit=can_write(r, me), criteria=CRITERIA.get(r["scene"], CRITERIA["rap"]),
                fav_counts=dict(favs), challenge=Challenges.song_info(r),
                reviews=[review_dict(v, me) for v in revs],
                my_review=review_dict(my_review, me) if my_review else None,
                can_review=me is not None and not mine and is_public(r),
                can_promote=me is not None and not mine and is_public(r) and not promoted,
                promoted=promoted, promos_left=promos_left(me),
                remixes=len([x for x in app_tables.songs.search(remix_of=r) if is_public(x)]),
                more=[song_dict(x, me, up) for x in more],
                reported=me is not None and len(app_tables.reports.search(song=r, user=me)) > 0)


# ----------------------------------------------------------------------------------------------- the studio
def clean_sections(sections, cut=True):
    """cut=False: a merge's base, which only gets compared (two writers together can go a little over the limits)."""
    out, total = [], 0
    for s in (sections if isinstance(sections, list) else [])[:SECS_MAX if cut else 99]:
        if not isinstance(s, dict):
            continue
        kind = s.get("kind") if s.get("kind") in KINDS else "Verse"
        text = C.text(s.get("text"), SEC_MAX if cut else 99999, multiline=True)
        total += len(text)
        if cut and total > SONG_MAX:
            break
        out.append({"kind": kind, "text": text})
        if isinstance(s.get("id"), str) and SEC_ID.match(s["id"]):
            out[-1]["id"] = s["id"]
    return out


def too_long(sections):
    """clean_sections cuts what doesn't fit. Say so instead of cutting someone's words without a word."""
    secs = [s for s in (sections if isinstance(sections, list) else []) if isinstance(s, dict)]
    sizes = [len(str(s.get("text") or "")) for s in secs]
    if len(secs) > SECS_MAX:
        return "A song can have %d sections. This one has %d." % (SECS_MAX, len(secs))
    if sizes and max(sizes) > SEC_MAX:
        return "One section is %d characters long; the most is %d. Split it in two and it will save." % (max(sizes), SEC_MAX)
    if sum(sizes) > SONG_MAX:
        return "This song is %d characters long; the most is %d. Continue in a second song." % (sum(sizes), SONG_MAX)
    return ""


@anvil.server.callable(require_user=True)
def my_songs():
    me = C.require_user()
    mine, binned = [], []
    for r in list(app_tables.songs.search(owner=me)):
        (binned if r["status"] == BIN else mine).append(r)
    t = C.table("song_writers")
    if t is not None:
        mine += [w["song"] for w in t.search(user=me, left=False) if w["song"] is not None and w["song"]["status"] != BIN]
    rows = sorted(mine, key=lambda r: r["updated"] or r["created"], reverse=True)
    up = my_upvoted(me)
    now, bin_ = C.now(), []
    for r in binned:
        left = BIN_DAYS - (now - C.aware(r["updated"] or r["created"])).days
        if left <= 0:
            delete_children(r)
            r.delete()
        else:
            bin_.append({"id": r.get_id(), "title": r["title"] or "Untitled", "scene": r["scene"] or "rap", "days": left,
                         "lines": len(lines_of(r["sections"]))})
    from . import Challenges
    songs = Challenges.tag([song_dict(r, me, up) for r in rows])
    return {"songs": songs, "bin": bin_, "challenge": Challenges.summary(me), "totals": {"published": len([s for s in songs if s["status"] == "published"]),
                                       "drafts": len([s for s in songs if s["status"] != "published"]),
                                       "upvotes": sum(s["upvotes"] for s in songs),
                                       "reviews": sum(s["review_count"] for s in songs)}}


@anvil.server.callable(require_user=True)
def create_song(scene="rap", title=None, sections=None):
    me = C.require_user()
    if C.rate_limited("create_song", 30, 3600):
        return C.fail("That's a lot of new songs in one hour. Finish one first?")
    scene = scene if scene in SCENES else (me["scene"] if me["scene"] in SCENES else "rap")
    start = clean_sections(sections) or [{"kind": "Stanza" if scene == "poetry" else "Verse", "text": ""}]
    r = app_tables.songs.add_row(owner=me, title=C.text(title, 80) or "Untitled", scene=scene, mood="",
                                 beat=DEFAULT_BEAT[scene], bpm=BEATS[DEFAULT_BEAT[scene]], bars_per_line=1,
                                 sections=start, status="draft", created=C.now(), updated=C.now(), published=None,
                                 upvotes=0, review_count=0, rating=None, featured=False, hidden=False, is_demo=False)
    return C.ok(song=song_dict(r, me, set(), full=True))


@anvil.server.callable(require_user=True)
def get_draft(song_id):
    """The studio's copy of a song: its owner and co-writers only."""
    me = C.require_user()
    r = C.row_by_id(app_tables.songs, song_id)
    if r is not None and r["owner"] == me and r["status"] == BIN:
        return C.fail("This song is in the bin. Bring it back from the bottom of your notebook.")
    if r is None or r["status"] == BIN or not can_write(r, me):
        return C.fail("You can only edit your own songs.")
    from . import Challenges, Friend, Together
    d = song_dict(r, me, my_upvoted(me), full=True)
    d["sections"] = Merge.with_ids(r["sections"])
    d["together"] = Together.info(r, me)
    d["friend"] = Friend.waiting(r) if r["owner"] == me else 0
    d["challenge"] = Challenges.draft_info(r)
    return C.ok(song=d)


FIELDS = ("title", "scene", "mood", "beat", "bpm", "bars_per_line")


def _changes(data):
    """The checked columns from what the browser sent (only the fields it sent)."""
    ch = {}
    if "title" in data:
        ch["title"] = C.text(data["title"], 80) or "Untitled"
    if data.get("scene") in SCENES:
        ch["scene"] = data["scene"]
    if "mood" in data:
        ch["mood"] = data["mood"] if data["mood"] in MOODS else ""
    if data.get("beat") in BEATS:
        ch["beat"] = data["beat"]
    if "bpm" in data:
        try:
            ch["bpm"] = max(50, min(180, int(data["bpm"])))
        except (TypeError, ValueError):
            pass
    if data.get("lang") in LANGS:
        ch["lang"] = data["lang"]
    if "bars_per_line" in data:
        ch["bars_per_line"] = 2 if data["bars_per_line"] == 2 else (0.5 if data["bars_per_line"] == 0.5 else 1)
    return ch


def desk(r):
    """What an open editor needs to catch up: the words, the settings, the revision."""
    d = {k: r[k] for k in FIELDS}
    d.update(sections=Merge.with_ids(r["sections"]), rev=C.col(r, "rev", 0), ask=C.col(r, "ask", ""), lang=C.col(r, "lang", ""),
             status=r["status"])
    return d


@tables.in_transaction
def _store(song_id, me, ch, mine, base):
    """Read, merge and write in one transaction, so two saves at the same moment can't overwrite each other.
    Returns an error text or {desk, clashes, before, cut}."""
    r = app_tables.songs.get_by_id(song_id)
    if r is None or r["status"] == BIN:
        return "This song was deleted. Your words are still on this screen: copy them if you need them."
    if not can_write(r, me):  # taken off the song a moment ago
        return "You're not writing on this song any more. Your words are still on this screen: copy what you need."
    ch = dict(ch)  # Anvil may run this function again after a conflict: never change what came in
    late = {k: ch.pop(k) for k in ("ask", "lang") if k in ch}  # columns the live database may not have yet
    before, clashes = Merge.with_ids(r["sections"]), 0
    if mine is not None:
        mine = mine or [{"kind": "Verse", "text": ""}]
        mine = Merge.with_ids(mine)
        new, clashes = Merge.merge_sections(before if base is None else Merge.with_ids(base), mine, before, me.get_id())
        new = new or [{"id": "s0", "kind": "Verse", "text": "", "by": [""]}]
        if r["status"] == "published" and len(lines_of(new)) < 2:
            return "A published song needs at least two lines. Unpublish it first to clear it."
        ch["sections"] = new
    r.update(updated=C.now(), **ch)
    for k, v in late.items():
        C.set_col(r, k, v)
    C.set_col(r, "rev", (C.col(r, "rev", 0) or 0) + 1)
    return {"desk": desk(r), "clashes": clashes, "before": before}


@anvil.server.callable(require_user=True)
def save_song(song_id, data, base=None):
    """Save from the studio. data = the fields that changed; base = the sections as this browser last got them from the
    server: words saved meanwhile by a co-writer (or your other device) are merged in line by line (Merge.py), and the
    reply's `desk` is the song as it is now stored."""
    me = C.require_user()
    r = C.row_by_id(app_tables.songs, song_id)
    if r is None or not can_write(r, me):
        return C.fail("You can only edit your own songs.")
    if not isinstance(data, dict):
        return C.fail("Nothing to save.")
    mine = None
    if "sections" in data:
        problem = too_long(data["sections"])
        if problem:
            return C.fail(problem)
        mine = clean_sections(data["sections"])
    ch = _changes(data)
    if "ask" in data:
        ch["ask"] = C.text(data["ask"], ASK_MAX)
    kept_out = ch.get("beat") in PAID_BEATS and ch["beat"] != r["beat"] and not pack_open(r, me)
    if kept_out:  # the words are still saved; only the beat stays what it was
        for k in ("beat", "bpm", "bars_per_line"):
            ch.pop(k, None)
    done = C.again(_store, song_id, me, ch, mine, clean_sections(base, cut=False) if isinstance(base, list) else None)
    if isinstance(done, str):
        return C.fail(done)
    r = app_tables.songs.get_by_id(song_id)
    if r is None:
        return C.fail("This song was deleted a moment ago.")
    if mine is not None:
        from . import Drafts
        try:
            Drafts.after_save(r, me, done["before"])
        except Exception as e:  # the song itself is saved: a dated copy that didn't work out must not say otherwise
            print("Draft after save failed: %r" % (e,))
    return C.ok(saved=C.iso(r["updated"]), desk=done["desk"], clashes=done["clashes"], beat_locked=kept_out)


def pack_open(r, me):
    """May this song take a beat from a paid pack? The owner's lifetime access or the caller's own."""
    from . import Lifetime
    return Lifetime.unlocked(r["owner"]) or Lifetime.unlocked(me)


@tables.in_transaction
def _move(song_id, me, was, **changes):
    """Change the status of your own song, if it is still in one of the states `was` when it happens."""
    r = app_tables.songs.get_by_id(song_id)
    if r is None or r["owner"] != me or r["status"] not in was:
        return False
    if changes.get("status") == "published":
        if len(lines_of(r["sections"])) < 2:
            return False
        changes["published"] = r["published"] or C.now()
    r.update(**changes)
    return True


@anvil.server.callable(require_user=True)
def set_published(song_id, flag):
    me = C.require_user()
    r = C.row_by_id(app_tables.songs, song_id)
    if r is not None and r["owner"] != me and can_write(r, me):
        return C.fail("Only %s can share this song or take it down." % C.name_of(r["owner"]))
    if r is None or r["owner"] != me or r["status"] == BIN:
        return C.fail("You can only publish your own songs.")
    if flag:
        if len(lines_of(r["sections"])) < 2:
            return C.fail("Write at least two lines before you share it.")
        if (r["title"] or "Untitled") == "Untitled":
            return C.fail("Give your song a title before you share it.")
        if not C.again(lambda: _move(song_id, me, ("draft", "published"), status="published")):
            return C.fail("This song changed a moment ago. Look at it once more, then share it.")
        from . import Drafts
        Drafts.keep(app_tables.songs.get_by_id(song_id), me, "shared")
    elif not C.again(lambda: _move(song_id, me, ("draft", "published"), status="draft")):
        return C.fail("This song was deleted a moment ago.")
    return C.ok(status="published" if flag else "draft")


@anvil.server.callable(require_user=True)
def trash_song(song_id):
    """Your own song goes in the bin: off the Stage at once, back with restore_song for BIN_DAYS days."""
    me = C.require_user()
    r = C.row_by_id(app_tables.songs, song_id)
    if r is None or r["owner"] != me:
        return C.fail("You can only delete your own songs.")
    C.again(lambda: _move(song_id, me, ("draft", "published"), status=BIN, updated=C.now()))
    return C.ok(days=BIN_DAYS)


@anvil.server.callable(require_user=True)
def restore_song(song_id):
    me = C.require_user()
    r = C.row_by_id(app_tables.songs, song_id)
    if r is None or r["owner"] != me or r["status"] != BIN:
        return C.fail("That song isn't in your bin any more.")
    C.again(lambda: _move(song_id, me, (BIN,), status="draft", updated=C.now()))
    return C.ok()


@anvil.server.callable(require_user=True)
def export_songs():
    """Everything in your notebook as one text file (never locked: they are your words)."""
    me = C.require_user()
    rows = [r for r in app_tables.songs.search(owner=me) if r["status"] != BIN]
    t = C.table("song_writers")
    rows += [w["song"] for w in t.search(user=me, left=False) if w["song"] is not None and w["song"]["status"] != BIN] if t is not None else []
    out = ["Yabanana notebook of %s" % C.name_of(me), "Saved %s UTC, %d songs" % (C.now().strftime("%Y-%m-%d %H:%M"), len(rows))]
    for r in sorted(rows, key=lambda r: C.iso(r["created"]) or ""):
        names = [C.name_of(r["owner"])] + [a["name"] for a in co_authors(r)]
        out += ["", "=" * 60, r["title"] or "Untitled", "by " + " & ".join(names),
                "started %s, last changed %s, %s" % ((C.iso(r["created"]) or "")[:10], (C.iso(r["updated"]) or "")[:10],
                                                     "on the Stage" if is_public(r) else "draft")]
        for s in r["sections"] or []:
            out += ["", "[%s]" % (s.get("kind") or "Verse"), s.get("text") or ""]
    return C.ok(text="\n".join(out) + "\n", songs=len(rows))


@anvil.server.callable(require_user=True)
def delete_song(song_id):
    """For good: from your bin, or by an admin."""
    me = C.require_user()
    r = C.row_by_id(app_tables.songs, song_id)
    if r is None:
        return C.ok()
    if r["owner"] != me and not C.is_admin(me):
        return C.fail("You can only delete your own songs.")
    delete_children(r)
    r.delete()
    return C.ok()


@anvil.server.callable(require_user=True)
def remix_song(song_id):
    """Copy a public song into your studio as a draft, credited to the original."""
    me = C.require_user()
    src = C.row_by_id(app_tables.songs, song_id)
    if src is None or not (is_public(src) or (src["owner"] == me and src["status"] != BIN)):
        return C.fail("That song can't be remixed.")
    if C.rate_limited("create_song", 30, 3600):
        return C.fail("That's a lot of new songs in one hour. Finish one first?")
    r = app_tables.songs.add_row(owner=me, title=C.text((src["title"] or "Untitled") + " (remix)", 80), scene=src["scene"],
                                 mood=src["mood"] or "", beat=src["beat"], bpm=src["bpm"], bars_per_line=src["bars_per_line"] or 1,
                                 sections=[{"kind": s.get("kind") or "Verse", "text": s.get("text") or "", "id": "s%d" % n,
                                            "by": ["" if src["owner"] == me else "src"] * len((s.get("text") or "").split("\n"))}
                                           for n, s in enumerate(src["sections"] or [])], status="draft", created=C.now(),
                                 updated=C.now(), published=None, upvotes=0, review_count=0, rating=None, featured=False,
                                 hidden=False, remix_of=src, is_demo=False)
    return C.ok(song=song_dict(r, me, set(), full=True))


# ----------------------------------------------------------------------------------------------- charts, writers, bunch
@anvil.server.callable
def get_charts(scene=None, period="week"):
    DemoData.ensure_loaded()
    me = C.me()
    up = my_upvoted(me)
    rows = list(public_songs(scene))
    if period == "week":
        cut = C.now() - WEEK
        recent = Counter(u["song"].get_id() for u in app_tables.upvotes.search(created=q.greater_than(cut)) if u["song"] is not None)
        rows = [r for r in rows if recent.get(r.get_id())]
        rows.sort(key=lambda r: (recent[r.get_id()], r["upvotes"] or 0), reverse=True)
        score = lambda r: recent[r.get_id()]  # noqa: E731
    elif period == "reviewed":
        rows = [r for r in rows if (r["review_count"] or 0) > 0]
        rows.sort(key=lambda r: (r["rating"] or 0, r["review_count"] or 0), reverse=True)
        score = lambda r: r["rating"]  # noqa: E731
    else:
        period = "all"
        rows.sort(key=lambda r: (r["upvotes"] or 0, r["review_count"] or 0), reverse=True)
        score = lambda r: r["upvotes"] or 0  # noqa: E731
    out = []
    for r in rows[:25]:
        d = song_dict(r, me, up)
        d["score"] = score(r)
        out.append(d)
    return {"songs": out, "period": period}


@anvil.server.callable
def get_writer(user_id):
    me = C.me()
    u = C.row_by_id(app_tables.users, user_id)
    if u is None or u["enabled"] is False and not u["is_demo"]:
        return C.fail("We couldn't find that writer.")
    up = my_upvoted(me)
    t = C.table("song_writers")
    also = [w["song"] for w in t.search(user=u) if w["song"] is not None and w["song"]["owner"] != u] if t is not None else []
    also = [r for r in also if any(a["id"] == u.get_id() for a in co_authors(r))]
    rows = sorted([r for r in list(app_tables.songs.search(owner=u)) + also if is_public(r)],
                  key=lambda r: r["published"] or r["created"], reverse=True)
    from . import Challenges, Follows
    songs = Challenges.tag([song_dict(r, me, up) for r in rows])
    reviews_given = len(app_tables.reviews.search(author=u))
    return C.ok(writer={"id": u.get_id(), "name": C.name_of(u), "scene": u["scene"] or "", "bio": u["bio"] or "",
                        "joined": C.iso(u["signed_up"]), "me": me is not None and u == me},
                follow=Follows.state(u, me), challenges=Challenges.writer_stats(u), songs=songs, totals={"songs": len(songs), "upvotes": sum(s["upvotes"] for s in songs),
                                     "reviews_given": reviews_given,
                                     "bunch": len(app_tables.upvotes.search(user=u))})


@anvil.server.callable(require_user=True)
def get_bunch():
    """The songs you upvoted, newest first: your saved links."""
    me = C.require_user()
    up = my_upvoted(me)
    rows = sorted(app_tables.upvotes.search(user=me), key=lambda u: u["created"], reverse=True)
    out = []
    for u in rows:
        s = u["song"]
        if s is None or not can_see(s, me):
            continue
        d = song_dict(s, me, up)
        d["liked"] = C.iso(u["created"])
        out.append(d)
    return {"songs": out}


# ----------------------------------------------------------------------------------------------- what's new on my songs
ACTIVITY_MAX = 20
ACTIVITY_DAYS = 60


def _since(value, now):
    """The browser's last visit (an ISO time this server gave it), kept between 60 days ago and now; 14 days ago if
    there's none."""
    try:
        t = dt.datetime.fromisoformat(str(value))
        if t.tzinfo is None:
            t = t.replace(tzinfo=dt.timezone.utc)
    except (TypeError, ValueError):
        return now - dt.timedelta(days=14)
    return max(now - dt.timedelta(days=ACTIVITY_DAYS), min(now, t))


@anvil.server.callable(require_user=True)
def my_activity(since=None):
    """The Studio's "New since your last visit": reviews, bananas and remixes OTHER people gave YOUR songs after
    `since`. Newest first, at most 20. Returns the server's `now` for the browser to remember."""
    me = C.require_user()
    now = C.now()
    t = _since(since, now)
    events = []
    for s in app_tables.songs.search(owner=me):
        song = {"id": s.get_id(), "title": s["title"] or "Untitled"}
        ups = [u for u in app_tables.upvotes.search(song=s, created=q.greater_than(t))
               if u["user"] is not None and u["user"] != me]
        if ups:
            events.append({"kind": "bananas", "n": len(ups), "song": song, "when": C.iso(max(u["created"] for u in ups))})
        for v in app_tables.reviews.search(song=s, created=q.greater_than(t)):
            if v["author"] is None or v["author"] == me:
                continue
            events.append({"kind": "review", "who": author(v["author"]), "song": song,
                           "rating": round((v["r1"] + v["r2"] + v["r3"]) / 3.0, 1), "when": C.iso(v["created"]),
                           "rework": bool(C.col(v, "rework_line", ""))})
        for x in app_tables.songs.search(remix_of=s):
            if x["owner"] is None or x["owner"] == me or not is_public(x) or x["published"] is None or x["published"] <= t:
                continue
            events.append({"kind": "remix", "who": author(x["owner"]), "song": song,
                           "remix": {"id": x.get_id(), "title": x["title"] or "Untitled"}, "when": C.iso(x["published"])})
    from . import Follows, Friend
    events += Friend.events(me)
    events += Follows.events(me, t)
    events.sort(key=lambda e: str(e["when"] or ""), reverse=True)
    return {"events": events[:ACTIVITY_MAX], "now": C.iso(now), "since": C.iso(t)}
