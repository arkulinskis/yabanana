from anvil import *
import anvil.js
import anvil.server
from anvil.js import window

from ._anvil_designer import RoomLeadTemplate
from ... import router, state, yb

POLL_MS = 4000
DAYS = [("after 1 day", 1), ("after 7 days", 7), ("after 30 days", 30)]  # Rooms.DAYS on the server
MAIN = {"lobby": ("Start the clock", "start", "ic-play"), "writing": ("Stop, time is up", "stop", "ic-stop"),
        "review": ("Show the verses", "show", "ic-eye"), "show": ("Hide them again", "back", "ic-back")}


def _words(text):
    return [w.strip() for w in (text or "").replace("\n", ",").replace(";", ",").split(",") if w.strip()]


class RoomLead(RoomLeadTemplate):
    """#rooms/<id>: the leader's page of one workshop room: the code to put on a screen, the clock, who is in, reading the verses
    before anyone else sees them, the show (the Verse machine plays everyone's verse) and the booklet. The page asks the
    server for news every few seconds while people are coming in or writing."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.room_id = args[0] if args else ""
        self.room = {}
        self._t = self._clock = None
        self._shown = self._busy = False
        self._ends = self._verses = None
        self._sure = False
        self.people_panel.add_event_handler("x-act", self._act)
        self.days_box.items = DAYS
        state.set_control_attr(self.days_box, "aria-label", "Erase the room")
        state.control(self.leader_box).setAttribute("maxlength", "30")
        self.edit_part.visible = False
        self.names_box.checked = True
        state.heading(self.title, 1)
        r = anvil.server.call("room_lead", self.room_id)
        self.missing.visible, self.body.visible = not r["ok"], bool(r["ok"])
        if not r["ok"]:
            self.missing_text.text = r["error"]
            return
        self._settings(r["room"])
        self._draw(r["room"])

    # ---------------------------------------------------------------- drawing
    def _draw(self, room):
        self.room = r = room
        st = r["status"]
        router.set_title(r["title"])
        self.title.text = r["title"]
        self.theme.text, self.theme.visible = r["theme"], bool(r["theme"])
        self.chip.beat, self.chip.bpm = r["beat"], r["bpm"]
        self.task_label.text = "%d lines each · %d minutes" % (r["lines"], r["minutes"])
        self.edit_button.visible = st == "lobby" and not self.edit_part.visible
        self.board.visible = self.code_part.visible = st in ("lobby", "writing")
        self.board.classes["late"] = st == "writing"
        self.dom_nodes["where"].textContent = str(window.location.host) + "/#room"
        self.dom_nodes["code"].textContent = r["code"][:4] + " " + r["code"][4:]
        self.door_button.text = "Let more people in" if r["locked"] else "Close the door"
        self.time_part.visible = st == "writing"
        if r["ends"] != self._ends:
            self._ends = r["ends"]
            self._stop_clock()
            if r["ends"]:
                self._clock = window.YB.room.clock(self.dom_nodes["clock"], r["ends"], r["now"], anvil.js.report_exceptions(self._time_up))
        main = MAIN.get(st)
        self.main_button.visible = main is not None
        shown = [p for p in r["people"] if p["shown"]]
        if main:
            self.main_button.text = main[0]
            self.main_button.role = ["btn", "btn-lg", main[2]] + ([] if st in ("writing", "show") else ["btn-primary"])
            self.main_button.enabled = not (st == "lobby" and not r["people"]) and not (st == "review" and not shown)
        self.more_button.visible = st in ("writing", "review")
        self.hint.text = {
            "lobby": "Start when everyone is in. People can still join while the clock runs.",
            "writing": "%d of %d say they're done." % (len([p for p in r["people"] if p["done"]]), len(r["people"])),
            "review": self._review_text(r, shown),
            "show": "Everyone sees these verses on their own screen now.",
            "closed": "This room is closed. Only you can still see it, until it is erased."}[st]
        # the people
        self.people_title.text = {"review": "Read them before you show them", "show": "Who wrote"}.get(st, state.plural(len(r["people"]), "person", "people") + " in the room")
        if st in ("review", "show", "closed"):
            self.peek_box.visible = False
        else:
            self.peek_box.visible = bool(r["people"])
        peek = self.peek_box.checked and st in ("lobby", "writing")
        read = st in ("review", "closed") or peek  # never during the show: that screen may be on a projector
        self.people_none.visible = not r["people"]
        self.people_none.text = "Nobody is in yet. Names appear here as people join." if st in ("lobby", "writing") else "Nobody was in this room."
        items = [dict(p, read=read, acts=read or st == "show", want=r["lines"], phase=st) for p in r["people"]]
        if items != self.people_panel.items:
            key = state.focus_key()
            self.people_panel.items = items
            state.refocus(self.people_panel, key)
        # the show
        self.show_part.visible = st == "show" or (st == "closed" and bool(shown))
        verses = [{"name": p["name"] if r["opts"]["names"] else "", "text": p["text"]} for p in shown]
        if self.show_part.visible and verses != self._verses:
            self._verses = verses
            self.verses_panel.items = verses
            window.YB.words.setLang(r["lang"])
            self.machine.draw([{"kind": v["name"] or "Verse %d" % (i + 1), "text": v["text"]} for i, v in enumerate(verses)],
                              r["scene"], r["beat"], r["bpm"], r["bpl"])
        self.close_button.visible = st != "closed"
        self.erase_label.text = "Erased after %s: the names, the verses and the room. It happens the next time anyone opens Yabanana after that." % state.short_date(r["delete_at"])

    @staticmethod
    def _review_text(r, shown):
        held = [p for p in r["people"] if p["held"] and p["text"]]
        text = "%s to show." % state.plural(len(shown), "verse")
        if held:
            text += " The filter holds %d back: read %s below." % (len(held), "it" if len(held) == 1 else "them")
        return text + " Only you see this page, so mind the projector."

    def _settings(self, r):
        o = r["opts"]
        self.filter_box.checked, self.shownames_box.checked = o["filter"], o["names"]
        self.add_box.text, self.off_box.text = ", ".join(o["add"]), ", ".join(o["off"])
        self.days_box.selected_value = o["days"]
        self.leader_box.text = o["leader"]

    # ---------------------------------------------------------------- news and the clock
    def _stop_clock(self):
        if self._clock is not None:
            self._clock()
            self._clock = None

    def _time_up(self, *args):
        window.setTimeout(self._poll, 1200)  # a verse on its way gets a moment to arrive

    def _soon(self):
        if self._t is not None:
            window.clearTimeout(self._t)
        self._t = None
        if self._shown and self.room.get("status") in ("lobby", "writing", "review"):
            self._t = window.setTimeout(self._poll, POLL_MS)

    def _poll(self):
        self._t = None
        if self._shown and not self._busy and not window.document.hidden:
            try:
                r = anvil.server.call_s("room_lead", self.room_id)
                if r["ok"] and not self._busy and self._shown:
                    self._draw(r["room"])
            except Exception as e:  # offline for a moment: the next round asks again
                print("room news failed: %r" % (e,))
        self._soon()

    @handle("", "show")
    def form_show(self, **event_args):
        self._shown = True
        self._soon()

    @handle("", "hide")
    def form_hide(self, **event_args):
        self._shown = False
        self._stop_clock()
        if self._t is not None:
            window.clearTimeout(self._t)
            self._t = None

    def _do(self, fn, *args):
        """A change by the leader; the answer is the whole room again."""
        self._busy = True
        try:
            r = state.call(fn, self.room_id, *args)
        finally:
            self._busy = False
        if r and r.get("room"):
            self._draw(r["room"])
        self._soon()
        return r

    # ---------------------------------------------------------------- buttons
    @handle("main_button", "click")
    def main_button_click(self, **event_args):
        step = MAIN[self.room["status"]][1]
        self.main_button.enabled = False
        r = self._do("room_step", step)
        if not r:
            self.main_button.enabled = True
        elif step == "show":
            yb.confetti(self.main_button, 30, None, 10)

    @handle("more_button", "click")
    def more_button_click(self, **event_args):
        self._do("room_step", "more")

    @handle("door_button", "click")
    def door_button_click(self, **event_args):
        self._do("room_set", {"locked": not self.room["locked"]})

    @handle("copy_button", "click")
    def copy_button_click(self, **event_args):
        url = yb.page_url(router.href("room", self.room["code"]))
        state.toast("Link copied." if yb.copy_text(url) else url, "ok")

    @handle("peek_box", "change")
    def peek_box_change(self, **event_args):
        self._draw(self.room)

    def _act(self, person, action, **event_args):
        if action == "remove" and not confirm("Their name and verse are erased. They can come back in with the code unless the door is closed.",
                                              title="Take this person out?", buttons=[("Cancel", False), ("Take out", True)], role="app-dialog"):
            return
        self._do("room_verse", person, action)

    @handle("edit_button", "click")
    def edit_button_click(self, **event_args):
        self.task.show(self.room)
        self.edit_part.visible, self.edit_button.visible = True, False

    @handle("cancel_button", "click")
    def cancel_button_click(self, **event_args):
        self.edit_part.visible, self.edit_button.visible = False, self.room["status"] == "lobby"

    @handle("keep_button", "click")
    def keep_button_click(self, **event_args):
        self.edit_part.visible = False
        self._do("room_set", self.task.data(), {"lang": self.task.lang})

    # ---------------------------------------------------------------- the booklet
    def _booklet(self):
        r = self.room
        return yb.to_js({"title": r["title"], "theme": r["theme"], "leader": r["leader"], "date": str(window.eval("new Date().toLocaleDateString(%s, {day: 'numeric', month: 'long', year: 'numeric'})" % ("'fr-CA'" if r["lang"] == "fr" else "undefined"))),
                         "lang": r["lang"], "verses": [{"name": p["name"] if self.names_box.checked else "", "text": p["text"]}
                                                       for p in r["people"] if p["shown"]]})

    @handle("print_button", "click")
    def print_button_click(self, **event_args):
        window.YB.room.print(self._booklet())

    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        window.YB.room.save(self._booklet())
        state.toast("The booklet is on your device. Open it in any browser.", "ok")

    # ---------------------------------------------------------------- teacher settings
    @handle("list_button", "click")
    def list_button_click(self, **event_args):
        if self.list_label.visible:
            self.list_label.visible = False
            return
        r = state.call("room_words", self.room["lang"])
        if r:
            self.list_label.text = "Built in: " + ", ".join(r["words"])
            self.list_label.visible = True

    @handle("set_button", "click")
    def set_button_click(self, **event_args):
        r = self._do("room_set", {}, {"filter": self.filter_box.checked, "names": self.shownames_box.checked, "add": _words(self.add_box.text),
                                      "off": _words(self.off_box.text), "days": self.days_box.selected_value,
                                      "leader": (self.leader_box.text or "").strip()})
        if r:
            self._settings(r["room"])
            state.toast("Settings saved", "ok")

    @handle("close_button", "click")
    def close_button_click(self, **event_args):
        if confirm("Nobody can come in or see the verses any more. You can still print the booklet.", title="Close the room?",
                   buttons=[("Cancel", False), ("Close it", True)], role="app-dialog"):
            self._do("room_step", "close")

    @handle("delete_button", "click")
    def delete_button_click(self, **event_args):
        if confirm("Every name and verse in this room is erased for good, for everyone. Download the booklet first if you want to keep it.",
                   title="Delete this room?", buttons=[("Cancel", False), ("Delete it", True)], role="app-dialog"):
            if state.call("room_delete", self.room_id):
                state.toast("The room is erased.", "ok")
                router.go("rooms")
