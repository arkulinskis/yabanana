"""Follow writers: their newest songs get a rail of their own on the Stage. Public songs only; a follow is shown to the
writer in their Studio ("New since your last visit") and as a number on their page. Table follows: follower, writer, created."""
import anvil.server
from anvil.tables import app_tables
import anvil.tables.query as q

from . import common as C

RAIL = 8
MAX = 300


def table():
    return C.table("follows")


def state(writer, me):
    """For a writer page: {ready, followers, following}."""
    t = table()
    if t is None:
        return {"ready": False, "followers": 0, "following": False}
    return {"ready": True, "followers": len(t.search(writer=writer)), "following": me is not None and len(t.search(writer=writer, follower=me)) > 0}


def songs(me, pool):
    """The newest public songs by writers I follow (also as a co-writer)."""
    t = table()
    if t is None or me is None:
        return []
    from . import Songs as S
    ids = {f["writer"].get_id() for f in t.search(follower=me) if f["writer"] is not None}
    if not ids:
        return []
    rows = [r for r in pool if (r["owner"] is not None and r["owner"].get_id() in ids)
            or any(a["id"] in ids for a in S.co_authors(r))]
    rows = [r for r in rows if r["owner"] != me]
    return sorted(rows, key=lambda r: C.iso(r["published"] or r["created"]) or "", reverse=True)[:RAIL]


def events(me, since):
    t = table()
    if t is None:
        return []
    from . import Songs as S
    return [{"kind": "follow", "who": S.author(f["follower"]), "song": {}, "when": C.iso(f["created"])}
            for f in t.search(writer=me, created=q.greater_than(since)) if f["follower"] is not None]


@anvil.server.callable(require_user=True)
def toggle_follow(user_id):
    me = C.require_user()
    t, u = table(), C.row_by_id(app_tables.users, user_id)
    if t is None:
        return C.fail("Following isn't open yet. Check back soon!")
    if u is None or (u["enabled"] is False and not u["is_demo"]):
        return C.fail("We couldn't find that writer.")
    if u == me:
        return C.fail("That's you.")
    have = list(t.search(follower=me, writer=u))
    if have:
        for f in have:
            f.delete()
    else:
        if C.rate_limited("follow", 60, 3600) or len(t.search(follower=me)) >= MAX:
            return C.fail("That's a lot of writers at once. Read a few of them first?")
        t.add_row(follower=me, writer=u, created=C.now())
    return C.ok(follow=state(u, me))
