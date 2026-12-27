import json
import re

import anvil.js
from anvil import *
from anvil.js import window

from ._anvil_designer import LyricVideoTemplate
from ... import state, yb


class LyricVideo(LyricVideoTemplate):
    """A verse as a video: the words light up on the beat, with or without your take (theme/assets/yb-video.js makes the MP4 in
    this browser). song = {id, title, scene, beat, bpm, bars_per_line, sections}; take = a take's id to start with."""

    def __init__(self, song, author="", take=None, **properties):
        super().__init__(**properties)
        self.song, self.author, self.take = song, author, take
        self.shape, self.look = state.store_get("videoSize", "tall"), state.store_get("videoLook", "night")
        self._stop = self._signal = self._plan = None
        parts, at = [("The whole song", -1)], 0
        self.parts = []
        for x in song.get("sections") or []:
            lines = [ln.strip() for ln in (x.get("text") or "").split("\n") if ln.strip()]
            if lines:
                parts.append(("%s: %s" % (x["kind"], lines[0][:40]), len(self.parts)))
                self.parts.append((at, lines))
            at += len(lines)
        self.part_box.items = parts
        self.part_box.selected_value = -1 if len(self.parts) == 1 or take is not None else 0
        state.set_control_attr(self.part_box, "aria-label", "Which part")
        state.set_control_attr(self.take_box, "aria-label", "Your voice")
        self.take_row.visible = self.bar.visible = self.stop_button.visible = False
        self._draw()

    @handle("", "show")
    def form_show(self, **event_args):
        self._picture()
        window.YB.takes.list((state.me() or {}).get("id"), self.song["id"], anvil.js.report_exceptions(self._listed))
        if not window.YB.video.can(self.shape):
            self.make_button.enabled = False
            self._error("This browser can play the preview but can't make the file. Chrome and Edge can, on a computer or an Android phone.")

    def _listed(self, error, data):
        rows = json.loads(str(data)) if data and not error else []
        self.take_row.visible = bool(rows)
        self.take_box.items = [("Only the beat", None)] + [("Take %d, %s" % (len(rows) - i, state.ago(t["when"])), t["id"]) for i, t in enumerate(rows)]
        ids = [t["id"] for t in rows]
        self.take_box.selected_value = self.take if self.take in ids else None

    def _error(self, text):
        self.msg.text, self.msg.visible = text, bool(text)

    def _draw(self):
        self.sz_tall.classes["on"], self.sz_wide.classes["on"] = self.shape == "tall", self.shape == "wide"
        for el, v in ((self.lk_night, "night"), (self.lk_cream, "cream"), (self.lk_scene, "scene")):
            el.classes["on"] = self.look == v
        self.screen.classes["wide"] = self.shape == "wide"

    def _make_plan(self):
        s, i = self.song, self.part_box.selected_value
        first, lines = (0, [ln for _, part in self.parts for ln in part]) if i is None or i < 0 else self.parts[i]
        self._plan = window.YB.video.plan(yb.to_js({
            "lines": lines, "from": first, "title": s["title"], "author": self.author, "beat": s["beat"], "bpm": s.get("bpm"),
            "bpl": s.get("bars_per_line") or 1, "scene": s["scene"], "look": self.look, "size": self.shape, "take": self.take_box.selected_value}))
        return self._plan

    def _picture(self):
        self._end_preview()
        p = self._make_plan()
        window.YB.video.still(self.dom_nodes["canvas"], p)
        cut = int(p.cut)
        self.facts.text = "%d seconds, %s.%s" % (round(p.secs), "1080 × 1920" if self.shape == "tall" else "1920 × 1080",
                                                " The last %s left out: a video can be 3 minutes long." % ("line is" if cut == 1 else "%d lines are" % cut) if cut else "")

    @handle("part_box", "change")
    @handle("take_box", "change")
    def choice_change(self, **event_args):
        self._picture()

    def size_click(self, event):
        self.shape = str(event.currentTarget.getAttribute("data-v"))
        state.store_set("videoSize", self.shape)
        self._draw()
        self._picture()

    def look_click(self, event):
        self.look = str(event.currentTarget.getAttribute("data-v"))
        state.store_set("videoLook", self.look)
        self._draw()
        self._picture()

    # ---------------------------------------------------------------- preview
    def _end_preview(self):
        if self._stop is not None:
            stop, self._stop = self._stop, None
            stop()

    @handle("play_button", "click")
    def play_button_click(self, **event_args):
        if self._stop is not None:
            self._end_preview()
            return
        self._error("")
        yb.stop_beat()
        self._stop = window.YB.video.preview(self.dom_nodes["canvas"], self._make_plan(), anvil.js.report_exceptions(self._preview_over))
        self.play_button.text, self.play_button.role = "Stop", ["btn", "ic-stop"]

    def _preview_over(self, error=None):
        self._stop = None
        self.play_button.text, self.play_button.role = "Preview", ["btn", "ic-play"]
        if error:
            self._error(str(error))

    # ---------------------------------------------------------------- the file
    def _progress(self, part):
        n = round(float(part) * 100)
        self.dom_nodes["fill"].style.width = "%d%%" % n
        state.set_attr(self.bar, "aria-valuenow", n)

    @handle("make_button", "click")
    def make_button_click(self, **event_args):
        self._end_preview()
        self._error("")
        self._signal = yb.to_js({"aborted": False})
        for c in (self.make_button, self.play_button, self.part_box, self.take_box):
            c.enabled = False
        self.bar.visible = self.stop_button.visible = True
        self._progress(0)
        try:
            r = window.YB.video.make(self._make_plan(), anvil.js.report_exceptions(self._progress), self._signal)
            name = re.sub(r"[^a-z0-9]+", "-", self.song["title"].lower()).strip("-") or "song"
            window.YB.takes.save(r.blob, "yabanana-%s-%s.mp4" % (name[:40], self.shape))
            state.toast("Your video is saved: %d seconds." % round(r.seconds), "ok")
        except Exception as e:
            text = str(e).replace("Error: ", "")
            if "Stopped." not in text:
                print("video failed: %r" % (e,))
                self._error(text)
        finally:
            self._signal = None
            for c in (self.make_button, self.play_button, self.part_box, self.take_box):
                c.enabled = True
            self.bar.visible = self.stop_button.visible = False

    @handle("stop_button", "click")
    def stop_button_click(self, **event_args):
        if self._signal is not None:
            self._signal["aborted"] = True

    @handle("done_button", "click")
    def done_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)

    @handle("", "hide")
    def form_hide(self, **event_args):
        self._end_preview()
        if self._signal is not None:
            self._signal["aborted"] = True
