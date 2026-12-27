"""Server tests against the strict mock of Anvil (tools/testing/mock).

    python tools/testing/test_server.py          -> prints ALL OK, or the first failure

call(name, ...) runs a server function the way the browser does: by name, with require_user enforced,
and the reply must be JSON (a datetime or a row in a reply fails here, like it would break the page).
Add tests for every new server function: the happy path, bad input, and someone who isn't allowed.
"""
import datetime as dt
import importlib
import json
import os
import pathlib
import shutil
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
_tmp = pathlib.Path(tempfile.mkdtemp())
shutil.copytree(PROJECT / "server_code", _tmp / "app")
(_tmp / "app" / "__init__.py").write_text("")
os.environ["ANVIL_APP_YAML"] = str(PROJECT / "anvil.yaml")  # the mock's tables follow the app's own schema
sys.path[:0] = [str(HERE / "mock"), str(_tmp)]
import anvil.server  # noqa: E402
import anvil.users  # noqa: E402
import anvil.secrets  # noqa: E402
anvil.secrets.SECRETS["admin_emails"] = "admin@example.com"  # the App Secret, faked
from anvil.tables import app_tables as T  # noqa: E402

M = {p.stem: importlib.import_module("app." + p.stem) for p in sorted((PROJECT / "server_code").glob("*.py"))}
now = dt.datetime.now(dt.timezone.utc)


def call(name, *args):
    r = anvil.server.call(name, *args)
    json.dumps(r)  # strict: must be JSON-able
    return r


def as_user(row):
    anvil.users.CURRENT[0] = row
    anvil.server.session.use(row.get_id() if row is not None else None)


def denied(name, *args):
    try:
        call(name, *args)
    except anvil.server.PermissionDenied:
        return True
    return False


def ok(r, msg=""):
    assert isinstance(r, dict) and r.get("ok"), (msg, r)
    return r


def bad(r, msg=""):
    assert isinstance(r, dict) and r.get("ok") is False and r.get("error"), (msg, r)
    return r


def person(email, name=None, **kw):
    return T.users.add_row(email=email, enabled=True, signed_up=now, display_name=name, **kw)


# ---------------------------------------------------------------------------------- accounts
admin = person("admin@example.com", "The Admin")
ana = person("ana@example.com", "Ana")
bob = person("bob@example.com")

as_user(None)
assert call("get_me") is None
assert denied("update_profile", "X")
as_user(admin)
assert call("get_me")["is_admin"] is True, "ADMIN_EMAILS become admins on first sign-in"
as_user(ana)
me = call("get_me")
assert me["name"] == "Ana" and me["is_admin"] is False
assert ana["last_seen"] is not None
as_user(bob)
assert call("get_me")["name"] == "Bob", "a name comes from the email when none is set"
bad(call("update_profile", " x "))
assert ok(call("update_profile", "  Bob   Stone "))["me"]["name"] == "Bob Stone"

# ---------------------------------------------------------------------------------- feedback
as_user(None)
bad(call("submit_feedback", "bug", "hi"))
ok(call("submit_feedback", "bug", "The button is broken", "guest@example.com", {"page": "#home", "evil": "x" * 9999}))
fb = T.feedback.search()[0]
assert fb["name"] == "Guest" and fb["email"] == "guest@example.com" and "evil" not in fb["context"] and fb["status"] == "new"
for i in range(4):
    ok(call("submit_feedback", "idea", "Idea number %d" % i))
bad(call("submit_feedback", "idea", "One too many this hour"), "rate limit")
as_user(ana)
ok(call("submit_feedback", "nonsense-kind", "Signed-in feedback"))
assert T.feedback.get(message="Signed-in feedback")["kind"] == "other"
assert denied("list_feedback")
as_user(admin)
lst = call("list_feedback")
assert lst["counts"]["new"] == 6 and len(lst["items"]) == 6
fid = lst["items"][0]["id"]
ok(call("set_feedback_status", fid, "done", "Fixed it"))
assert call("list_feedback", "done")["items"][0]["note"] == "Fixed it"
bad(call("set_feedback_status", fid, "weird"))
bad(call("set_feedback_status", "nope", "done"))
ok(call("delete_feedback", fid))
assert len(call("list_feedback")["items"]) == 5

# ---------------------------------------------------------------------------------- admin
as_user(ana)
for fn, args in [("admin_overview", ()), ("list_users", ()), ("set_admin", (bob.get_id(), True)), ("demo_load", ()), ("demo_remove", ())]:
    assert denied(fn, *args), fn
as_user(admin)
ov = call("admin_overview")
assert ov["users"] == 3 and ov["admins"] == 1 and ov["feedback_new"] == 5
assert len(call("list_users")["users"]) == 3 and len(call("list_users", "bob")["users"]) == 1
ok(call("set_admin", bob.get_id(), True))
assert bob["is_admin"] is True
bad(call("set_admin", admin.get_id(), False), "can't remove your own admin")
ok(call("set_enabled", bob.get_id(), False))
assert bob["enabled"] is False
bad(call("set_enabled", admin.get_id(), False))
ok(call("set_enabled", bob.get_id(), True))
ok(call("set_admin", bob.get_id(), False))
assert bob["is_admin"] is False

# ---------------------------------------------------------------------------------- the stage (demo data loads on first visit)
DD = M["DemoData"]
carl = person("carl@example.com", "Carl")
as_user(None)
st = call("get_stage")
assert DD.state() == "loaded", "demo loads on first visit"
assert len(st["songs"]) == min(12, len(DD.SONGS)) and st["counts"]["songs"] == len(DD.SONGS) + len(DD.CHALLENGE_SONGS)
assert st["spotlight"] and st["spotlight"][0]["featured"], "staff picks lead the spotlight"
assert all(not s["upvoted"] and not s["mine"] for s in st["songs"])
assert "@" not in json.dumps(st), "no emails on the stage"
assert all(s["scene"] == "poetry" for s in call("get_stage", "poetry")["songs"])
assert len(call("shuffle", "rap", 3)["songs"]) == 3
for r in T.songs.search(is_demo=True):
    assert r["upvotes"] == len(T.upvotes.search(song=r)) and r["review_count"] == len(T.reviews.search(song=r)), "demo counts match"
sid = T.songs.get(title="Banana Moon").get_id()
g = ok(call("get_song", sid))
assert g["song"]["sections"] and g["reviews"] and not g["can_review"] and g["criteria"] == ["Hook", "Story", "Singability"]
assert g["reviews"][0]["fav_line"] in g["song"]["excerpt"] + [ln for s in g["song"]["sections"] for ln in s["text"].split("\n")] or not g["reviews"][0]["fav_line"]
bad(call("get_song", "nope"))
for fn, args in [("my_songs", ()), ("create_song", ("rap",)), ("save_song", (sid, {})), ("toggle_upvote", (sid,)),
                 ("save_review", (sid, 5, 5, 5, "Great stuff here")), ("delete_review", ("x",)), ("promote_song", (sid,)),
                 ("report_song", (sid, "spam")), ("remix_song", (sid,)), ("get_bunch", ()), ("get_draft", (sid,)),
                 ("set_published", (sid, True)), ("delete_song", (sid,))]:
    assert denied(fn, *args), fn

# ---------------------------------------------------------------------------------- the studio
as_user(ana)
new = ok(call("create_song", "poetry", "  My   First  ", [{"kind": "Stanza", "text": "a line\nanother line"}, {"kind": "Weird", "text": "x"}, "junk"]))["song"]
assert new["status"] == "draft" and new["beat"] == "iambic" and new["title"] == "My First"
assert [s["kind"] for s in new["sections"]] == ["Stanza", "Verse"]
nid = new["id"]
as_user(bob)
bad(call("get_song", nid), "drafts are private")
bad(call("save_song", nid, {"title": "Hacked"}))
bad(call("get_draft", nid))
bad(call("set_published", nid, True))
bad(call("delete_song", nid))
as_user(ana)
ok(call("save_song", nid, {"title": "Night Bus", "beat": "trochaic", "bpm": 999, "mood": "Dreamy", "bars_per_line": 2, "scene": "nope",
                           "sections": [{"kind": "Stanza", "text": "Tell the driver I'm asleep\nkeep the change and keep the street"}]}))
r = T.songs.get_by_id(nid)
assert r["title"] == "Night Bus" and r["beat"] == "trochaic" and r["bpm"] == 180 and r["scene"] == "poetry"
assert r["bars_per_line"] == 2 and r["mood"] == "Dreamy"
ok(call("save_song", nid, {"beat": "nonsense", "mood": "nonsense"}))
assert r["beat"] == "trochaic" and r["mood"] == ""
bad(call("save_song", nid, "not a dict"))
ok(call("set_published", nid, True))
assert ok(call("get_song", nid))["song"]["status"] == "published"
bad(call("save_song", nid, {"sections": [{"kind": "Verse", "text": "one line"}]}), "published songs keep 2+ lines")
blank = ok(call("create_song", "rap"))["song"]
bad(call("set_published", blank["id"], True), "empty songs can't be shared")
ok(call("save_song", blank["id"], {"sections": [{"kind": "Verse", "text": "one\ntwo"}]}))
bad(call("set_published", blank["id"], True), "a song needs a title to be shared")
mine = call("my_songs")
assert len(mine["songs"]) == 2 and mine["totals"]["published"] == 1 and mine["totals"]["drafts"] == 1
assert ok(call("get_draft", nid))["song"]["title"] == "Night Bus"

# ---------------------------------------------------------------------------------- upvotes + the Bunch
bad(call("toggle_upvote", nid), "can't upvote your own song")
before = T.songs.get_by_id(sid)["upvotes"]
assert call("toggle_upvote", sid)["upvoted"] is True and T.songs.get_by_id(sid)["upvotes"] == before + 1
assert call("get_song", sid)["song"]["upvoted"] is True
assert [s["id"] for s in call("get_bunch")["songs"]] == [sid], "upvoted songs are saved to the bunch"
assert call("toggle_upvote", sid)["upvoted"] is False and T.songs.get_by_id(sid)["upvotes"] == before
assert call("get_bunch")["songs"] == []
call("toggle_upvote", sid)
bad(call("toggle_upvote", blank["id"]), "drafts can't be upvoted")
bad(call("toggle_upvote", "nope"))

# ---------------------------------------------------------------------------------- reviews
as_user(bob)
bad(call("save_review", nid, 0, 3, 3, "Lovely rhythm in this"), "ratings are 1 to 5")
bad(call("save_review", nid, 4, 4, 4, "short"), "a review needs words")
rv = ok(call("save_review", nid, 4, 5, 3, "Lovely trochees, the street rhyme lands.", "keep the change and keep the street"))
assert rv["review_count"] == 1 and rv["review"]["fav_line"] == "keep the change and keep the street"
ok(call("save_review", nid, 5, 5, 5, "Updated: even better on a second read.", "not a real line"))
assert len(T.reviews.search(song=T.songs.get_by_id(nid))) == 1, "one review per person, updated in place"
assert T.songs.get_by_id(nid)["rating"] == 5 and T.reviews.get(author=bob)["fav_line"] == "", "a made-up favourite line is dropped"
g = ok(call("get_song", nid))
assert g["my_review"] and g["can_review"] and g["reviews"][0]["mine"] and g["criteria"] == ["Rhythm", "Imagery", "Resonance"]
as_user(ana)
bad(call("save_review", nid, 5, 5, 5, "My own song is great"), "no reviewing your own song")
bad(call("delete_review", g["reviews"][0]["id"]), "can't delete someone else's review")
as_user(bob)
ok(call("delete_review", g["reviews"][0]["id"]))
assert T.songs.get_by_id(nid)["review_count"] == 0 and T.songs.get_by_id(nid)["rating"] is None

# ---------------------------------------------------------------------------------- promotions (the Spotlight)
ok(call("promote_song", nid))
bad(call("promote_song", nid), "once per song per week")
others = [x for x in T.songs.search(status="published") if x["owner"] != bob][:4]
ok(call("promote_song", others[0].get_id()))
ok(call("promote_song", others[1].get_id()))
bad(call("promote_song", others[2].get_id()), "3 promotions a week")
assert call("get_stage")["promos_left"] == 0
assert any(s["id"] == nid for s in call("get_stage")["spotlight"]), "promoted songs reach the spotlight"
as_user(ana)
bad(call("promote_song", nid), "can't promote your own song")

# ---------------------------------------------------------------------------------- remix
as_user(bob)
rx = ok(call("remix_song", nid))["song"]
assert rx["remix_of"]["id"] == nid and rx["status"] == "draft" and rx["title"].endswith("(remix)")
bad(call("remix_song", blank["id"]), "drafts can't be remixed")

# ---------------------------------------------------------------------------------- charts + writer pages
as_user(None)
wk = call("get_charts", None, "week")["songs"]
assert wk and all(wk[i]["score"] >= wk[i + 1]["score"] for i in range(len(wk) - 1))
al = call("get_charts", "pop", "all")["songs"]
assert al and all(s["scene"] == "pop" for s in al) and al[0]["upvotes"] >= al[-1]["upvotes"]
assert call("get_charts", None, "reviewed")["songs"][0]["score"] >= 4
assert call("get_charts", None, "weird")["period"] == "all"
w = ok(call("get_writer", ana.get_id()))
assert w["writer"]["name"] == "Ana" and [s["id"] for s in w["songs"]] == [nid] and "email" not in w["writer"]
assert ok(call("get_writer", T.users.get(email="kofi.demo@example.com").get_id()))["totals"]["songs"] >= 2, "demo writers have pages"
bad(call("get_writer", "nope"))

# ---------------------------------------------------------------------------------- reports + moderation
as_user(ana)
bad(call("report_song", nid, "spam"), "can't report your own song")
for who in (bob, admin, carl):
    as_user(who)
    bad(call("report_song", sid, "bogus"))
    ok(call("report_song", sid, "spam", "Looks like an ad"))
    if who == bob:
        assert "already" in ok(call("report_song", sid, "spam"))["message"], "a second report from the same person is a no-op"
assert T.songs.get_by_id(sid)["hidden"] is True, "three reports from different people hide a song"
as_user(ana)
bad(call("get_song", sid), "hidden songs are off the stage")
for fn, args in [("admin_songs", ()), ("admin_set_song", (sid, True, None)), ("list_reports", ()), ("resolve_report", ("x", "hide"))]:
    assert denied(fn, *args), fn
as_user(admin)
assert ok(call("get_song", sid)), "admins still see hidden songs"
reps = call("list_reports")
assert reps["open"] == 3 and reps["reports"][0]["song"]["id"] == sid
bad(call("resolve_report", reps["reports"][0]["id"], "nuke"))
bad(call("resolve_report", "nope", "hide"))
ok(call("resolve_report", reps["reports"][0]["id"], "dismiss"))
assert call("list_reports")["open"] == 0 and T.songs.get_by_id(sid)["hidden"] is False, "dismissing unhides and resolves them all"
ok(call("admin_set_song", nid, True, None))
assert T.songs.get_by_id(nid)["featured"] is True
ok(call("admin_set_song", nid, None, True))
assert T.songs.get_by_id(nid)["hidden"] is True and any(s["id"] == nid for s in call("admin_songs", None, "hidden")["songs"])
assert call("admin_songs", "night")["total"] >= 1 and call("admin_songs", None, "drafts")["total"] >= 2
ov = call("admin_overview")
assert ov["reports_open"] == 0 and ov["songs"] >= 1 and ov["reviews"] >= 1
ok(call("admin_set_song", nid, False, False))
bad(call("admin_set_song", "nope", True))

# ---------------------------------------------------------------------------------- profile: scene + bio
as_user(ana)
me = ok(call("update_profile", "Ana", "poetry", "Bus poet."))["me"]
assert me["scene"] == "poetry" and me["bio"] == "Bus poet."
assert ok(call("update_profile", "Ana", "metal"))["me"]["scene"] == ""

# ---------------------------------------------------------------------------------- deleting a song takes its children with it
as_user(ana)
ok(call("delete_song", nid))
assert T.songs.get_by_id(rx["id"])["remix_of"] is None, "remixes lose the link, not the song"
for t in (T.upvotes, T.reviews, T.promotions, T.reports):
    assert all(x["song"] is None or x["song"].get_id() != nid for x in t.search())
as_user(bob)
ok(call("delete_song", rx["id"]))
as_user(admin)
ok(call("delete_song", blank["id"]), "admins can delete anything")

# ---------------------------------------------------------------------------------- demo data: remove, stays removed, reload
as_user(admin)
ok(call("demo_remove"))
assert DD.state() == "removed" and not T.users.search(is_demo=True) and not T.songs.search(is_demo=True)
assert not T.upvotes.search() and not T.reviews.search(), "members' upvotes on demo songs go with them"
assert call("get_stage")["counts"]["songs"] == 0
as_user(None)
call("get_stage")
assert DD.state() == "removed", "removed demo data doesn't come back by itself"
as_user(admin)
ok(call("demo_load"))
ok(call("demo_load"))
assert call("get_stage")["counts"]["songs"] == len(DD.SONGS) + len(DD.CHALLENGE_SONGS), "reloading replaces the demo instead of doubling it"

# ---------------------------------------------------------------------------------- merging: nobody loses a line
G = M["Merge"]


def sec(i, text, kind="Verse", by=None):
    return {"id": i, "kind": kind, "text": text, "by": by or [""] * len(text.split("\n"))}


def merged(b, m, t, me="me"):
    out, clashes = G.merge_sections([sec("a", b)], [sec("a", m)], [sec("a", t)], me)
    return out[0]["text"], out[0]["by"], clashes


assert merged("one\ntwo", "one!\ntwo", "one\ntwo?")[0] == "one!\ntwo?", "neighbouring lines edited by two people"
assert merged("one", "one\nmine", "one\nyours")[0] == "one\nyours\nmine"
x = merged("the cat sat", "the cat sat down", "the black cat sat")
assert x[0] == "the black cat sat\nthe cat sat down" and x[2] == 1, "the same line: both versions stay"
assert merged("a line\nb line\nc line", "a line\nc line", "a line\nb line, longer\nc line")[0] == "a line\nb line, longer\nc line", "an edit beats a delete"
assert merged("a line\nb line", "b line", "a line\nb line")[0] == "b line", "a plain delete goes through"
assert merged("", "I love the", "I love", "me")[0].count("I love") == 2
assert G.merge_lines([""], ["I love the"], ["I love"], ["me"], "me")[0] == ["I love the"], "my own half-typed line doesn't come back"
assert merged("oh", "oh\nla\nla", "oh")[0] == "oh\nla\nla", "a line may be repeated"
out, _ = G.merge_sections([sec("a", "x"), sec("b", "y")], [sec("a", "x")], [sec("a", "x"), sec("b", "y y y")], "me")
assert [s["id"] for s in out] == ["a", "b"], "a section I deleted stays if someone just wrote in it"
out, _ = G.merge_sections([sec("a", "x"), sec("b", "y")], [sec("b", "y"), sec("a", "x")], [sec("a", "x"), sec("b", "y"), sec("c", "new")], "me")
assert [s["id"] for s in out] == ["b", "a", "c"], "I move sections while someone adds one"
import random as _r  # noqa: E402
_r.seed(7)
WORDS = "moon rail coat glass river lamp salt drum window paper street honey".split()
for trial in range(1500):
    base = [" ".join(_r.choice(WORDS) for _ in range(3)) for _ in range(_r.randint(0, 6))]
    sides = []
    for who in "MT":
        lines = list(base)
        fresh = []
        for step in range(_r.randint(0, 4)):
            line = "%s%d %s" % (who, step, " ".join(_r.choice(WORDS) for _ in range(3)))
            if lines and _r.random() < .4:
                lines[_r.randrange(len(lines))] = line
            elif lines and _r.random() < .2:
                lines.pop(_r.randrange(len(lines)))
            else:
                lines.insert(_r.randint(0, len(lines)), line)
        sides.append((lines, [x for x in lines if x[0] == who]))
    got, by, _ = G.merge_lines(base, sides[0][0], sides[1][0], [""] * len(sides[1][0]), "me")
    assert len(got) == len(by)
    for x in sides[0][1] + sides[1][1]:
        assert x in got, ("a new line was lost", base, sides, got)
    for x in base:
        if x in sides[0][0] and x in sides[1][0]:
            assert x in got, ("an untouched line was lost", x, base, sides, got)

# ---------------------------------------------------------------------------------- write together
as_user(ana)
song = ok(call("create_song", "pop", "Porch Light", [{"kind": "Verse", "text": "porch light on\nkeys in the bowl"}]))["song"]["id"]
i = ok(call("together_invite", song))["together"]
code = i["code"]
assert len(code) >= 8 and i["ready"] and i["owner"] and i["used"] == 0
as_user(bob)
bad(call("get_draft", song), "a draft is closed before you join")
bad(call("save_song", song, {"title": "Mine now"}))
bad(call("together_invite", song), "only the owner invites")
bad(call("together_peek", "nonsense-code"))
pk = ok(call("together_peek", code))
assert pk["title"] == "Porch Light" and "porch light on" not in json.dumps(pk), "the invite doesn't show the words"
assert ok(call("together_join", code))["song_id"] == song
as_user(carl)
bad(call("together_join", code), "a link works once")
bad(call("get_draft", song))
bad(call("drafts_list", song))
as_user(ana)
A = ok(call("get_draft", song))["song"]
assert "code" in A["together"] and A["together"]["code"] == ""
as_user(bob)
B = ok(call("get_draft", song))["song"]
assert A["sections"] == B["sections"] and B["together"]["owner"] is False
b2 = [dict(B["sections"][0], text="porch light on\nkeys in the bowl\nBob's line")]
as_user(bob)
ok(call("save_song", song, {"sections": b2}, B["sections"]))
as_user(ana)
a2 = [dict(A["sections"][0], text="porch light on, still on\nkeys in the bowl"), {"id": "n1", "kind": "Chorus", "text": "Ana's hook"}]
r = ok(call("save_song", song, {"sections": a2, "title": "Porch Light Song"}, A["sections"]))
assert r["desk"]["sections"][0]["text"] == "porch light on, still on\nkeys in the bowl\nBob's line" and r["desk"]["sections"][1]["text"] == "Ana's hook"
cr = {c["names"]: c["lines"] for c in ok(call("together_sync", song, 0, "Verse"))["together"]["credits"]}
assert cr == {"Ana": 3, "Bob Stone": 1}, cr
as_user(bob)
sy = ok(call("together_sync", song, 1, "Chorus"))
assert sy["desk"]["title"] == "Porch Light Song" and [p["here"] for p in sy["together"]["people"]] == [True, True]
assert "desk" not in ok(call("together_sync", song, sy["rev"], "Chorus")), "nothing new: no words sent"
bad(call("set_published", song, True), "only the owner shares")
bad(call("trash_song", song))
bad(call("delete_song", song))
assert song in [s["id"] for s in call("my_songs")["songs"]]
as_user(ana)
ok(call("set_published", song, True))
g = ok(call("get_song", song))
assert [w["name"] for w in g["song"]["with"]] == ["Bob Stone"] and "@" not in json.dumps(g)
as_user(bob)
bad(call("toggle_upvote", song), "a co-writer can't give their own song a banana")
bad(call("save_review", song, 5, 5, 5, "We wrote this and it is great"))
bad(call("promote_song", song))
assert song in [s["id"] for s in ok(call("get_writer", bob.get_id()))["songs"]]
ok(call("together_leave", song))
bad(call("get_draft", song), "gone after leaving")
bad(call("toggle_upvote", song), "still their song after leaving")
as_user(ana)
assert [w["name"] for w in ok(call("get_song", song))["song"]["with"]] == ["Bob Stone"], "lines keep their name"
assert "Bob Stone" in M["SongLinks"].song_html(T.songs.get_by_id(song), "x")
bad(call("save_song", song, {"sections": [{"kind": "Verse", "text": "x" * 3001}]}), "too long is said, not cut")

# ---------------------------------------------------------------------------------- drafts
d = ok(call("drafts_list", song))
assert [x["kind"] for x in d["drafts"]][-1] == "first" and d["drafts"][0]["kind"] == "shared", d
first = d["drafts"][-1]["id"]
ok(call("save_song", song, {"sections": [{"kind": "Verse", "text": "all gone\nstart again"}]}))
d = ok(call("drafts_list", song))
o = ok(call("draft_open", d["drafts"][0]["id"]))
assert o["back"] >= 3 and o["away"] == 2
as_user(carl)
bad(call("draft_open", first), "other people's drafts are closed")
bad(call("draft_restore", first))
bad(call("draft_record", song))
as_user(ana)
r = ok(call("draft_restore", d["drafts"][0]["id"]))
assert "Bob's line" in json.dumps(r["desk"]["sections"])
assert any("all gone" in json.dumps(v["sections"]) for v in T.song_versions.search()), "what was there is kept before a restore"
rec = ok(call("draft_record", song))["text"]
assert "not a copyright registration" in rec and "Bob Stone" in rec and "fingerprint" in rec
LT, DR = M["Lifetime"], M["Drafts"]
real = LT.unlocked
LT.unlocked = lambda user=None, s=None, was_free=False: False
for n in range(20):
    ok(call("save_song", song, {"sections": [{"kind": "Verse", "text": "take %d\nand another" % n}]}))
    DR.keep(T.songs.get_by_id(song), ana, "auto")
vs = DR.versions(T.songs.get_by_id(song))
assert len(vs) == DR.KEEP_FREE and vs[-1]["kind"] == "first" and any(v["kind"] == "shared" for v in vs), [v["kind"] for v in vs]
two = ok(call("create_song", "rap", "Second Seat", [{"kind": "Verse", "text": "a\nb"}]))["song"]["id"]
c2 = ok(call("together_invite", two))["together"]["code"]
as_user(bob)
ok(call("together_join", c2))
as_user(ana)
assert bad(call("together_invite", two))["locked"] is True, "a second co-writer is part of lifetime access"
LT.unlocked = real
assert ok(call("together_invite", two))["together"]["code"], "gate off: room for more"

# ---------------------------------------------------------------------------------- the bin + export
ok(call("trash_song", song))
assert song not in [s["id"] for s in call("my_songs")["songs"]] and call("my_songs")["bin"][0]["id"] == song
bad(call("get_song", song), "off the Stage at once")
bad(call("get_draft", song))
bad(call("save_song", song, {"title": "x"}))
as_user(bob)
bad(call("restore_song", song))
as_user(ana)
ok(call("restore_song", song))
assert ok(call("get_draft", song))["song"]["status"] == "draft"
tx = ok(call("export_songs"))
assert "take 19" in tx["text"] and "@" not in tx["text"]
ok(call("trash_song", song))
T.songs.get_by_id(song)["updated"] = now - dt.timedelta(days=31)
assert call("my_songs")["bin"] == [] and T.songs.get_by_id(song) is None and not [v for v in T.song_versions.search() if v["song"] is None or v["song"].get_id() == song]
ok(call("delete_song", two))
assert not T.song_writers.search()

# ---------------------------------------------------------------------------------- following
f = ok(call("toggle_follow", bob.get_id()))["follow"]
assert f["following"] and f["followers"] == 1
bad(call("toggle_follow", ana.get_id()), "not yourself")
bad(call("toggle_follow", "nope"))
as_user(bob)
assert [e["kind"] for e in call("my_activity")["events"]] == ["follow"]
bs = ok(call("create_song", "rap", "Followed", [{"kind": "Verse", "text": "one\ntwo"}]))["song"]["id"]
ok(call("set_published", bs, True))
as_user(ana)
assert [s["id"] for s in call("get_stage")["following"]] == [bs]
assert ok(call("toggle_follow", bob.get_id()))["follow"]["following"] is False and call("get_stage")["following"] == []

# ---------------------------------------------------------------------------------- round 2: names, languages, mood packs
zed = person("zed.secret@example.com")
as_user(zed)
assert call("get_me")["name"] == "Zed.secret" and call("get_me")["named"] is False, "your own page may use your own address"
zs = ok(call("create_song", "rap", "Quiet", [{"kind": "Verse", "text": "one line\nand another"}]))["song"]["id"]
ok(call("set_published", zs, True))
as_user(None)
g = ok(call("get_song", zs))
assert g["song"]["author"]["name"] == "A Yabanana writer" and "zed" not in json.dumps(g).lower(), "never a name out of an address"
assert "zed" not in M["SongLinks"].song_html(T.songs.get_by_id(zs), "x").lower()
as_user(zed)
assert ok(call("save_song", zs, {"lang": "fr"}))["desk"]["lang"] == "fr" and ok(call("get_draft", zs))["song"]["lang"] == "fr"
assert ok(call("save_song", zs, {"lang": "xx"}))["desk"]["lang"] == "fr"
anvil.secrets.SECRETS["stripe_secret_key"] = "sk_test_123"
r = ok(call("save_song", zs, {"beat": "undertow", "bpm": 136, "sections": [{"kind": "Verse", "text": "one line\nand another\nthird"}]}))
assert r["beat_locked"] and r["desk"]["beat"] == "boombap" and r["desk"]["bpm"] == 90 and "third" in r["desk"]["sections"][0]["text"], "words saved, beat kept"
assert ok(call("save_song", zs, {"beat": "nightbus"}))["desk"]["beat"] == "nightbus", "the first pack is free"
T.songs.get_by_id(zs)["beat"] = "undertow"
assert not ok(call("save_song", zs, {"beat": "undertow", "bpm": 130}))["beat_locked"], "a beat that is in the song stays usable"
anvil.secrets.SECRETS["stripe_secret_key"] = ""
assert ok(call("save_song", zs, {"beat": "ironworks"}))["desk"]["beat"] == "ironworks", "gate off: all free"
ok(call("set_published", zs, False))

# ---------------------------------------------------------------------------------- the word filter
F = M["WordFilter"]
for t in ("class assessment in Scunthorpe", "a cockpit, a peacock and Dickens", "the shiitake was bitter", "140 thoughts on the 5th floor", "pass the glass"):
    assert F.find(t, "en") == [], (t, F.find(t, "en"))
for t in ("le concours de circonstances", "je suis en retard", "les p'tits chats dans la constitution", "la reconnaissance, le calcul", "il habite ici", "une dispute", "la concierge"):
    assert F.find(t, "fr") == [], (t, F.find(t, "fr"))
for t in ("con artist", "a bite of cake", "the chalice"):
    assert F.find(t, "en") == [], t
for t in ("what the FUCK", "sh1t", "a$$ kicked", "fuuuuck", "f*ck", "f u c k", "f.u.c.k off", "bitches!", "putain"):
    assert F.find(t, "en"), t
for t in ("Tabarnak!", "câlice", "PUTAIN", "des connards", "enculé", "p.u.t.e"):
    assert F.find(t, "fr"), t
assert F.find("banana split", "en", add=["banana"]) == ["banana"] and F.find("shit", "en", off=["shit"]) == []

# ---------------------------------------------------------------------------------- workshop rooms
def guest(key):
    anvil.users.CURRENT[0] = None
    anvil.server.session.use("guest-" + key)

as_user(None)
for fn, args in (("rooms_home", ()), ("room_create", ({},)), ("room_lead", ("x",)), ("room_set", ("x", {})), ("room_step", ("x", "show")),
                 ("room_verse", ("x", "y", "show")), ("room_delete", ("x",)), ("room_words", ("fr",)), ("friend_list", ("x",)), ("friend_send", ("x", [])),
                 ("friend_close", ("x",)), ("friend_decide", ("x", True))):
    assert denied(fn, *args), fn
as_user(ana)
rid = ok(call("room_create", {"title": "Class 8B", "theme": "Rain", "beat": "undertow", "minutes": 5, "lines": 4, "bpm": 9999}, {"leader": "Ms A", "lang": "en"}))["id"]
room = ok(call("room_lead", rid))["room"]
code = room["code"]
assert len(code) == 8 and room["status"] == "lobby" and room["bpm"] == 180 and room["opts"]["filter"] and room["opts"]["days"] == 7
as_user(bob)
for fn, args in (("room_lead", (rid,)), ("room_set", (rid, {"title": "x"})), ("room_step", (rid, "start")), ("room_delete", (rid,)), ("room_verse", (rid, "x", "hide"))):
    bad(call(fn, *args), fn)
assert call("rooms_home")["rooms"] == [], "other members don't see the room"
guest("a")
look = ok(call("room_look", code[:4].upper() + " " + code[4:]))
assert look["title"] == "Class 8B" and look["leader"] == "Ms A" and "@" not in json.dumps(look) and "people" not in look
bad(call("room_look", "aaaaaaaa"))
for n in ("x", "me@home.com", "call 5145551234", "fuck", "A very long name with a surname in it"):
    bad(call("room_join", code, n), n)
ta = ok(call("room_join", code, "Léa"))["token"]
guest("b")
tb = ok(call("room_join", code, "léa"))["token"]
v = ok(call("room_me", tb, True))["room"]
assert v["me"]["name"] == "léa 2" and v["n"] == 2 and "verses" not in v and "Léa" not in json.dumps(v, ensure_ascii=False), "guests don't see each other"
assert "verse" not in json.dumps(v) and v["skip"]
bad(call("room_write", ta, "too early"))
as_user(ana)
ok(call("room_step", rid, "start"))
bad(call("room_step", rid, "start"), "twice")
assert ok(call("room_set", rid, {"theme": "changed"}))["room"]["theme"] == "Rain", "the task stays once people write"
guest("a")
ok(call("room_write", ta, "rain on the roof\nI wrote a poof", True))
guest("b")
ok(call("room_write", tb, "this is shit\nall of it"))
assert "verses" not in call("room_me", tb)["room"]
assert "shit" not in json.dumps(call("room_me", tb)), "the filter's finding is for the leader"
as_user(ana)
ppl = {p["name"]: p for p in ok(call("room_lead", rid))["room"]["people"]}
assert ppl["Léa"]["shown"] and ppl["Léa"]["done"] and ppl["léa 2"]["held"] and ppl["léa 2"]["hits"] == ["shit"] and not ppl["léa 2"]["shown"]
ok(call("room_step", rid, "show"))
guest("a")
v = ok(call("room_me", ta))["room"]
assert [x["name"] for x in v["verses"]] == ["Léa"] and v["verses"][0]["mine"] and v["me"]["shown"]
bad(call("room_write", ta, "after the end"))
as_user(ana)
ok(call("room_verse", rid, ppl["léa 2"]["id"], "show"))
ok(call("room_verse", rid, ppl["Léa"]["id"], "hide"))
guest("a")
v = ok(call("room_me", ta))["room"]
assert [x["name"] for x in v["verses"]] == ["léa 2"] and v["me"]["shown"] is False
as_user(ana)
ok(call("room_set", rid, None, {"names": False}))
guest("a")
assert [x["name"] for x in call("room_me", ta)["room"]["verses"]] == [""], "without names"
as_user(ana)
assert ok(call("room_set", rid, None, {"add": "roof, Poof!"}))["room"]["opts"]["add"] == ["roof", "poof"]
assert [p for p in call("room_lead", rid)["room"]["people"] if p["name"] == "Léa"][0]["held"], "a changed list looks at written verses again"
# time is up by itself, two more minutes, the locked door, removing someone
ok(call("room_step", rid, "back"))
ok(call("room_step", rid, "more"))
row = T.rooms.search(code=code)[0]
row["ends"] = now - dt.timedelta(minutes=1)
assert ok(call("room_lead", rid))["room"]["status"] == "review"
guest("a")
r = bad(call("room_write", ta, "late"))
assert r["over"]
bad(call("room_join", code, "Late"))
as_user(ana)
ok(call("room_step", rid, "more"))
ok(call("room_set", rid, {"locked": True}))
guest("c")
bad(call("room_join", code, "Cleo"), "door closed")
as_user(ana)
ok(call("room_set", rid, {"locked": False}))
ok(call("room_verse", rid, ppl["Léa"]["id"], "remove"))
guest("a")
assert call("room_me", ta)["gone"] and call("room_write", ta, "x")["gone"] and call("room_me", "x" * 30)["gone"] and call("room_me", None)["gone"]
# limits with the gate on; the Leader pack
anvil.secrets.SECRETS["stripe_secret_key"] = "sk_test_123"
as_user(ana)
r = bad(call("room_create", {}))
assert r["locked"], "one open room is free"
for i in range(7):
    guest("n%d" % i)
    ok(call("room_join", code, "Kid %d" % i))
guest("n9")
assert "full" in bad(call("room_join", code, "Too many"))["error"], "8 people are free"
as_user(ana)
T.lifetime_purchases.add_row(user=ana, status="paid", product="leader", created=now, session="cs_test_l", payment_intent="pi_l")
assert call("rooms_home")["limits"]["people"] == 40 and M["Lifetime"].unlocked(ana) and call("lifetime_status")["leader"]["has"]
rid2 = ok(call("room_create", {}))["id"]
guest("n9")
ok(call("room_join", code, "Too many"))
as_user(bob)
T.lifetime_purchases.add_row(user=bob, status="paid", created=now, session="cs_test_b", payment_intent="pi_b")
assert call("rooms_home")["limits"]["people"] == 8 and call("lifetime_status")["leader"]["price"] == 20.0, "the difference"
for r in T.lifetime_purchases.search():
    r.delete()
anvil.secrets.SECRETS["stripe_secret_key"] = ""
# leaving erases; the end of the days: refused at once, erased when somebody opens the app
guest("b")
n = len(T.room_people.search())
ok(call("room_leave", tb))
assert len(T.room_people.search()) == n - 1 and call("room_me", tb)["gone"]
guest("n9")
tz = ok(call("room_join", code, "Zoe"))["token"]
# a shorter time on an older room: a day is left to print the booklet, and saving again never makes it longer
as_user(ana)
was = row["created"]
row["created"] = now - dt.timedelta(days=3)
row["delete_at"] = now + dt.timedelta(days=4)
ok(call("room_set", rid, {}, {"days": 1}))
left = row["delete_at"]
assert dt.timedelta(hours=23) < left - now < dt.timedelta(hours=25), left
ok(call("room_set", rid, {}, {"days": 1}))
assert row["delete_at"] == left, "saved again: the same moment"
row["created"] = was
guest("n9")
row["delete_at"] = now - dt.timedelta(seconds=5)
assert call("room_me", tz)["gone"]
as_user(ana)
bad(call("room_lead", rid))
as_user(None)
call("get_me")
assert len(T.rooms.search(code=code)) == 0 and len(T.room_people.search()) == 0, "room, names and verses are erased"
as_user(ana)
ok(call("room_delete", rid2))
assert call("rooms_home")["rooms"] == []

# ---------------------------------------------------------------------------------- verse for a friend
as_user(ana)
fs = ok(call("create_song", "rap", "Porch", [{"kind": "Verse", "text": "one\ntwo\nthree\nfour\nfive secret"}]))["song"]["id"]
as_user(bob)
bad(call("friend_send", fs, ["one"]))
bad(call("friend_list", fs))
as_user(ana)
bad(call("friend_send", fs, ["not a line of mine"]))
r = ok(call("friend_send", fs, ["one", "two", "three", "four", "five secret"]))
fc, vid = r["verses"][0]["code"], r["verses"][0]["id"]
guest("f")
o = ok(call("friend_open", fc))
assert o["lines"] == ["one", "two", "three", "four"] and o["by"] == "Ana" and "secret" not in json.dumps(o) and "@" not in json.dumps(o)
bad(call("friend_answer", fc, "", "hey"))
bad(call("friend_answer", fc, "Leo", " \n "))
bad(call("friend_answer", fc, "Leo", "\n".join("abcdefghijk")))
ok(call("friend_answer", fc, "Leo+src:x", "five\nsix", True))
bad(call("friend_answer", fc, "Mia", "me too"), "the first answer wins")
assert "lines" not in call("friend_open", fc) and "six" not in json.dumps(call("friend_open", fc))
as_user(bob)
bad(call("friend_decide", vid, True))
bad(call("friend_close", vid))
as_user(ana)
assert ok(call("get_draft", fs))["song"]["friend"] == 1 and [e for e in call("my_activity")["events"] if e["kind"] == "friend"][0]["who"]["name"] == "Leo src x"
r = ok(call("friend_decide", vid, True))
assert r["desk"]["sections"][-1]["text"] == "five\nsix" and r["verses"][0]["status"] == "accepted" and r["verses"][0]["reply"] == ""
bad(call("friend_decide", vid, True), "once")
assert {c["names"]: c["lines"] for c in ok(call("get_draft", fs))["song"]["together"]["credits"]} == {"Ana": 5, "Leo src x": 2}
ok(call("set_published", fs, True))
guest("f")
assert [w["name"] for w in ok(call("get_song", fs))["song"]["with"]] == ["Leo src x"] and ok(call("friend_open", fc))["song_id"] == fs
as_user(ana)
fc2 = ok(call("friend_send", fs, ["one"]))["verses"][0]["code"]
guest("f")
ok(call("friend_answer", fc2, "Mia", "quiet words", False))
as_user(ana)
v2 = [v for v in call("friend_list", fs)["verses"] if v["status"] == "answered"][0]
ok(call("friend_decide", v2["id"], True))
as_user(None)
assert "Mia" not in json.dumps(call("get_song", fs)), "no name without the box ticked"
as_user(ana)
v3 = ok(call("friend_send", fs, ["two"]))["verses"][0]
ok(call("friend_close", v3["id"]))
guest("f")
bad(call("friend_open", v3["code"]))
as_user(ana)
v4 = ok(call("friend_send", fs, ["two"]))["verses"][0]
guest("f")
ok(call("friend_answer", v4["code"], "Rude", "rude words"))
as_user(ana)
assert ok(call("friend_decide", v4["id"], False))["desk"] is None and "rude" not in json.dumps([dict(r) for r in T.friend_verses.search(status="declined")], default=str).lower()
v5 = ok(call("friend_send", fs, ["two"]))["verses"][0]
T.friend_verses.search(code=v5["code"])[0]["until"] = now - dt.timedelta(seconds=1)
guest("f")
bad(call("friend_open", v5["code"]))
call("get_me")
assert len(T.friend_verses.search(code=v5["code"])) == 0
as_user(ana)
ok(call("delete_song", fs))
assert len(T.friend_verses.search()) == 0

# ---------------------------------------------------------------------------------- Privacy & Terms
if "legal_server" in M:
    as_user(ana)
    st = call("legal_state")
    assert st["signedIn"] and st["accepted_version"] is None
    ok(call("legal_accept", st["version"], "signup"))
    assert ana["legal_source"] == "signup" and call("legal_state")["accepted_version"] == st["version"]

# ---------------------------------------------------------------------------------- every callable is covered by a permission check
# A callable that changes data without require_user / a C.require_* check is a security hole. List the public ones here.
PUBLIC = {"log_client_error", "session_ping", "get_me", "submit_feedback", "get_stage", "shuffle", "get_song", "get_charts", "get_writer", "legal_state", "legal_accept",
          "get_challenge", "challenge_banner", "lifetime_status", "lifetime_confirm",
          "room_look", "room_join", "room_me", "room_write", "room_leave", "friend_open", "friend_answer"}
for name, (f, need) in sorted(anvil.server.CALLABLES.items()):
    if name in PUBLIC:
        continue
    assert need, "%s is callable by anyone: add require_user=True (or list it in PUBLIC in test_server.py)" % name

print("ALL OK (%d server functions)" % len(anvil.server.CALLABLES))
