"""Drafts: dated copies of a song's words, so nothing is lost for good and a writer can show how a song grew.

A copy is kept by itself when a writing session goes on (every GAP), before a big cut, when the song is shared, before
an older draft is brought back, and whenever the writer presses "Keep this draft". Table song_versions: song, user, created,
kind, name, title, sections, lines, fp (SHA-256 of the title and words).

How many stay per song: KEEP_FREE, or KEEP_PAID with the owner's lifetime access. The first copy and the shared ones always
stay; when a song is over its number the oldest automatic copies go first. Reading, restoring and downloading what is kept
is never locked.

The date is supporting evidence of when words were saved here. It is not a copyright registration, and the app says so.
"""
import datetime as dt
import hashlib
import json

import anvil.server
from anvil.tables import app_tables
import anvil.tables as tables

from . import common as C
from . import Lifetime
from . import Merge
from . import Songs as S

KEEP_FREE, KEEP_PAID = 12, 200
GAP = dt.timedelta(minutes=10)
KINDS = {"first": "First draft", "auto": "While writing", "cut": "Before a big cut", "shared": "Shared to the Stage",
         "kept": "Kept by hand", "restore": "Before bringing back an older draft"}
NOTE = ("This is a list of what was saved on Yabanana and when (server time, UTC). It can support your own account of when "
        "you wrote something. It is not a copyright registration and does not decide who owns a song. For songs that matter, "
        "ask your country's copyright office or a music lawyer.")


def table():
    return C.table("song_versions")


def fingerprint(title, sections):
    text = "\n\n".join([title or "Untitled"] + ["[%s]\n%s" % (s.get("kind") or "Verse", s.get("text") or "") for s in sections or []])
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def versions(r):
    """Newest first."""
    t = table()
    return sorted(t.search(song=r), key=lambda v: (C.aware(v["created"]), json.loads(v.get_id())), reverse=True) if t is not None else []


def limit(r):
    return KEEP_PAID if Lifetime.unlocked(r["owner"]) else KEEP_FREE


def keep(r, me, kind, name="", sections=None):
    """Save a copy now (sections: other words than the song's current ones). The same words as the newest copy: no second
    copy, but a name or "shared" is noted on it. Returns the row or None (nothing written yet, or the table isn't there)."""
    if table() is None:
        return None
    return C.again(_keep, r.get_id(), me, kind, name, sections, limit(r))


@tables.in_transaction
def _keep(song_id, me, kind, name, sections, most):
    t, r = table(), app_tables.songs.get_by_id(song_id)
    if r is None:
        return None
    secs = Merge.with_ids(r["sections"] if sections is None else sections)
    n = len(S.lines_of(secs))
    if not n:
        return None
    have = versions(r)
    fp = fingerprint(r["title"], secs)
    if have and have[0]["fp"] == fp:
        if kind in ("kept", "shared") and have[0]["kind"] != "first":
            have[0].update(kind=kind, name=name or have[0]["name"] or "")
        elif name:
            have[0]["name"] = name
        return have[0]
    v = t.add_row(song=r, user=me, created=C.now(), kind=kind if have else "first", name=name, title=r["title"] or "Untitled",
                  sections=secs, lines=n, fp=fp)
    over = len(have) + 1 - most
    for old in [x for x in reversed(have) if x["kind"] in ("auto", "cut", "restore")]:
        if over <= 0:
            break
        old.delete()
        over -= 1
    return v


def after_save(r, me, before):
    """Called by save_song with the sections as they were before this save."""
    if table() is None:
        return
    was, now_ = S.lines_of(before), S.lines_of(r["sections"])
    lost = len([ln for ln in was if ln not in now_])
    if len(was) - len(now_) >= 4 or (len(was) >= 4 and lost >= len(was) * 0.6):
        keep(r, me, "cut", sections=before)
    last = versions(r)
    if not last or C.now() - C.aware(last[0]["created"]) >= GAP:
        keep(r, me, "auto")


def _song(song_id, me):
    r = C.row_by_id(app_tables.songs, song_id)
    return r if r is not None and r["status"] != S.BIN and S.can_write(r, me) else None


def _version(version_id, me):
    v = C.row_by_id(table(), version_id) if table() is not None else None
    return v if v is not None and v["song"] is not None and _song(v["song"].get_id(), me) is not None else None


def _row(v, older):
    was = S.lines_of(older["sections"]) if older is not None else []
    now_ = S.lines_of(v["sections"])
    return {"id": v.get_id(), "when": C.iso(v["created"]), "kind": v["kind"] or "auto", "label": KINDS.get(v["kind"], KINDS["auto"]),
            "name": v["name"] or "", "title": v["title"] or "Untitled", "who": C.name_of(v["user"]), "lines": int(v["lines"] or 0),
            "added": len([x for x in now_ if x not in was]), "gone": len([x for x in was if x not in now_]), "fp": v["fp"] or ""}


@anvil.server.callable(require_user=True)
def drafts_list(song_id):
    me = C.require_user()
    r = _song(song_id, me)
    if r is None:
        return C.fail("You can only see the drafts of your own songs.")
    if table() is None:
        return C.fail("Drafts aren't kept yet. Check back soon!")
    vs = versions(r)
    rows = [_row(v, vs[i + 1] if i + 1 < len(vs) else None) for i, v in enumerate(vs)]
    if rows:
        rows[0]["current"] = vs[0]["fp"] == fingerprint(r["title"], r["sections"])
    n = limit(r)
    return C.ok(drafts=rows, limit=n, more=n < KEEP_PAID, title=r["title"] or "Untitled", co=len(S.writer_rows(r)) > 0)


@anvil.server.callable(require_user=True)
def draft_open(version_id):
    """One draft next to the song as it is now: rows {kind: "head"|"same"|"back"|"away", text}. "back" = lines you'd get
    back, "away" = lines of today's song that aren't in it."""
    me = C.require_user()
    v = _version(version_id, me)
    if v is None:
        return C.fail("That draft isn't here any more.")
    now_ = {s["id"]: s for s in Merge.with_ids(v["song"]["sections"])}
    rows = []
    for s in v["sections"] or []:
        rows.append({"kind": "head", "text": s.get("kind") or "Verse"})
        old, cur = Merge.lines_of(s), Merge.lines_of(now_.pop(s["id"])) if s["id"] in now_ else []
        fate, ins = Merge.align(old, cur)
        for k in range(len(old) + 1):
            rows += [{"kind": "away", "text": cur[j]} for j in ins[k]]
            if k < len(old):
                same = fate[k] is not None and cur[fate[k]] == old[k]
                if fate[k] is not None and not same:
                    rows.append({"kind": "away", "text": cur[fate[k]]})
                rows.append({"kind": "same" if same else "back", "text": old[k]})
    for s in now_.values():
        if (s.get("text") or "").strip():
            rows += [{"kind": "head", "text": "%s (written later)" % s["kind"]}] + [{"kind": "away", "text": x} for x in Merge.lines_of(s)]
    rows = [x for x in rows if x["text"].strip()]
    return C.ok(draft=_row(v, None), rows=rows, back=len([x for x in rows if x["kind"] == "back"]),
                away=len([x for x in rows if x["kind"] == "away"]))


@anvil.server.callable(require_user=True)
def draft_keep(song_id, name=""):
    me = C.require_user()
    r = _song(song_id, me)
    if r is None:
        return C.fail("You can only keep drafts of your own songs.")
    if table() is None:
        return C.fail("Drafts aren't kept yet. Check back soon!")
    if C.rate_limited("draft_keep", 60, 3600):
        return C.fail("That's a lot of drafts in one hour. Write a bit more first?")
    if keep(r, me, "kept", C.text(name, 60)) is None:
        return C.fail("Write a line first, then keep the draft.")
    return C.ok()


@tables.in_transaction
def _bring_back(song_id, me, sections, title):
    r = app_tables.songs.get_by_id(song_id)
    if r is None or r["status"] == S.BIN or not S.can_write(r, me):
        return None
    if r["status"] == "published" and len(S.lines_of(sections)) < 2:
        return None
    r.update(sections=Merge.with_ids(sections), title=title, updated=C.now())
    C.set_col(r, "rev", (C.col(r, "rev", 0) or 0) + 1)
    return S.desk(r)


@anvil.server.callable(require_user=True)
def draft_restore(version_id):
    """Bring a draft back into the studio. Today's words are kept as a draft first, so this can be undone the same way."""
    me = C.require_user()
    v = _version(version_id, me)
    if v is None:
        return C.fail("That draft isn't here any more.")
    r, sections, title = v["song"], v["sections"], v["title"] or "Untitled"
    keep(r, me, "restore")
    desk = C.again(_bring_back, r.get_id(), me, sections, title)
    if desk is None:
        return C.fail("That draft couldn't come back. If this song is on the Stage and the draft has fewer than two lines, take it off the Stage first.")
    return C.ok(desk=desk)


@anvil.server.callable(require_user=True)
def draft_record(song_id):
    """All kept drafts with their dates, as text to download."""
    me = C.require_user()
    r = _song(song_id, me)
    if r is None or table() is None:
        return C.fail("You can only download the drafts of your own songs.")
    names = " & ".join([C.name_of(r["owner"])] + [a["name"] for a in S.co_authors(r)])
    out = ["Draft record: %s" % (r["title"] or "Untitled"), "Writers on Yabanana: %s" % names,
           "Song started here: %s UTC" % (C.iso(r["created"]) or "")[:16].replace("T", " "),
           "First shared: %s" % ((C.iso(r["published"]) or "")[:16].replace("T", " ") + " UTC" if r["published"] else "not shared"),
           "Record made: %s UTC" % C.now().strftime("%Y-%m-%d %H:%M"), "", NOTE,
           "The fingerprint is the SHA-256 of the title and the words exactly as printed under it."]
    for v in reversed(versions(r)):
        out += ["", "=" * 60, "%s UTC, saved by %s (%s%s)" % (C.iso(v["created"])[:19].replace("T", " "), C.name_of(v["user"]),
                                                            KINDS.get(v["kind"], ""), ": " + v["name"] if v["name"] else ""),
                "fingerprint %s" % v["fp"], "", v["title"] or "Untitled"]
        for s in v["sections"] or []:
            out += ["", "[%s]" % (s.get("kind") or "Verse"), s.get("text") or ""]
    return C.ok(text="\n".join(out) + "\n")
