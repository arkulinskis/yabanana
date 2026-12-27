import json

import anvil.js
from anvil import *
from anvil.js import window

from ._anvil_designer import TakesTemplate
from ... import state, yb


class Takes(TakesTemplate):
    """Studio → Record a take: one bar of count-in, the words line by line, the beat in your ears and your voice on its own
    track. One bar of a take can be done again, takes can be practised with slower, and a take can go into a lyric video
    (closes with {"video": id}). Everything is done and kept in this browser (theme/assets/yb-takes.js); nothing is sent to the server."""

    def __init__(self, song, **properties):
        super().__init__(**properties)
        self.song = song
        self.user = (state.me() or {}).get("id")
        self.takes = window.YB.takes
        self._on = self._unprompt = None
        state.live(self.status)
        self.takes_panel.add_event_handler("x-changed", self._load)
        self.takes_panel.add_event_handler("x-error", self._error)
        self.takes_panel.add_event_handler("x-redo", self._redo)
        self.takes_panel.add_event_handler("x-video", self._video)
        self._redoing = self._fresh = None
        self.redo_part.visible = self.takes_head.visible = False
        state.set_control_attr(self.bar_box, "aria-label", "Which bar")
        self._draw_speed()
        self._idle()
        if not self.takes.can():
            self.rec_button.enabled = False
            self._error("This browser can't record. Try a recent Chrome, Edge, Firefox or Safari.")

    @handle("", "show")
    def form_show(self, **event_args):
        if self._unprompt is None:
            lines = yb.song_lines(self.song["sections"])
            self._unprompt = self.takes.prompt(self.dom_nodes["prompt"], yb.to_js(lines), self.song["beat"],
                                               self.song.get("bars_per_line") or 1)
            self._load()

    @handle("", "hide")
    def form_hide(self, **event_args):
        self.takes.stop(True)
        self.takes.stopPlay()
        if self._unprompt is not None:
            self._unprompt()
            self._unprompt = None

    def _load(self, **event_args):
        self.takes.list(self.user, self.song["id"], anvil.js.report_exceptions(self._listed))

    def _listed(self, error, data):
        if error:
            self._error(str(error))
            return
        rows = json.loads(str(data)) if data else []
        self.takes_head.visible = bool(rows)
        self.takes_panel.items = [dict(t, n=len(rows) - i, fresh=t["id"] == self._fresh) for i, t in enumerate(rows)]

    def _error(self, error, **event_args):
        self.msg.text, self.msg.visible = error, True

    def _idle(self, text="Use headphones, so the microphone hears you and not the beat."):
        self._on = False
        self.rec_button.text, self.rec_button.role = "Record", ["btn", "btn-primary", "btn-lg", "ic-mic"]
        self.drop_button.visible = False
        self.status.text = text
        self.dom_nodes["level"].style.width = "0"

    @handle("rec_button", "click")
    def rec_button_click(self, **event_args):
        if self._on:
            self.takes.stop(True)
            return
        self.msg.visible = False
        s = self.song
        self._on = True
        self.rec_button.text, self.rec_button.role = "Stop and keep", ["btn", "btn-lg", "ic-stop"]
        self.status.text = "Waiting for the microphone. Allow it if your browser asks."
        self.takes.record({"user": self.user, "song": s["id"], "title": s["title"], "beat": s["beat"], "bpm": s["bpm"],
                           "bpl": s.get("bars_per_line") or 1, "lines": yb.song_lines(s["sections"])},
                          anvil.js.report_exceptions(self._event))

    @handle("drop_button", "click")
    def drop_button_click(self, **event_args):
        self.takes.stop(False)

    def _event(self, kind, value):
        kind = str(kind)
        if kind == "level":
            self.dom_nodes["level"].style.width = "%d%%" % min(100, round(float(value) * 115))
        elif kind == "before":
            self.drop_button.visible = True
            self.status.text = "Listen to the bar before. You're next."
        elif kind == "count":
            self.drop_button.visible = True
            self.status.text = "One bar to count you in"
        elif kind == "live":
            self.status.text = "Recording"
        elif kind == "done":
            redone, self._redoing = self._redoing, None
            if redone is None:
                self._idle("Kept on this device." if value is not None else "Nothing kept.")
            elif value is None:
                self._idle("Nothing changed.")
            else:
                self._fresh = int(value)
                self._idle("Bar %d is new. The take you had is still in the list." % (redone + 1))
            self.redo_part.visible = False
            self._load()
        elif kind == "error":
            self._redoing = None
            self._idle("")
            self._error(str(value))

    # ---- practice speed: the beat is played slower, the voice is stretched, neither changes pitch (YB.takes.play)
    def _draw_speed(self):
        now = float(state.store_get("takeSpeed", 1) or 1)
        for el, v in ((self.sp_100, 1), (self.sp_85, 0.85), (self.sp_70, 0.7), (self.sp_50, 0.5)):
            el.classes["on"] = now == v

    def speed_click(self, event):
        state.store_set("takeSpeed", float(event.currentTarget.getAttribute("data-v")))
        self._draw_speed()
        self.takes.stopPlay()

    # ---- one bar again
    def _redo(self, take, **event_args):
        if self._on:
            return
        self._picked = take
        bars = json.loads(window.JSON.stringify(self.takes.bars(yb.to_js(take))))
        self.bar_box.items = [("Bar %d%s" % (b["bar"] + 1, ": " + b["text"][:46] if b["text"] else ""), b["bar"]) for b in bars]
        self.bar_box.selected_value = bars[0]["bar"]
        self.redo_title.text = "Redo one bar of take %d" % take["n"]
        self.redo_part.visible = True
        self.takes.stopPlay()
        state.focus(self.bar_box)

    @handle("bar_cancel", "click")
    def bar_cancel_click(self, **event_args):
        self.redo_part.visible = False

    @handle("bar_button", "click")
    def bar_button_click(self, **event_args):
        if self._on:
            return
        self.msg.visible = False
        self._on, self._redoing = True, int(self.bar_box.selected_value)
        self.rec_button.text, self.rec_button.role = "Stop", ["btn", "btn-lg", "ic-stop"]
        self.status.text = "Waiting for the microphone. Allow it if your browser asks."
        self.takes.punch(yb.to_js({"id": self._picked["id"], "bar": self._redoing}), anvil.js.report_exceptions(self._event))

    def _video(self, take, **event_args):
        self.raise_event("x-close-alert", value={"video": take})

    @handle("done_button", "click")
    def done_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)
