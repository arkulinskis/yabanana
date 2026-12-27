from anvil import *
from anvil.js import window

from ._anvil_designer import BeatCardTemplate
from ... import lifetime, state, yb


class BeatCard(BeatCardTemplate):
    """Beats & theory: one beat with its step grid, meter, numbers, theory and an example line.
    item = a beat from yb.beats() + "focus" (the beat the address points at, #beats/<key>).
    The big ▶ button is the beat engine's: [data-play-beat] buttons toggle the player anywhere."""

    def __init__(self, **properties):
        super().__init__(**properties)
        b = self.item
        self.classes["sc-" + b["scene"]] = True
        self.classes["focus"] = bool(b.get("focus"))
        state.set_attr(self, "id", "beat-" + b["key"])
        for name, value in (("data-play-beat", b["key"]), ("data-owner", "lib"), ("aria-label", "Play " + b["name"])):
            state.set_attr(self.play_button, name, value)
        self.bpm.text = "%d BPM" % b["bpm"]
        self.per_bar.text = "%s beats/bar" % b["beatsPerBar"]
        self.syllables.text = "%s syllables/line" % yb.target_text(b)
        self.bars.visible = (b.get("lines") or 1) > 1
        self.bars.text = "%s bars/line" % b.get("lines")
        self.save_button.visible = bool(b.get("pack"))
        self.save_button.text = "Unlock to save the loop" if yb.pack_locked(b) else "Save the loop"
        state.set_control_attr(self.save_button, "aria-label", "%s: %s" % (self.save_button.text, b["name"]))

    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        """The loop as a WAV file, to use in another program."""
        b = self.item
        if yb.pack_locked(b):
            lifetime.offer(yb.pack(b["pack"])["name"])
            return
        self.save_button.enabled = False
        try:
            r = window.YB.player.loop(b["key"], b["bpm"])
            window.YB.takes.save(window.YB.takes.wav(r.data, r.rate), "yabanana-%s-%dbpm.wav" % (b["key"], b["bpm"]))
            state.toast("%s saved: it loops without a gap at %d BPM." % (b["name"], b["bpm"]), "ok")
        finally:
            self.save_button.enabled = True
