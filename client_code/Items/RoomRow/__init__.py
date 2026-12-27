from anvil import *

from ._anvil_designer import RoomRowTemplate
from ... import router, state

WORDS = {"lobby": "People can come in", "writing": "Writing now", "review": "Ready to look at", "show": "Showing the verses", "closed": "Closed"}


class RoomRow(RoomRowTemplate):
    """Workshop rooms: one room of the leader's list. item = a room from Rooms.rooms_home."""

    def __init__(self, **properties):
        super().__init__(**properties)
        r = self.item
        self.open_link.text = r["title"]
        router.link(self.open_link, "rooms", r["id"])
        self.meta.text = "Opened %s · %s · erased after %s" % (state.short_date(r["created"]), state.plural(r["n"], "person", "people"), state.short_date(r["delete_at"]))
        self.status.text = WORDS.get(r["status"], "")
        self.status.role = ["badge", "badge-good"] if r["status"] in ("lobby", "writing", "show") else ["badge"]
