from anvil import *

from ._anvil_designer import FriendRowTemplate
from ... import router, state, yb

HEADS = {"open": "Waiting for a friend", "accepted": "%s's lines are in the song", "declined": "Not used", "answered": "%s wrote back"}


class FriendRow(FriendRowTemplate):
    """Verse for a friend: one link that is out, or the answer to it (Friend.friend_list). Raises x-do (action, verse id)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        v = self.item
        st = v["status"]
        who = v["name"] or "Your friend"
        self.head.text = HEADS[st] % who if "%s" in HEADS[st] else HEADS[st]
        self.lines.text = "You sent: " + " / ".join(v["lines"])
        if st == "open":
            self.lines.text += "\nThe link works until %s." % state.short_date(v["until"])
        elif st == "answered":
            self.lines.text += "\nTheir name " + ("goes on the song too." if v["show_name"] else "stays off the song: the lines are credited to a friend.")
        self.reply.text, self.reply.visible = v["reply"], bool(v["reply"])
        self.yes_button.visible = self.no_button.visible = st == "answered"
        self.copy_button.visible = st == "open"
        self.close_button.visible = st != "answered"
        self.close_button.text = "Take the link back" if st == "open" else "Clear"

    def _do(self, action):
        self.parent.raise_event("x-do", action=action, verse=self.item["id"])

    @handle("yes_button", "click")
    def yes_button_click(self, **event_args):
        self._do("yes")

    @handle("no_button", "click")
    def no_button_click(self, **event_args):
        self._do("no")

    @handle("close_button", "click")
    def close_button_click(self, **event_args):
        self._do("close")

    @handle("copy_button", "click")
    def copy_button_click(self, **event_args):
        url = yb.page_url(router.href("verse", self.item["code"]))
        state.toast("Link copied. Send it to one friend." if yb.copy_text(url) else url, "ok")
