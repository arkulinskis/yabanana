import anvil.js
from anvil import *
from anvil.js import window

from ._anvil_designer import TakeRowTemplate
from ... import state

STEP = 20  # milliseconds per press


class TakeRow(TakeRowTemplate):
    """Record a take: one kept take. item = {id, n, when, secs, bpm, nudge}. Play, line the voice up with the beat, save
    (WAV with the beat, or the voice alone), delete (asks twice)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        t = self.item
        self._ms, self._sure, self._playing = int(t.get("nudge") or 0), False, False
        redone = t.get("parent") is not None
        self.name.text = "Take %d%s" % (t["n"], ", bar %d redone" % (t["bar"] + 1) if redone else "")
        if t.get("fresh") and redone:  # just made: one press takes it back, the take it came from is still there
            self._sure, self.del_button.text, self.del_button.role = True, "Undo", ["btn", "btn-sm", "ic-back"]
        self.meta.text = "%d:%02d · %d BPM · %s" % (int(t["secs"]) // 60, int(t["secs"]) % 60, t["bpm"], state.ago(t["when"]))
        self._draw()

    def _draw(self):
        self.nudge_label.text = "on the beat" if not self._ms else "%d ms %s" % (abs(self._ms), "later" if self._ms > 0 else "earlier")

    def _tell(self, error):
        if self.parent is not None:
            self.parent.raise_event("x-error", error=str(error))

    def _done(self, error, data):
        if error:
            self._tell(error)

    @handle("play_button", "click")
    def play_button_click(self, **event_args):
        if self._playing:
            window.YB.takes.stopPlay()
        else:
            self._play()

    def _play(self):
        window.YB.takes.play(self.item["id"], anvil.js.report_exceptions(self._played), state.store_get("takeSpeed", 1))

    @handle("redo_button", "click")
    def redo_button_click(self, **event_args):
        self.parent.raise_event("x-redo", take=dict(self.item))

    @handle("video_button", "click")
    def video_button_click(self, **event_args):
        self.parent.raise_event("x-video", take=self.item["id"])

    def _played(self, what):
        what = str(what)
        if what.startswith("error:"):
            self._tell(what[6:])
        self._playing = what == "playing"
        self.play_button.text = "Stop" if self._playing else "Play"
        self.play_button.role = ["btn", "btn-primary", "btn-icon", "ic-stop" if self._playing else "ic-play"]

    def _nudge(self, by):
        self._ms = max(-300, min(300, self._ms + by))
        self._draw()
        again = self._playing
        window.YB.takes.nudge(self.item["id"], self._ms, anvil.js.report_exceptions(self._nudged_playing if again else self._done))

    def _nudged_playing(self, error, data):
        if error:
            self._tell(error)
        else:  # hear the change at once
            self._play()

    @handle("early_button", "click")
    def early_button_click(self, **event_args):
        self._nudge(-STEP)

    @handle("late_button", "click")
    def late_button_click(self, **event_args):
        self._nudge(STEP)

    @handle("mix_button", "click")
    def mix_button_click(self, **event_args):
        self.mix_button.enabled = False
        self.mix_button.text = "Mixing…"
        window.YB.takes.mix(self.item["id"], anvil.js.report_exceptions(self._mixed))

    def _mixed(self, error, data):
        self.mix_button.enabled = True
        self.mix_button.text = "Save with beat"
        self._done(error, data)

    @handle("voice_button", "click")
    def voice_button_click(self, **event_args):
        window.YB.takes.voice(self.item["id"], anvil.js.report_exceptions(self._done))

    @handle("del_button", "click")
    def del_button_click(self, **event_args):
        if not self._sure:
            self._sure = True
            self.del_button.text = "Delete for good?"
            return
        window.YB.takes.remove(self.item["id"], anvil.js.report_exceptions(self._removed))

    def _removed(self, error, data):
        if error:
            self._tell(error)
        elif self.parent is not None:
            self.parent.raise_event("x-changed")
