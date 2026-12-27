from anvil import *
from anvil.js import window

from ._anvil_designer import BeatPickerTemplate
from ... import lifetime, yb


class BeatPicker(BeatPickerTemplate):
    """The Studio's beat picker: the 12 beats by scene and the mood packs, each with ▶ to preview and Use (a paid pack: listen, then unlock). Closes with the chosen
    beat's key, or None. Stops the preview when it closes."""

    def __init__(self, current="boombap", **properties):
        super().__init__(**properties)
        for scene, panel in (("rap", self.rap_panel), ("pop", self.pop_panel), ("poetry", self.poetry_panel)):
            self._fill(panel, [b for b in yb.beats() if b["scene"] == scene and not b.get("pack")], current)
        for pack, panel in (("after", self.after_panel), ("block", self.block_panel), ("thunder", self.thunder_panel)):
            self._fill(panel, yb.pack_beats(pack), current)

    def _fill(self, panel, beats, current):
        panel.items = [dict(b, using=b["key"] == current, locked=yb.pack_locked(b) and b["key"] != current) for b in beats]
        panel.add_event_handler("x-use", self._use)
        panel.add_event_handler("x-offer", self._offer)

    def _offer(self, name, **event_args):
        lifetime.offer(name)

    def _close(self, value):
        if window.YB.player.owner == "pick":
            window.YB.player.stop()
        self.raise_event("x-close-alert", value=value)

    def _use(self, key, **event_args):
        self._close(key)

    @handle("close_button", "click")
    def close_button_click(self, **event_args):
        self._close(None)

    @handle("", "hide")
    def form_hide(self, **event_args):
        if window.YB.player.owner == "pick":
            window.YB.player.stop()
