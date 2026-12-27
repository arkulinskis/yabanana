from anvil import *

from ._anvil_designer import RoomPersonTemplate
from ... import state


class RoomPerson(RoomPersonTemplate):
    """The leader's list: one person and their verse. item = a person from Rooms.room_lead + read (show the words), acts (may hide it here), want (lines
    asked for), phase. Raises x-act on the panel with hide | show | remove."""

    def __init__(self, **properties):
        super().__init__(**properties)
        p = self.item
        after = p["phase"] in ("review", "show", "closed")
        self.classes.update({"here": p["here"] or after, "off": bool(p["text"]) and not p["shown"]})
        self.name.text = p["name"]
        if p["hidden"]:
            say = "hidden"
        elif not p["text"].strip():
            say = "wrote nothing" if after else "in the room" if p["here"] else "away"
        else:
            say = "%d of %d lines%s" % (p["lines"], p["want"], ", done" if p["done"] else "")
            say += "" if p["here"] or after else ", away"
        self.state_label.text = say
        self.held_label.visible = p["held"] and bool(p["text"]) and p["read"]
        self.held_label.text = "Held back by the filter: " + ", ".join(p["hits"])
        self.text.text, self.text.visible = p["text"], p["read"] and bool(p["text"].strip())
        self.show_button.visible = p["read"] and bool(p["text"].strip()) and not p["shown"]
        self.show_button.text = "Show it" if p["hidden"] else "Let it through"
        self.hide_button.visible = p["acts"] and p["shown"]
        self.remove_button.visible = p["phase"] != "closed"
        for b, name in ((self.show_button, "show"), (self.hide_button, "hide"), (self.remove_button, "remove")):
            state.set_control_attr(b, "data-key", "%s:%s" % (name, p["id"]))
            state.set_control_attr(b, "aria-label", "%s: %s" % (b.text, p["name"]))

    def _act(self, action):
        self.parent.raise_event("x-act", person=self.item["id"], action=action)

    @handle("show_button", "click")
    def show_button_click(self, **event_args):
        self._act("show")

    @handle("hide_button", "click")
    def hide_button_click(self, **event_args):
        self._act("hide")

    @handle("remove_button", "click")
    def remove_button_click(self, **event_args):
        self._act("remove")
