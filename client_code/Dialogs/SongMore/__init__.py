from anvil import *

from ._anvil_designer import SongMoreTemplate


class SongMore(SongMoreTemplate):
    """Studio → More: the things a writer needs once per song. Closes with "video", "delete" or None."""

    def __init__(self, owner=True, **properties):
        super().__init__(**properties)
        self.delete_button.visible = owner

    @handle("video_button", "click")
    def video_button_click(self, **event_args):
        self.raise_event("x-close-alert", value="video")

    @handle("delete_button", "click")
    def delete_button_click(self, **event_args):
        self.raise_event("x-close-alert", value="delete")

    @handle("close_button", "click")
    def close_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)
