from anvil import *

from ._anvil_designer import RoomVerseTemplate


class RoomVerse(RoomVerseTemplate):
    """The show at the end of a workshop room: one verse. item = {name ("" = names are off), text, mine}."""

    def __init__(self, **properties):
        super().__init__(**properties)
        mine = bool(self.item.get("mine"))
        self.classes["mine"] = mine
        name = self.item["name"]
        self.name.text = (name + (", you" if mine else "")) if name else ("Yours" if mine else "")
        self.name.visible = bool(self.name.text)
