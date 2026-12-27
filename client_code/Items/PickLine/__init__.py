from anvil import *

from ._anvil_designer import PickLineTemplate


class PickLine(PickLineTemplate):
    """Verse for a friend: a line of the song to send. item = {i, text, on}. The four bars are neighbours: a click moves the
    whole choice (x-pick with the line's number)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self.box.text, self.box.checked = self.item["text"], self.item["on"]
        self.classes["on"] = self.item["on"]

    @handle("box", "change")
    def box_change(self, **event_args):
        self.parent.raise_event("x-pick", index=self.item["i"])
