from anvil import *
import anvil.server

from ._anvil_designer import JoinTemplate
from ... import router, state


class Join(JoinTemplate):
    """#join/<code>: an invite to write a song together (server: Together.py). Members only: visitors sign in or join
    first and come back here. The words are not shown before saying yes."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.code = args[0] if args else ""
        self.song_id = None
        r = anvil.server.call("together_peek", self.code)
        if not r.get("ok"):
            self._closed(r.get("error"))
            return
        self.missing.visible = False
        self.song_id = r.get("song_id")
        o = r["owner"]
        self.avatar.author = o
        self.badge.scene = r["scene"]
        self.head.text = "Write “%s” with %s" % (r["title"], o["name"])
        state.heading(self.head, 1)
        self.lines.text = ("You're already writing on this song." if r["inside"] else
                           "%s written so far, and there's a place for you." % state.plural(r["lines"], "line"))
        if r["inside"]:
            self.join_button.text = "Open the song"

    def _closed(self, error):
        self.invite_part.visible, self.missing.visible = False, True
        self.missing_text.text = error or "Ask for a new link."

    @handle("join_button", "click")
    def join_button_click(self, **event_args):
        if self.song_id is None:
            r = anvil.server.call("together_join", self.code)
            if not r.get("ok"):
                self._closed(r.get("error"))
                return
            self.song_id = r["song_id"]
        router.open_replacing("studio", self.song_id)
