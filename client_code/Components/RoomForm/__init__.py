from anvil import *

from ._anvil_designer import RoomFormTemplate
from ... import state, yb

LINES, MINUTES = (2, 4, 8, 12, 16), (3, 5, 8, 10, 15, 20, 30, 45)  # Rooms.LINES, Rooms.MINUTES on the server


class RoomForm(RoomFormTemplate):
    """The task of a workshop room, used for a new one (Pages/Rooms) and while people are coming in (Pages/RoomLead)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self.lines_box.items = [("%d lines" % n, n) for n in LINES]
        self.minutes_box.items = [("%d minutes" % n, n) for n in MINUTES]
        state.set_control_attr(self.lines_box, "aria-label", "Lines per person")
        state.set_control_attr(self.minutes_box, "aria-label", "Minutes to write")
        state.control(self.title_box).setAttribute("maxlength", "60")
        state.control(self.theme_box).setAttribute("maxlength", "400")
        self.show({})

    def show(self, room):
        self.scene, self.beat, self.lang = room.get("scene") or "rap", room.get("beat") or "boombap", room.get("lang") or "en"
        self.title_box.text, self.theme_box.text = room.get("title") or "", room.get("theme") or ""
        self.lines_box.selected_value, self.minutes_box.selected_value = room.get("lines") or 4, room.get("minutes") or 10
        self._draw()

    def data(self):
        b = yb.beat(self.beat)
        return {"title": (self.title_box.text or "").strip(), "theme": (self.theme_box.text or "").strip(), "scene": self.scene,
                "beat": self.beat, "bpm": b["bpm"], "bpl": b.get("lines") or 1, "lines": self.lines_box.selected_value,
                "minutes": self.minutes_box.selected_value}

    def _draw(self):
        for el, v in ((self.sc_rap, "rap"), (self.sc_poetry, "poetry"), (self.sc_pop, "pop")):
            el.classes["on"] = self.scene == v
        self.lang_en.classes["on"], self.lang_fr.classes["on"] = self.lang == "en", self.lang == "fr"
        b = yb.beat(self.beat)
        self.beat_button.text = "%s, %d BPM" % (b["name"], b["bpm"])
        state.set_control_attr(self.beat_button, "aria-label", "Beat: %s. Pick another beat" % b["name"])

    def scene_click(self, event):
        self.scene = str(event.currentTarget.getAttribute("data-v"))
        if yb.beat(self.beat)["scene"] != self.scene:
            self.beat = yb.START_BEAT[self.scene]
        self._draw()

    def lang_click(self, event):
        self.lang = str(event.currentTarget.getAttribute("data-v"))
        self._draw()

    @handle("beat_button", "click")
    def beat_button_click(self, **event_args):
        from ...Dialogs.BeatPicker import BeatPicker
        key = alert(BeatPicker(current=self.beat), buttons=[], large=True, role="app-dialog")
        if key:
            self.beat = key
            self._draw()
