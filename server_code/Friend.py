"""Verse for a friend: four bars of your song go out as a link, and a friend writes the next four, without an account.

    owner:  friend_send -> a link (#verse/<code>); friend_list; friend_close; friend_decide ("accept" puts the lines in the song)
    friend: friend_open, friend_answer (once: the first answer wins)

The friend sees the four bars, the title, the owner's pen name and the beat, nothing else of the song. What they write is seen
by the owner only, until the owner takes it into the song. Their name goes on the song only if they ticked that box; otherwise
the lines are credited to "a friend". Links stop after OPEN_DAYS; there is no background job and no reminder: the row is erased
the next time anyone opens Yabanana.
Table friend_verses. In a song, a friend's lines carry by = "guest:<name>" (Together.credits, Songs.co_authors).
"""
import datetime as dt
import re
import secrets

import anvil.server
from anvil.tables import app_tables
import anvil.tables as tables
import anvil.tables.query as q

from . import common as C
from . import Merge
from . import Songs as S

OPEN_DAYS = 30
OPEN_MAX = 5          # links out at the same time, per song
TEXT_MAX, NAME_MAX = 1200, 24
NOT_YET = "Sending a verse to a friend isn't open yet. Check back soon!"
CLOSED = "This verse isn't open any more. It was answered already, or the writer took the link back."


def table():
    return C.table("friend_verses")


def purge(most=10):
    t = table()
    for v in (list(t.search(until=q.less_than(C.now())))[:most] if t is not None else []):
        try:
            v.delete()
        except Exception as e:  # someone else is erasing it right now
            print("friend purge: %r" % (e,))


def bars(bpl):
    """Lines in four bars."""
    return {0.5: 8, 2: 2}.get(bpl or 1, 4)


def _live(v):
    return v is not None and v["song"] is not None and v["song"]["status"] != S.BIN and C.aware(v["until"]) > C.now()


def _row(v):
    return {"id": v.get_id(), "code": v["code"] if v["status"] == "open" else "", "status": v["status"], "lines": list(v["lines"] or []),
            "name": v["name"] or "", "show_name": bool(v["show_name"]), "reply": v["reply"] or "", "created": C.iso(v["created"]),
            "answered": C.iso(v["answered"]), "until": C.iso(v["until"])}


def _song(song_id, me):
    r = C.row_by_id(app_tables.songs, song_id)
    return r if r is not None and r["owner"] == me and r["status"] != S.BIN else None


def waiting(r):
    """Answers the owner hasn't decided about."""
    t = table()
    return len([v for v in t.search(song=r, status="answered") if _live(v)]) if t is not None else 0


def events(me):
    """For the Studio's news: answers waiting for a decision (shown until it is made)."""
    t = table()
    return [{"kind": "friend", "who": {"name": v["name"]}, "song": {"id": v["song"].get_id(), "title": v["song"]["title"] or "Untitled"},
             "when": C.iso(v["answered"])} for v in (t.search(owner=me, status="answered") if t is not None else []) if _live(v)]


@anvil.server.callable(require_user=True)
def friend_list(song_id):
    me = C.require_user()
    r = _song(song_id, me)
    if r is None:
        return C.fail("Only the song's owner can send verses out.")
    if table() is None:
        return C.ok(ready=False, verses=[])
    first = {"answered": 2, "open": 1}
    rows = sorted([v for v in table().search(song=r) if _live(v)], key=lambda v: (first.get(v["status"], 0), C.iso(v["created"]) or ""), reverse=True)
    return C.ok(ready=True, verses=[_row(v) for v in rows], bars=bars(r["bars_per_line"]))


@anvil.server.callable(require_user=True)
def friend_send(song_id, lines):
    """Open a link for these lines (at most four bars) of your own song."""
    me = C.require_user()
    r = _song(song_id, me)
    if r is None:
        return C.fail("Only the song's owner can send verses out.")
    if table() is None:
        return C.fail(NOT_YET)
    have = S.lines_of(r["sections"])
    lines = [C.text(x, 300) for x in (lines if isinstance(lines, list) else [])]
    lines = [x for x in lines if x and x in have][:bars(r["bars_per_line"])]
    if not lines:
        return C.fail("Pick at least one line that is saved in the song.")
    if C.rate_limited("friend_send", 20, 3600):
        return C.fail("That's a lot of verses in one hour. Try again later.")
    if not C.again(_send, r.get_id(), me, lines):
        return C.fail("This song has %d links out already. Close one first." % OPEN_MAX)
    return friend_list(song_id)


@tables.in_transaction
def _send(song_id, me, lines):
    r = app_tables.songs.get_by_id(song_id)
    if r is None or len(table().search(song=r, status="open")) >= OPEN_MAX:
        return False
    now = C.now()
    table().add_row(song=r, owner=me, code=secrets.token_urlsafe(12).replace("-", "a").replace("_", "b"), lines=lines, status="open", name="",
                    reply="", show_name=False, created=now, answered=None, until=now + dt.timedelta(days=OPEN_DAYS))
    return True


def _own(verse_id, me):
    v = C.row_by_id(table(), verse_id) if table() is not None else None
    if v is None or not _live(v) or v["owner"] != me:
        return None
    return v if v["song"] is not None and v["song"]["owner"] == me else None


@anvil.server.callable(require_user=True)
def friend_close(verse_id):
    """Take a link back, or clear an old one from the list."""
    me = C.require_user()
    v = _own(verse_id, me)
    if v is None:
        return C.fail("That verse isn't here any more.")
    song = v["song"].get_id()
    if v["status"] == "answered":
        return C.fail("Your friend has answered. Take the lines, or say no to them.")
    v.delete()
    return friend_list(song)


@tables.in_transaction
def _take(verse_id, me):
    v = C.row_by_id(table(), verse_id)
    if v is None or v["status"] != "answered":
        return None
    r = v["song"]
    if r is None:
        return None
    secs = Merge.with_ids(r["sections"])
    if len(secs) >= S.SECS_MAX or sum(len(s["text"]) for s in secs) + len(v["reply"]) > S.SONG_MAX:
        return "full"
    who = "guest:" + ((v["name"] or "") if v["show_name"] else "")
    ids = {s["id"] for s in secs}
    n = 0
    while "f%d" % n in ids:
        n += 1
    text = v["reply"]
    secs.append({"id": "f%d" % n, "kind": "Stanza" if r["scene"] == "poetry" else "Verse", "text": text, "by": [who] * len(text.split("\n"))})
    r.update(sections=secs, updated=C.now())
    C.set_col(r, "rev", (C.col(r, "rev", 0) or 0) + 1)
    v.update(status="accepted", reply="")
    return S.desk(r)


@tables.in_transaction
def _decline(verse_id):
    """What they wrote is erased; the row only says "not this time" until it expires. Not when a yes came first (another tab)."""
    v = C.row_by_id(table(), verse_id)
    if v is None or v["status"] != "answered":
        return False
    v.update(status="declined", reply="", name="")
    return True


@anvil.server.callable(require_user=True)
def friend_decide(verse_id, yes):
    me = C.require_user()
    v = _own(verse_id, me)
    if v is None or v["status"] != "answered":
        return C.fail("That verse isn't here any more.")
    song, desk = v["song"].get_id(), None
    if yes:
        from . import Drafts
        Drafts.keep(v["song"], me, "auto")
        desk = C.again(_take, verse_id, me)
        if desk == "full":
            return C.fail("The song has no room for another verse. Make some room, then take it.")
        if desk is None:
            return C.fail("That verse isn't here any more.")
    elif not C.again(_decline, verse_id):
        return C.fail("That verse isn't here any more.")
    return dict(friend_list(song), desk=desk)


# ------------------------------------------------------------------------------------------------ the friend (no account)
def _by_code(code):
    if not isinstance(code, str) or not 12 <= len(code) <= 24 or table() is None:
        return None
    v = next(iter(table().search(code=code)), None)
    return v if _live(v) else None


@anvil.server.callable
def friend_open(code):
    if C.rate_limited("friend_open", 40, 600):
        return C.fail("Too many tries. Wait a few minutes and open the link again.")
    v = _by_code(code)
    if v is None:
        return C.fail(CLOSED)
    r = v["song"]
    out = C.ok(status=v["status"], title=r["title"] or "Untitled", by=C.name_of(r["owner"]), scene=r["scene"] or "rap",
               mine=C.me() is not None and C.me() == v["owner"])
    if v["status"] == "open":
        beat = r["beat"] or "boombap"
        out.update(lines=list(v["lines"]), beat=beat, bpm=r["bpm"] or S.BEATS.get(beat, 90), bpl=r["bars_per_line"] or 1,
                   lang=C.col(r, "lang", ""), want=bars(r["bars_per_line"]), until=C.iso(v["until"]))
    elif S.is_public(r):
        out["song_id"] = r.get_id()
    return out


@tables.in_transaction
def _answer(verse_id, name, text, show):
    v = table().get_by_id(verse_id)
    if v is None or v["status"] != "open":
        return False
    v.update(status="answered", name=name, reply=text, show_name=show, answered=C.now(), until=C.now() + dt.timedelta(days=OPEN_DAYS))
    return True


@anvil.server.callable
def friend_answer(code, name, text, show_name=False):
    if C.rate_limited("friend_answer", 10, 600):
        return C.fail("Too many tries. Wait a few minutes, then send it again.")
    v = _by_code(code)
    if v is None or v["status"] != "open":
        return C.fail(CLOSED)
    name = re.sub(r"[+:<>\n]", " ", C.text(name, NAME_MAX)).strip()
    if len(name) < 2 or "@" in name:
        return C.fail("Type a first name or a pen name, so the writer knows it's you.")
    if len(str(text or "")) > TEXT_MAX:
        return C.fail("That's too long: %d characters at most." % TEXT_MAX)
    text = "\n".join(x.strip() for x in C.text(text, TEXT_MAX, multiline=True).split("\n") if x.strip())
    most = 2 * bars(v["song"]["bars_per_line"])
    if not text:
        return C.fail("Write at least one line first.")
    if len(text.split("\n")) > most:
        return C.fail("Keep it to %d lines at most: the next four bars, or eight." % most)
    if not C.again(_answer, v.get_id(), name, text, bool(show_name)):
        return C.fail(CLOSED)
    return C.ok()
