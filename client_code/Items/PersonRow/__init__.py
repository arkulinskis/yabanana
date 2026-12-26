from anvil import *

from ._anvil_designer import PersonRowTemplate


class PersonRow(PersonRowTemplate):
    """Write together: one writer of the song. item = {id, name, scene, owner, me, here, place, can_remove}. Removing asks
    twice and raises x-remove (user_id) on the panel."""

    def __init__(self, **properties):
        super().__init__(**properties)
        p = self.item
        self._sure = False
        self.name.text = p["name"] + (" (you)" if p.get("me") else "")
        self.classes["here"] = bool(p.get("here"))
        bits = ["Started the song" if p.get("owner") else "Co-writer"]
        if p.get("here") and not p.get("me"):
            bits.append("here now" + (", in the " + p["place"].lower() if p.get("place") else ""))
        self.what.text = " · ".join(bits)
        self.remove_button.visible = bool(p.get("can_remove"))

    @handle("remove_button", "click")
    def remove_button_click(self, **event_args):
        if not self._sure:
            self._sure = True
            self.remove_button.text = "Sure? Their lines stay"
            return
        self.parent.raise_event("x-remove", user_id=self.item["id"])
