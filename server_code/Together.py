"""Write together: a song's owner invites other writers into the draft with a link that works once.

Who may do what: the owner invites, removes people, shares the song and deletes it; a co-writer reads and changes the
draft (words, title, beat) and can leave. Words are merged line by line (Merge.py via Songs.save_song), every line
remembers who wrote it (sections[].by), and a shared song carries all their names.

Tables: song_writers (song, user, joined, seen, place, left), songs.co (it has some), songs.invite (the open link's code),
songs.rev (goes up with every save: an open editor asks "anything new since rev 7?").
Seats: SEATS_FREE co-writers per song, SEATS_PAID with the owner's lifetime access (all while the gate is off).
"""
import datetime as dt
import secrets

import anvil.server
from anvil.tables import app_tables
import anvil.tables as tables

from . import common as C
from . import Lifetime
from . import Songs as S

SEATS_FREE, SEATS_PAID = 1, 3
HERE = dt.timedelta(seconds=25)   # seen this recently = "here now"
STAMP = dt.timedelta(seconds=8)   # how often an open editor's "I'm here" is written down
NOT_YET = "Writing together isn't open yet. Check back soon!"


def seats(r):
    return SEATS_PAID if Lifetime.unlocked(r["owner"]) else SEATS_FREE


def _mine(song_id, me):
    """The song if `me` owns it, else None."""
    r = C.row_by_id(app_tables.songs, song_id)
    return r if r is not None and r["owner"] == me and r["status"] != S.BIN else None


def people(r, me):
    """Owner first, then the co-writers who are in. The owner's own "here now" is a row too (left=True keeps it out of
    the seats): see _stamp."""
    now = C.now()
    rows = S.writer_rows(r)
    out = []
    own = next((w for w in rows if w["user"] == r["owner"]), None)
    for user, w in [(r["owner"], own)] + [(w["user"], w) for w in rows if not w["left"] and w["user"] != r["owner"]]:
        if user is None:
            continue
        seen = C.aware(w["seen"]) if w is not None else None
        here = seen is not None and now - seen < HERE
        out.append(dict(S.author(user), owner=user == r["owner"], me=user == me, here=here,
                        place=(w["place"] or "") if here and w is not None else ""))
    return out


def credits(r):
    """Lines per writer, for "who wrote what": [{names, lines}] most first. Blank lines don't count."""
    owner = r["owner"].get_id() if r["owner"] is not None else ""
    names = {w["user"].get_id(): C.name_of(w["user"]) for w in S.writer_rows(r)}
    names[owner] = C.name_of(r["owner"])
    n = {}
    for s in r["sections"] or []:
        lines = (s.get("text") or "").split("\n")
        by = (list(s.get("by") or []) + [""] * len(lines))[:len(lines)]
        for ln, b in zip(lines, by):
            if ln.strip():
                who = [i or owner for i in b.split("+")]
                key = " & ".join(sorted({"the original song" if i == "src" else S.guest_name(i) or names.get(i, "a former writer") for i in who}))
                n[key] = n.get(key, 0) + 1
    return [{"names": k, "lines": v} for k, v in sorted(n.items(), key=lambda x: (-x[1], x[0]))]


def info(r, me):
    """For the editor: {ready, owner, people, credits, code, seats, used, more} (code: the owner's open invite link)."""
    if C.table("song_writers") is None:
        return {"ready": False}
    owner = r["owner"] == me
    ppl = people(r, me)
    used = len(ppl) - 1
    n = seats(r)
    return {"ready": True, "owner": owner, "people": ppl, "credits": credits(r), "used": used, "seats": n,
            "full": used >= n, "more": n < SEATS_PAID, "code": C.col(r, "invite", "") if owner else ""}


@anvil.server.callable(require_user=True)
def together_invite(song_id, on=True):
    """The owner opens an invite link (or closes it: on=False). One link at a time; it stops working once someone joins."""
    me = C.require_user()
    r = _mine(song_id, me)
    if r is None:
        return C.fail("Only the song's owner can invite people.")
    if C.table("song_writers") is None:
        return C.fail(NOT_YET)
    if not on:
        C.set_col(r, "invite", "")
        return C.ok(together=info(r, me))
    i = info(r, me)
    if i["full"]:
        if i["more"]:
            return dict(C.fail("This song has its %d co-writer. Lifetime access has room for %d." % (SEATS_FREE, SEATS_PAID)), locked=True)
        return C.fail("This song is full: %d co-writers is the most." % SEATS_PAID)
    if not i["code"]:
        if C.rate_limited("invite", 40, 3600):
            return C.fail("That's a lot of invites in one hour. Try again later.")
        if not C.set_col(r, "invite", secrets.token_urlsafe(9).replace("-", "a").replace("_", "b")):
            return C.fail(NOT_YET)
    return C.ok(together=info(r, me))


def _by_code(code):
    if not isinstance(code, str) or not 8 <= len(code) <= 24 or C.table("song_writers") is None:
        return None
    rows = [r for r in app_tables.songs.search(invite=code) if r["status"] != S.BIN]
    return rows[0] if len(rows) == 1 else None


@anvil.server.callable(require_user=True)
def together_peek(code):
    """What an invite link leads to, before saying yes. Shows the title and the owner's pen name, not the words."""
    me = C.require_user()
    if C.rate_limited("peek", 60, 3600):
        return C.fail("Too many tries. Wait a little and open the link again.")
    r = _by_code(code)
    if r is None:
        return C.fail("This invite was used already or taken back. Ask for a new link.")
    return C.ok(title=r["title"] or "Untitled", scene=r["scene"] or "rap", owner=S.author(r["owner"]),
                lines=len(S.lines_of(r["sections"])), inside=S.can_write(r, me), song_id=r.get_id() if S.can_write(r, me) else None)


@anvil.server.callable(require_user=True)
def together_join(code):
    me = C.require_user()
    r = _by_code(code)
    if r is None:
        return C.fail("This invite was used already or taken back. Ask for a new link.")
    if S.can_write(r, me):
        return C.ok(song_id=r.get_id())
    done = C.again(_join, r.get_id(), code, me, seats(r))
    return C.ok(song_id=r.get_id()) if done is None else C.fail(done)


@tables.in_transaction
def _join(song_id, code, me, most):
    """One link, one person: two people pressing Yes at the same moment meet on the song's own row, and the second one
    finds the code gone. Returns None or an error text."""
    r = app_tables.songs.get_by_id(song_id)
    if r is None or C.col(r, "invite", "") != code or r["status"] == S.BIN:
        return "This invite was used already or taken back. Ask for a new link."
    if len(people(r, me)) - 1 >= most:
        return "This song is full. Ask %s to make room." % C.name_of(r["owner"])
    t = app_tables.song_writers
    row = next((w for w in t.search(song=r, user=me)), None)  # someone who left and was invited back
    if row is not None:
        row.update(left=False, joined=C.now(), seen=None, place="")
    else:
        t.add_row(song=r, user=me, joined=C.now(), seen=None, place="", left=False)
    r.update(co=True, invite="", updated=C.now())
    # a review or a banana they gave this song before joining would now be for their own song
    for old in list(app_tables.reviews.search(song=r, author=me)) + list(app_tables.upvotes.search(song=r, user=me)):
        old.delete()
    S.recount(r)
    return None


@anvil.server.callable(require_user=True)
def together_leave(song_id, user_id=None):
    """A co-writer leaves, or the owner removes one (user_id). Their lines stay, with their name on them."""
    me = C.require_user()
    r = C.row_by_id(app_tables.songs, song_id)
    if r is None or not S.can_write(r, me):
        return C.fail("You're not writing on this song.")
    if user_id is not None and r["owner"] != me:
        return C.fail("Only the song's owner can remove people.")
    for w in S.writer_rows(r):
        if w["user"] != r["owner"] and (w["user"].get_id() == user_id if user_id is not None else w["user"] == me):
            w.update(left=True, seen=None, place="")
    return C.ok(together=info(r, me) if S.can_write(r, me) else None)


@tables.in_transaction
def _stamp(r, me, place):
    """ "I'm here, in the chorus." At most one write every STAMP seconds unless the place changed."""
    now = C.now()
    row = next((w for w in S.writer_rows(r) if w["user"] == me), None)
    if row is None:  # the owner, first time (only on songs that have co-writers): left=True, so it is no seat
        app_tables.song_writers.add_row(song=r, user=me, joined=now, seen=now, place=place, left=True)
    elif row["seen"] is None or now - C.aware(row["seen"]) > STAMP or (row["place"] or "") != place:
        row.update(seen=now, place=place)


@anvil.server.callable(require_user=True)
def together_sync(song_id, rev, place=""):
    """An open editor asks every few seconds: who is here, and has the song moved on since revision `rev`?"""
    me = C.require_user()
    r = C.row_by_id(app_tables.songs, song_id)
    if r is None or r["status"] == S.BIN or not S.can_write(r, me):
        return {"ok": False, "gone": True, "error": "You're not writing on this song any more. Your words are still on this screen: copy what you need."}
    if S.writer_rows(r):
        try:
            _stamp(r, me, C.text(place, 40))
        except Exception as e:  # "I'm here" is a nicety: the next round writes it
            print("stamp failed: %r" % (e,))
    out = C.ok(together=info(r, me), rev=C.col(r, "rev", 0))
    if rev != out["rev"]:
        out["desk"] = S.desk(r)
    return out
