from anvil import *
import anvil.server

from ._anvil_designer import RoomsTemplate
from ... import lifetime, router, state


class Rooms(RoomsTemplate):
    """#rooms: the leader's workshop rooms (server: Rooms.py) and the form that opens a new one. Members only; the people who
    join need no account (#room/<code>, Pages/Room)."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.rooms_panel.add_event_handler("x-changed", self._load)
        me = state.me() or {}
        self.leader_box.text = str(me.get("name") or "") if me.get("named") else ""
        state.control(self.leader_box).setAttribute("maxlength", "30")
        self._load()

    def _load(self, **event_args):
        d = anvil.server.call("rooms_home")
        ready = bool(d.get("ready"))
        self.new_part.visible, self.not_ready.visible = ready, not ready
        self.not_ready.text = "Workshop rooms aren't open yet. Check back soon!"
        rooms = d.get("rooms") or []
        self.list_part.visible = bool(rooms)
        self.rooms_panel.items = rooms
        if not ready:
            return
        lim = d["limits"]
        self.limit_label.text = "Up to %d people in a room, %s open at a time." % (
            lim["people"], "1 room" if lim["rooms"] == 1 else "%d rooms" % lim["rooms"])
        self.pack_button.visible = not lim["pack"]

    @handle("pack_button", "click")
    def pack_button_click(self, **event_args):
        lifetime.leader_offer()

    @handle("open_button", "click")
    def open_button_click(self, **event_args):
        self.msg.visible = False
        self.open_button.enabled = False
        try:
            r = anvil.server.call("room_create", self.task.data(), {"leader": (self.leader_box.text or "").strip(), "lang": self.task.lang})
        finally:
            self.open_button.enabled = True
        if r.get("ok"):
            router.go("rooms", r["id"])
        elif r.get("locked") and lifetime.gate_on():
            lifetime.leader_offer(r["error"])
        else:
            self.msg.text, self.msg.visible = r["error"], True
