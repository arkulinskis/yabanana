import json

import anvil.js
from anvil import *
from anvil.js import window

from ._anvil_designer import SayItTemplate
from ... import state, yb


class SayIt(SayItTemplate):
    """Studio → Say it: speak or rap, and get the lines as text (theme/assets/yb-voice.js). On this device (Whisper in the
    browser) unless the writer picks the browser's own recognition and ticks that the sound may go to the browser's maker.
    Closes with the text for the song, or None."""

    def __init__(self, song, lang="en", **properties):
        super().__init__(**properties)
        self.song, self.lang = song, "fr" if lang == "fr" else "en"
        self.voice = window.YB.voice
        can = json.loads(window.JSON.stringify(self.voice.can()))
        self.browser_row.visible = can["browser"]
        self.way = "device" if can["device"] else "browser"
        for v in ("device", "browser"):
            el = self.dom_nodes["way_" + v]
            el.checked = v == self.way
            el.addEventListener("change", anvil.js.report_exceptions(self._way))
        self.dom_nodes["way_device"].disabled = not can["device"]
        self.beat_box.checked = True
        state.live(self.live_text)
        state.set_control_attr(self.text_box, "aria-label", "What we heard")
        self._step("setup")
        self._draw()
        if not can["device"] and not can["browser"]:
            self.start_button.enabled = False
            self._error("This browser can't listen. Try a recent Chrome, Edge, Firefox or Safari.")

    def _draw(self):
        self.lang_en.classes["on"], self.lang_fr.classes["on"] = self.lang == "en", self.lang == "fr"
        self.ok_box.visible = self.way == "browser"
        self.start_button.enabled = self.way == "device" or bool(self.ok_box.checked)

    def _step(self, step):
        self.step = step
        self.setup_part.visible = self.start_button.visible = step == "setup"
        self.live_part.visible = step in ("live", "busy")
        self.stop_button.visible = step == "live"
        self.result_part.visible = self.add_button.visible = self.again_button.visible = step == "result"

    def _error(self, text):
        self.msg.text, self.msg.visible = text, bool(text)

    def _way(self, event):
        self.way = "browser" if self.dom_nodes["way_browser"].checked else "device"
        self._draw()

    def lang_click(self, event):
        self.lang = str(event.currentTarget.getAttribute("data-v"))
        self._draw()

    @handle("ok_box", "change")
    def ok_box_change(self, **event_args):
        self._draw()

    @handle("start_button", "click")
    def start_button_click(self, **event_args):
        self._error("")
        s = self.song
        self._step("live")
        self.live_text.text = "Waiting for the microphone. Allow it if your browser asks."
        yb.stop_beat()
        b = yb.beat(s["beat"])
        self.voice.start(yb.to_js({"way": self.way, "lang": self.lang, "beat": s["beat"] if self.beat_box.checked else None,
                                   "bpm": s.get("bpm") or b["bpm"], "bpl": s.get("bars_per_line") or 1, "target": b["target"]}),
                         anvil.js.report_exceptions(self._event))

    def _event(self, kind, value):
        kind = str(kind)
        if kind == "level":
            self.dom_nodes["level"].style.width = "%d%%" % min(100, round(float(value) * 115))
        elif kind == "count":
            self.live_text.text = "One bar to count you in"
        elif kind == "live":
            self.live_text.text = "Go. We're listening."
        elif kind == "words":
            self.live_text.text = str(value)
        elif kind == "time" and self.step == "live" and float(value) > 75:
            self.stop_button.text = "That's it (%d s left)" % max(0, 90 - int(float(value)))
        elif kind == "busy":
            self._step("busy")
            self.live_text.text = str(value)
        elif kind == "error":
            self._step("setup")
            self._error(str(value))
        elif kind == "lines":
            if value is None:
                self._step("setup")
                return
            lines = json.loads(str(value))
            self.text_box.text = "\n".join(lines)
            self._step("result")
            if not lines:
                self._error("Nothing was understood. Try again, a little closer to the microphone.")

    @handle("stop_button", "click")
    def stop_button_click(self, **event_args):
        self.stop_button.text = "That's it"
        self.voice.stop()

    @handle("again_button", "click")
    def again_button_click(self, **event_args):
        self._error("")
        self._step("setup")

    @handle("add_button", "click")
    def add_button_click(self, **event_args):
        text = "\n".join(x.strip() for x in (self.text_box.text or "").split("\n") if x.strip())
        if not text:
            self._error("There are no words here yet.")
            return
        self.raise_event("x-close-alert", value={"text": text, "lang": self.lang})

    @handle("cancel_button", "click")
    def cancel_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)

    @handle("", "hide")
    def form_hide(self, **event_args):
        self.voice.cancel()
