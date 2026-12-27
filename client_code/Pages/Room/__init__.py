from anvil import *
import anvil.js
import anvil.server
from anvil.js import window

from ._anvil_designer import RoomTemplate
from ... import router, state, yb

KEY = "roomPass"     # "code token" of the room this browser is in
SAVE_MS = 1500


def _forget():
    state.store_set(KEY, None)


class Room(RoomTemplate):
    """#room, #room/<code>: a workshop room for the people in it (server: Rooms.py). No account: a code, then a first name.
    This browser keeps a random pass for the room until you leave. The page asks for news every 6 to 9 seconds, saves
    the verse while it is typed, and shows everyone's verses once the leader does."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self._t = self._save_t = self._clock = self._ends = self._verses = None
        self._shown = self._dirty = self._saving = self._done = self._locked = False
        self._status, self.room, self.token = "", None, None
        self.code = str(args[0]) if args else ""
        for box, name, most in ((self.code_box, "Code", 12), (self.name_box, "First name or nickname", 20)):
            state.set_control_attr(box, "aria-label", name)
            el = state.control(box)
            el.setAttribute("maxlength", str(most))
            el.setAttribute("autocomplete", "off")
            el.setAttribute("autocapitalize", "none" if box is self.code_box else "words")
            el.setAttribute("spellcheck", "false")
        state.set_control_attr(self.text_box, "aria-label", "Your verse")
        state.control(self.text_box).setAttribute("maxlength", "1500")
        for label in (self.door_title, self.title):
            state.heading(label, 1)
        self._only(None)
        mine = str(state.store_get(KEY) or "").split(" ")
        if len(mine) == 2 and self.code in ("", mine[0]):
            self.token = mine[1]
            r = anvil.server.call("room_me", self.token, True)
            if r["ok"]:
                self.code = mine[0]
                self._enter(r["room"])
                return
            _forget()
            self.token = None
        if self.code:
            self._look()
        else:
            self._only(self.code_part)

    def _only(self, part):
        for p in (self.code_part, self.name_part, self.gone_part, self.room_part):
            p.visible = p is part

    def _say(self, label, text):
        label.text, label.visible = text or "", bool(text)

    # ---------------------------------------------------------------- the door
    @handle("code_box", "pressed_enter")
    @handle("code_button", "click")
    def code_button_click(self, **event_args):
        c = "".join(x for x in (self.code_box.text or "").lower() if x.isalnum())
        if len(c) != 8:
            self._say(self.code_msg, "The code has 8 letters and numbers.")
            return
        self.code = c
        self._look()

    def _look(self):
        r = anvil.server.call("room_look", self.code)
        if not r["ok"]:
            self._only(self.code_part)
            self.code_box.text = self.code
            self._say(self.code_msg, r["error"])
            return
        self.door_title.text = r["title"]
        self.door_who.text = "With %s" % r["leader"] if r["leader"] else ""
        self.door_who.visible = bool(r["leader"])
        self._say(self.name_msg, "" if r["open"] else "This room isn't taking new people right now. Ask the leader.")
        self.name_button.enabled = bool(r["open"])
        self.keeps.text = ("What is kept: this name and your verse. The leader can read both%s. No account, no email, no recording. "
                           "It is erased after %s, or at once if you press Leave and choose so."
                           % (", and shows verses to everyone in the room at the end" + (" with names" if r["names"] else " without names"), state.plural(r["days"], "day")))
        self._only(self.name_part)

    @handle("name_box", "pressed_enter")
    @handle("name_button", "click")
    def name_button_click(self, **event_args):
        if not self.name_button.enabled:
            return
        self.name_button.enabled = False
        try:
            r = anvil.server.call("room_join", self.code, self.name_box.text or "")
            if not r["ok"]:
                self._say(self.name_msg, r["error"])
                return
            self.token = r["token"]
            state.store_set(KEY, "%s %s" % (self.code, self.token))
            router.replace("room", self.code)
            r = anvil.server.call("room_me", self.token, True)
        finally:
            self.name_button.enabled = True
        if r["ok"]:
            self._enter(r["room"])
        else:
            self._out(r["error"])

    # ---------------------------------------------------------------- inside
    def _enter(self, room):
        self._only(self.room_part)
        window.YB.words.setLang(room["lang"])
        window.YB.flow.french(room["scene"])
        self.text_box.text = room["me"].get("text") or ""
        self._done = room["me"]["done"]
        self.helper.scene = room["scene"]
        self.helper.lock(room.get("skip") or "")
        self._draw(room)
        if not yb.words_ready():
            yb.when_words(self._words)
        self._soon()

    def _words(self, error):
        self._flow()

    def _draw(self, r):
        self.room = r
        st, was = r["status"], self._status
        self._status = st
        router.set_title(r["title"])
        self.title.text = r["title"]
        self.who.text = "%s%s" % (r["me"]["name"], " · with " + r["leader"] if r["leader"] else "")
        self.theme.text, self.theme.visible = r["theme"], bool(r["theme"]) and st != "show"
        self.task_part.visible = st != "show"
        self.chip.beat, self.chip.bpm = r["beat"], r["bpm"]
        self.task_label.text = "%d lines · %d minutes · about %s syllables a line" % (r["lines"], r["minutes"], yb.target_text(yb.beat(r["beat"])))
        self.write_part.visible = st == "writing"
        self.wait_part.visible = st in ("lobby", "review")
        self.show_part.visible = st == "show"
        self.clock_part.visible = st == "writing"
        if st == "lobby":
            self.wait_text.text = "You're in. The clock starts soon."
            self.wait_more.text = "%s in the room. Press the beat to get it in your head." % state.plural(r["n"], "person", "people")
        elif st == "review":
            self.wait_text.text = "Time. Pens down."
            self.wait_more.text = "%s is reading the verses. They show up here in a moment." % (r["leader"] or "The leader")
        if r["ends"] != self._ends:
            self._ends = r["ends"]
            self._stop_clock()
            if r["ends"]:
                self._clock = window.YB.room.clock(self.dom_nodes["clock"], r["ends"], r["now"], anvil.js.report_exceptions(self._time_up))
            if st == "writing":  # the clock starts, or there are two more minutes
                self._draw_done()
                self._flow()
        if st == "show":
            window.YB.player.stop() if was != "show" and window.YB.player.playing else None
            verses = r.get("verses") or []
            self._say(self.show_note, "" if r["me"].get("shown") or not (self.text_box.text or "").strip() else "Your verse isn't in the show. Ask the leader if you wonder why.")
            if verses != self._verses:
                self._verses = verses
                self.verses_panel.items = verses
                self.machine.draw([{"kind": v["name"] or "Verse %d" % (i + 1), "text": v["text"]} for i, v in enumerate(verses)],
                                  r["scene"], r["beat"], r["bpm"], r["bpl"])

    def _draw_done(self):
        self.done_button.text = "Keep writing" if self._done else "I'm done"
        self.done_button.role = ["btn", "ic-pen"] if self._done else ["btn", "btn-primary", "ic-check"]
        self.text_box.enabled = not self._done

    def _flow(self):
        r = self.room
        if r is not None:
            self.dom_nodes["flow"].innerHTML = window.YB.flowHtml(self.text_box.text or "", r["beat"], r["bpl"], None)

    # ---------------------------------------------------------------- the clock and the news
    def _stop_clock(self):
        if self._clock is not None:
            self._clock()
            self._clock = None

    def _time_up(self, *args):
        """The last words go out at once (the server waits a few seconds for them)."""
        self._save()
        self.text_box.enabled = False
        self._soon(1500)

    def _soon(self, ms=None):
        if self._t is not None:
            window.clearTimeout(self._t)
        self._t = None
        if self._shown and self.token:
            self._t = window.setTimeout(self._poll, ms or (6000 + int(window.Math.random() * 3000)))

    def _poll(self):
        self._t = None
        if not self._shown or not self.token:
            return
        if not window.document.hidden or self._status == "writing":
            try:
                r = anvil.server.call_s("room_me", self.token)
                if not self._shown:
                    return
                if r["ok"]:
                    self._draw(r["room"])
                elif r.get("gone"):
                    self._out(r["error"])
                    return
            except Exception as e:  # offline for a moment: the next round asks again
                print("room news failed: %r" % (e,))
        self._soon()

    def _out(self, error):
        _forget()
        self.token = None
        self._stop_clock()
        self.gone_title.text, self.gone_text.text = "The room is closed", error
        self._only(self.gone_part)

    @handle("", "show")
    def form_show(self, **event_args):
        self._shown = True
        if self.token:
            self._soon()

    @handle("", "hide")
    def form_hide(self, **event_args):
        if self._dirty:
            self._save()
        self._shown = False
        self._stop_clock()
        for t in (self._t, self._save_t):
            if t is not None:
                window.clearTimeout(t)
        self._t = self._save_t = None

    # ---------------------------------------------------------------- writing
    @handle("text_box", "change")
    def text_box_change(self, **event_args):
        self._dirty = True
        self.save_text.text = "Not saved yet"
        self._flow()
        if getattr(self.dom_nodes["help"], "open"):
            self.helper.set_word(str(window.YB.wordAtCaret(state.control(self.text_box)) or ""))
        if self._save_t is not None:
            window.clearTimeout(self._save_t)
        self._save_t = window.setTimeout(self._save, SAVE_MS)

    def _save(self, *args):
        self._save_t = None
        if self._saving or not self.token:
            if self.token:
                self._save_t = window.setTimeout(self._save, 400)
            return
        if not self._dirty:
            return
        self._saving, self._dirty = True, False
        try:
            r = anvil.server.call_s("room_write", self.token, self.text_box.text or "", self._done)
        except Exception as e:
            print("room_write failed: %r" % (e,))
            r = {"ok": False, "error": "Not saved: you seem to be offline. Trying again.", "again": True}
        self._saving = False
        if r["ok"]:
            self.save_text.text = "Not saved yet" if self._dirty else "Saved"
        elif r.get("gone"):
            self._out(r["error"])
        else:
            self.save_text.text = str(r["error"])
            if r.get("again") and self._shown:
                self._dirty = True
                self._save_t = window.setTimeout(self._save, 3000)

    @handle("helper", "insert")
    def helper_insert(self, text, **event_args):
        if self._done:
            return
        el = state.control(self.text_box)
        v, at = str(el.value), int(el.selectionStart)
        gap = " " if at and not v[at - 1].isspace() else ""
        self.text_box.text = v[:at] + gap + text + v[at:]
        self.text_box_change()
        el.focus()
        el.setSelectionRange(at + len(gap + text), at + len(gap + text))

    @handle("done_button", "click")
    def done_button_click(self, **event_args):
        self._done = not self._done
        self._dirty = True
        self._draw_done()
        self._save()

    @handle("leave_button", "click")
    def leave_button_click(self, **event_args):
        how = alert("This device forgets the room either way, so the next person who uses it starts fresh.", title="Leave the room?",
                    buttons=[("Stay", None), ("Leave my verse here", "keep"), ("Erase my name and verse", "erase")], role="app-dialog")
        if not how:
            return
        if how == "keep" and self._dirty:
            self._save()
        if how == "erase" and self.token:
            anvil.server.call("room_leave", self.token)
        self._dirty = False
        self.token = None
        _forget()
        router.go("room")
