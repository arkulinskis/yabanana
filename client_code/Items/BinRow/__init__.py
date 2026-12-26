from anvil import *

from ._anvil_designer import BinRowTemplate
from ... import state


class BinRow(BinRowTemplate):
    """Notebook → Bin: a deleted song. item = {id, title, scene, days, lines}. Raises x-changed on the panel."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self.meta.text = "%s · %s left" % (state.plural(self.item["lines"], "line"), state.plural(self.item["days"], "day"))

    @handle("back_button", "click")
    def back_button_click(self, **event_args):
        if state.call("restore_song", self.item["id"]):
            state.toast("It's back in your notebook, as a draft.", "ok")
            self.parent.raise_event("x-changed")

    @handle("gone_button", "click")
    def gone_button_click(self, **event_args):
        if confirm("The song, its reviews, its bananas and its drafts are deleted. This can't be undone.",
                   title='Delete "%s" for good?' % self.item["title"], buttons=[("Cancel", False), ("Delete for good", True)],
                   role="app-dialog"):
            if state.call("delete_song", self.item["id"]):
                self.parent.raise_event("x-changed")
