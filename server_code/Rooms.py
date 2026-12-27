"""Workshop rooms: a leader opens a room, picks a beat, a theme and a time; people join on their own device with a code, without
an account, and everyone's verse is shown together at the end, after the leader looked at them.

Made so that a class can use it:
  - a guest gives a first name or a nickname and a verse. No account, no email, no recording, nothing on the Stage.
  - guests never see each other before the end, and then only the names and verses the leader lets through. No chat.
  - a word filter (WordFilter.py) holds a verse back until the leader decides; the leader can change the list.
  - after opts.days the room can't be opened any more, and it is erased the next time anyone opens Yabanana (there is
    no background job). The leader can delete it at once.
Steps (rooms.status): lobby -> writing -> review (time is up, or the leader stopped) -> show -> closed. The server decides
what each step allows; "writing" turns into review by itself when the time is over.

Tables: rooms, room_people. A guest is known by a random token kept in their browser; only its hash is stored.
Room for: PEOPLE_FREE people in ROOMS_FREE open room, more with the Leader pack (Lifetime.leader).
Every safety setting is free.
"""
import base64
import datetime as dt
import hashlib
import json
import re
import secrets

import anvil.server
from anvil.tables import app_tables
import anvil.tables as tables
import anvil.tables.query as q

from . import common as C
from . import Lifetime
from . import Songs as S
from . import WordFilter as F

PEOPLE_FREE, PEOPLE_PACK = 8, 40
ROOMS_FREE, ROOMS_PACK = 1, 10
LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"   # no l, o, i, 0, 1: codes are read off a board
CODE_LEN = 8
MINUTES = (3, 5, 8, 10, 15, 20, 30, 45)
DAYS = (1, 7, 30)
LINES = (2, 4, 8, 12, 16)
VERSE_MAX, NAME_MAX = 1500, 20
GRACE = dt.timedelta(seconds=10)   # a verse on its way when the time ends still counts
HERE = dt.timedelta(seconds=30)
NOT_YET = "Workshop rooms aren't open yet. Check back soon!"
GONE = "This room is closed or the code is wrong. Check it with the person who gave it to you."
OUT = "You're not in this room any more. Ask the leader if you want to come back in."


def ready():
    return C.table("rooms") is not None and C.table("room_people") is not None


def _hash(token):
    return hashlib.sha256(("yabanana room " + str(token)).encode("utf-8")).hexdigest()


def clean_code(code):
    """The code as people type it: capitals, spaces and dashes don't matter."""
    c = re.sub(r"[^a-z0-9]", "", str(code or "").lower())
    return c if len(c) == CODE_LEN else ""


def alive(r):
    return r is not None and (r["delete_at"] is None or C.aware(r["delete_at"]) > C.now())


def phase(r):
    if r["status"] == "writing" and r["ends"] is not None and C.now() > C.aware(r["ends"]):
        return "review"
    return r["status"]


def purge(most=5):
    """Erase rooms whose time is over. Called when somebody opens the app or a room page."""
    if not ready():
        return 0
    n = 0
    for r in list(app_tables.rooms.search(delete_at=q.less_than(C.now())))[:most]:
        try:
            C.again(_erase, r.get_id())
            n += 1
        except Exception as e:  # someone else is erasing it right now
            print("room purge: %r" % (e,))
    return n


@tables.in_transaction
def _erase(room_id):
    r = app_tables.rooms.get_by_id(room_id)
    if r is None:
        return
    for p in list(app_tables.room_people.search(room=r)):
        p.delete()
    r.delete()


def limits(me):
    pack = Lifetime.leader(me)
    return {"pack": pack, "people": PEOPLE_PACK if pack else PEOPLE_FREE, "rooms": ROOMS_PACK if pack else ROOMS_FREE,
            "people_pack": PEOPLE_PACK, "rooms_pack": ROOMS_PACK}


def _opts(r):
    o = dict(r["opts"] or {})
    return {"filter": o.get("filter", True), "add": o.get("add") or [], "off": o.get("off") or [], "names": o.get("names", True),
            "days": o.get("days", 7), "leader": o.get("leader") or "", "lang": o.get("lang") or "en"}


def _pick(value, allowed, default):
    try:
        v = int(value)
    except (TypeError, ValueError):
        return default
    return v if v in allowed else default


def _name_ok(name, lang, add, off):
    """'' or what is wrong with a guest's name. Always filtered: a name is the first thing everybody sees."""
    if len(name) < 2:
        return "Type a first name or a nickname, at least 2 letters."
    if "@" in name or re.search(r"\d{4,}|www|http|\.(com|ca|net|org|fr)\b", name, re.I):
        return "Just a first name or a nickname, please: no email, number or address."
    if F.find(name, lang, add, off):
        return "Please pick another name."
    return ""


# ------------------------------------------------------------------------------------------------ the leader
def _mine(room_id, me):
    r = C.row_by_id(app_tables.rooms, room_id) if ready() else None
    return r if r is not None and r["owner"] == me and alive(r) else None


def _checked(data, me, old=None):
    """The room's settings from what the browser sent (missing ones keep the old value)."""
    d = dict(old or {})
    d.update(data if isinstance(data, dict) else {})
    scene = str(d.get("scene") or "")
    scene = scene if scene in S.SCENES else "rap"
    beat = str(d.get("beat") or "")
    beat = beat if beat in S.BEATS else S.DEFAULT_BEAT[scene]
    if beat in S.PAID_BEATS and not Lifetime.unlocked(me):
        beat = S.DEFAULT_BEAT[scene]
    ch = S._changes({"bpm": d.get("bpm") or S.BEATS[beat], "bars_per_line": d.get("bpl") or S.BARS_PER_LINE.get(beat, 1)})
    return {"title": C.text(d.get("title"), 60) or "Our workshop", "theme": C.text(d.get("theme"), 400, multiline=True),
            "scene": scene, "beat": beat, "bpm": ch.get("bpm") or S.BEATS[beat], "bpl": ch["bars_per_line"],
            "lines": _pick(d.get("lines"), LINES, 4), "minutes": _pick(d.get("minutes"), MINUTES, 10)}


def _checked_opts(data, old):
    d = dict(old)
    data = data if isinstance(data, dict) else {}
    for k in ("filter", "names"):
        if k in data:
            d[k] = bool(data[k])
    for k in ("add", "off"):
        if k in data:
            d[k] = F.own(data[k])
    if "days" in data:
        d["days"] = _pick(data["days"], DAYS, 7)
    if "leader" in data:
        d["leader"] = C.text(data["leader"], 30)
    if data.get("lang") in S.LANGS:
        d["lang"] = data["lang"]
    return d


def _brief(r):
    """What everyone in the room may know."""
    o = _opts(r)
    return {"title": r["title"], "theme": r["theme"] or "", "scene": r["scene"], "beat": r["beat"], "bpm": r["bpm"], "bpl": r["bpl"],
            "lines": int(r["lines"]), "minutes": int(r["minutes"]), "lang": o["lang"], "leader": o["leader"], "days": o["days"],
            "status": phase(r), "ends": C.iso(r["ends"]) if r["status"] == "writing" else None, "now": C.iso(C.now()),
            "delete_at": C.iso(r["delete_at"])}


def _people(r):
    return sorted(app_tables.room_people.search(room=r), key=lambda p: (C.iso(p["joined"]) or "", p["name"] or ""))


def _shown(p):
    """Does this verse go in the show? Not when the leader hid it, and not while the filter holds it."""
    return bool((p["text"] or "").strip()) and not p["hidden"] and not (p["held"] and not p["cleared"])


def _lead(r, me):
    """Everything the leader's page shows."""
    now = C.now()
    d = _brief(r)
    ppl = [{"id": p.get_id(), "name": p["name"], "text": p["text"] or "", "lines": len([x for x in (p["text"] or "").split("\n") if x.strip()]),
            "done": bool(p["done"]), "here": p["seen"] is not None and now - C.aware(p["seen"]) < HERE,
            "hidden": bool(p["hidden"]), "held": bool(p["held"]) and not p["cleared"], "hits": list(p["hits"] or []), "shown": _shown(p)}
           for p in _people(r)]
    d.update(id=r.get_id(), code=r["code"], locked=bool(r["locked"]), opts=_opts(r), people=ppl, limits=limits(me),
             created=C.iso(r["created"]))
    return d


@anvil.server.callable(require_user=True)
def rooms_home():
    """The leader's list of rooms, and how many they may have open."""
    me = C.require_user()
    if not ready():
        return {"ready": False, "rooms": []}
    purge()
    rows = sorted([r for r in app_tables.rooms.search(owner=me) if alive(r)], key=lambda r: r["created"], reverse=True)
    return {"ready": True, "limits": limits(me), "open": len([r for r in rows if r["status"] != "closed"]),
            "rooms": [dict(_brief(r), id=r.get_id(), code=r["code"], n=int(r["n"] or 0), created=C.iso(r["created"])) for r in rows]}


@anvil.server.callable(require_user=True)
def room_create(data=None, opts=None):
    me = C.require_user()
    if not ready():
        return C.fail(NOT_YET)
    if C.rate_limited("room_create", 20, 3600):
        return C.fail("That's a lot of rooms in one hour. Try again later.")
    lim = limits(me)
    ch, o = _checked(data, me), _checked_opts(opts, {"filter": True, "names": True, "days": 7, "lang": "en"})
    try:
        r = C.again(_create, me, lim["rooms"], ch, o)
    except Exception as e:
        print("room_create failed: %r" % (e,))
        return C.fail("The room didn't open. Please try again.")
    if r is None:
        why = "You have %s open. Close or delete one first" % ("a room" if lim["rooms"] == 1 else "%d rooms" % lim["rooms"])
        return dict(C.fail(why + ("." if lim["pack"] else ", or get the Leader pack for %d open rooms." % ROOMS_PACK)), locked=not lim["pack"])
    return C.ok(id=r)


@tables.in_transaction
def _create(me, most, ch, o):
    me.update(last_seen=C.now())   # the person's own row: two quick presses meet here, and the second one counts again
    if len([r for r in app_tables.rooms.search(owner=me) if alive(r) and r["status"] != "closed"]) >= most:
        return None
    code = ""
    while not code or len(app_tables.rooms.search(code=code)):
        code = "".join(secrets.choice(LETTERS) for _ in range(CODE_LEN))
    now = C.now()
    return app_tables.rooms.add_row(owner=me, code=code, status="lobby", opts=o, n=0, locked=False, started=None, ends=None, created=now,
                                    delete_at=now + dt.timedelta(days=o["days"]), **ch).get_id()


@anvil.server.callable(require_user=True)
def room_lead(room_id):
    me = C.require_user()
    r = _mine(room_id, me)
    return C.ok(room=_lead(r, me)) if r is not None else C.fail("This room isn't here. It may have been deleted, or it belongs to somebody else.")


@tables.in_transaction
def _set(room_id, me, data, opts):
    r = app_tables.rooms.get_by_id(room_id)
    if r is None or r["owner"] != me or not alive(r):
        return False
    if data and r["status"] == "lobby":  # once people write, the task stays what it was
        r.update(**_checked(data, me, {k: r[k] for k in ("title", "theme", "scene", "beat", "bpm", "bpl", "lines", "minutes")}))
    if isinstance(data, dict) and "locked" in data:
        r["locked"] = bool(data["locked"])
    if opts:
        o = _checked_opts(opts, _opts(r))
        # a shorter time on an older room leaves a day to print the booklet, instead of erasing the verses at once
        r.update(opts=o, delete_at=max(C.aware(r["created"]) + dt.timedelta(days=o["days"]),
                                       min(C.aware(r["delete_at"]), C.now() + dt.timedelta(days=1))))
        for p in app_tables.room_people.search(room=r):  # the list changed: look at what is written once more
            _mark(p, p["text"] or "", o)
    return True


@anvil.server.callable(require_user=True)
def room_set(room_id, data=None, opts=None):
    me = C.require_user()
    if _mine(room_id, me) is None or not C.again(_set, room_id, me, data if isinstance(data, dict) else {}, opts if isinstance(opts, dict) else {}):
        return C.fail("This room isn't here any more.")
    return room_lead(room_id)


STEPS = {"start": ("lobby",), "stop": ("writing",), "more": ("writing", "review"), "show": ("writing", "review"), "back": ("show",),
         "close": ("lobby", "writing", "review", "show")}


@tables.in_transaction
def _step(room_id, me, step):
    r = app_tables.rooms.get_by_id(room_id)
    if r is None or r["owner"] != me or not alive(r):
        return "This room isn't here any more."
    if phase(r) not in STEPS[step]:
        return "The room has moved on already."
    now = C.now()
    if step == "start":
        r.update(status="writing", started=now, ends=now + dt.timedelta(minutes=int(r["minutes"])))
    elif step == "more":  # two more minutes from now, or on top of what is left
        r.update(status="writing", ends=max(now, C.aware(r["ends"]) if r["status"] == "writing" else now) + dt.timedelta(minutes=2))
    else:
        r.update(status={"stop": "review", "show": "show", "back": "review", "close": "closed"}[step], ends=None)
    return ""


@anvil.server.callable(require_user=True)
def room_step(room_id, step):
    """start | stop | more (two minutes) | show | back (hide the show again) | close"""
    me = C.require_user()
    if step not in STEPS or _mine(room_id, me) is None:
        return C.fail("This room isn't here any more.")
    problem = C.again(_step, room_id, me, step)
    return C.fail(problem) if problem else room_lead(room_id)


@tables.in_transaction
def _verse(room_id, me, person_id, action):
    r = app_tables.rooms.get_by_id(room_id)
    p = C.row_by_id(app_tables.room_people, person_id)
    if r is None or r["owner"] != me or p is None or p["room"] != r:
        return False
    if action == "remove":
        p.delete()
        r["n"] = max(0, int(r["n"] or 0) - 1)
    elif action == "hide":
        p["hidden"] = True
    else:
        p.update(hidden=False, cleared=True)
    return True


@anvil.server.callable(require_user=True)
def room_verse(room_id, person_id, action):
    """The leader about one person's verse: hide | show (also lets a held one through) | remove (the person and the verse)."""
    me = C.require_user()
    if action not in ("hide", "show", "remove") or _mine(room_id, me) is None or not C.again(_verse, room_id, me, person_id, action):
        return C.fail("That person isn't in this room any more.")
    return room_lead(room_id)


@anvil.server.callable(require_user=True)
def room_delete(room_id):
    """For good, with every name and verse in it."""
    me = C.require_user()
    if _mine(room_id, me) is None:
        return C.fail("This room isn't here any more.")
    C.again(_erase, room_id)
    return C.ok()


@anvil.server.callable(require_user=True)
def room_words(lang="en"):
    """The filter's built-in list, for the leader to read."""
    C.require_user()
    return C.ok(words=F.words("fr" if lang == "fr" else "en"))


# ------------------------------------------------------------------------------------------------ the guests (no account)
def _by_code(code):
    code = clean_code(code)
    if not code or not ready():
        return None
    r = next(iter(app_tables.rooms.search(code=code)), None)
    return r if r is not None and alive(r) and r["status"] != "closed" else None


@anvil.server.callable
def room_look(code):
    """Before joining: the room's name and who leads it. Nothing about the people in it."""
    if C.rate_limited("room_look", 20, 600):
        return C.fail("Too many tries. Wait a few minutes, then type the code again.")
    purge(2)
    r = _by_code(code)
    if r is None:
        return C.fail(GONE)
    o = _opts(r)
    return C.ok(title=r["title"], leader=o["leader"], scene=r["scene"], lang=o["lang"], days=o["days"], open=phase(r) in ("lobby", "writing") and not r["locked"],
                names=o["names"])


@tables.in_transaction
def _join(room_id, name, token, most):
    """Two people at the same moment meet on the room's own row (n), so the room can't fill past its limit."""
    r = app_tables.rooms.get_by_id(room_id)
    if r is None or not alive(r) or phase(r) not in ("lobby", "writing"):
        return "This room isn't taking new people any more."
    if r["locked"]:
        return "The leader has closed the door. Ask them to open it."
    names = [(p["name"] or "").lower() for p in app_tables.room_people.search(room=r)]
    if len(names) >= most:
        return "This room is full (%d people). Tell the leader." % most
    base, k = name, 2
    while name.lower() in names:
        name = "%s %d" % (base[:NAME_MAX - 3], k)
        k += 1
    now = C.now()
    app_tables.room_people.add_row(room=r, token=_hash(token), name=name, text="", hidden=False, held=False, cleared=False, hits=[], done=False,
                                   joined=now, seen=now)
    r["n"] = len(names) + 1
    return ""


@anvil.server.callable
def room_join(code, name):
    """Come in with a first name or nickname. Returns the token this browser keeps."""
    if C.rate_limited("room_join", 12, 600):
        return C.fail("Too many tries. Wait a few minutes, then try again.")
    r = _by_code(code)
    if r is None:
        return C.fail(GONE)
    o = _opts(r)
    name = C.text(name, 80)
    if len(name) > NAME_MAX:
        return C.fail("Keep it short: a first name or a nickname, %d letters at most." % NAME_MAX)
    problem = _name_ok(name, o["lang"], o["add"], o["off"])
    if problem:
        return C.fail(problem)
    token = secrets.token_urlsafe(24)
    problem = C.again(_join, r.get_id(), name, token, limits(r["owner"])["people"])
    return C.fail(problem) if problem else C.ok(token=token)


def _guest(token):
    if not isinstance(token, str) or not 20 <= len(token) <= 60 or not ready():
        return None
    p = next(iter(app_tables.room_people.search(token=_hash(token))), None)
    return p if p is not None and alive(p["room"]) and p["room"]["status"] != "closed" else None


def _guest_view(p, first=False):
    r = p["room"]
    d = _brief(r)
    o = _opts(r)
    d.update(me={"name": p["name"], "done": bool(p["done"])}, n=int(r["n"] or 0))
    if first:
        d["me"]["text"] = p["text"] or ""
        if o["filter"]:  # so the rhyme helper doesn't suggest them; packed, not a list to read
            d["skip"] = base64.b64encode(json.dumps(sorted(F.banned(o["lang"], o["add"], o["off"]))).encode("utf-8")).decode("ascii")
    if d["status"] == "show":
        shown = [x for x in _people(r) if _shown(x)]
        d["verses"] = [{"name": x["name"] if o["names"] else "", "text": x["text"], "mine": x == p} for x in shown]
        d["me"]["shown"] = p in shown
    return d


@anvil.server.callable
def room_me(token, first=False):
    """A guest's page, asked again every few seconds: the task, the clock, and the show once the leader starts it."""
    p = _guest(token)
    if p is None:
        return {"ok": False, "gone": True, "error": OUT}
    now = C.now()
    if p["seen"] is None or now - C.aware(p["seen"]) > dt.timedelta(seconds=15):
        try:
            p["seen"] = now
        except Exception as e:  # "I'm here" is a nicety
            print("room seen: %r" % (e,))
    return C.ok(room=_guest_view(p, bool(first)))


def _mark(p, text, o):
    """Put the filter's finding on a verse. A verse the leader let through is held again only if there is something new in it."""
    hits = F.find(text, o["lang"], o["add"], o["off"]) if o["filter"] else []
    new = [h for h in hits if h not in (p["hits"] or [])]
    p.update(held=bool(hits), hits=hits, cleared=bool(p["cleared"]) and not new)


@tables.in_transaction
def _write(person_id, text, done):
    p = app_tables.room_people.get_by_id(person_id)
    if p is None:
        return "gone"
    r = p["room"]
    if r["status"] != "writing" or C.now() > C.aware(r["ends"]) + GRACE:
        return "over"
    if text != (p["text"] or ""):
        p["text"] = text
        _mark(p, text, _opts(r))
    p.update(done=bool(done), seen=C.now())
    return ""


@anvil.server.callable
def room_write(token, text, done=False):
    p = _guest(token)
    if p is None:
        return {"ok": False, "gone": True, "error": OUT}
    if len(str(text or "")) > VERSE_MAX:
        return C.fail("That's %d characters; the most is %d. Cut a little and it will save." % (len(str(text)), VERSE_MAX))
    why = C.again(_write, p.get_id(), C.text(text, VERSE_MAX, multiline=True), done)
    if why == "gone":
        return {"ok": False, "gone": True, "error": OUT}
    if why:
        return dict(C.fail("Time is up, so nothing can be changed now."), over=True)
    return C.ok()


@tables.in_transaction
def _leave(person_id):
    p = app_tables.room_people.get_by_id(person_id)
    if p is not None:
        r = p["room"]
        p.delete()
        if r is not None:
            r["n"] = max(0, int(r["n"] or 0) - 1)


@anvil.server.callable
def room_leave(token):
    """Leave and take your name and verse with you: both are erased at once."""
    p = _guest(token)
    if p is not None:
        C.again(_leave, p.get_id())
    return C.ok()
