import json

from anvil import *
from anvil.js import window

from ._anvil_designer import MachineTemplate
from ... import state, yb


class Machine(MachineTemplate):
    """The Verse machine: the song's lines as pads on a drum machine (drawn by YB.machine, theme/assets/yb-nd.js), with
    real buttons for everything a click on it does: play, turn the page, and a line of text that says what is showing
    (how many syllables, does it fit the beat, what rhymes with the pad you clicked)."""

    def __init__(self, **properties):
        self._owner, self._hint, self._m, self._data = "machine", "", None, None
        super().__init__(**properties)

    @property
    def owner(self):
        return self._owner

    @owner.setter
    def owner(self, value):
        self._owner = value or "machine"

    @property
    def hint(self):
        return self._hint

    @hint.setter
    def hint(self, value):
        self._hint = value or ""

    @handle("", "show")
    def form_show(self, **event_args):
        self._mount()

    @handle("", "hide")
    def form_hide(self, **event_args):
        if self._m is not None:
            self._m.dispose()
            self._m = None

    def _mount(self):
        if self._m is None and self._data is not None and window.YB.get("machine"):
            self._m = window.YB.machine(self.dom_nodes["stage"], {"owner": self._owner, "onRead": self._read, "onPick": self._pick})
            self._m.set(yb.to_js(self._data))

    def draw(self, sections, scene="rap", beat="boombap", bpm=None, bpl=1, target=None):
        lines = []
        for s in sections or []:
            first = True
            for ln in (s.get("text") or "").split("\n"):
                if ln.strip():
                    lines.append({"text": ln.strip(), "kind": (s.get("kind") or "Verse") if first else ""})
                    first = False
        data = {"lines": lines, "scene": scene or "rap", "beat": beat, "bpm": bpm, "bpl": bpl or 1, "target": target}
        if data == self._data and self._m is not None:
            return
        self._data = data
        self.play_button.enabled = bool(lines)
        if self._m is not None:
            self._m.set(yb.to_js(data))
        elif self.dom_nodes["stage"].isConnected:  # the words arrived after the page was shown
            self._mount()

    def recount(self):
        """The language of the words changed: count the same lines again at the next draw()."""
        self._data = None

    def focus_line(self, n):
        if self._m is not None:
            self._m.focus(n)

    # ---------------------------------------------------------------- what it says
    def _read(self, info):
        i = json.loads(window.JSON.stringify(info))
        on = i["playing"]
        self.play_button.text = "Stop" if on else "Play the verse"
        self.play_button.role = ["btn", "btn-sm", "btn-primary", "ic-stop" if on else "ic-play"]
        self.pager.visible = i["pages"] > 1
        self.page_label.text = "%d / %d" % (i["page"], i["pages"])
        aim = str(i["lo"]) if i["lo"] == i["hi"] else "%d to %d" % (i["lo"], i["hi"])
        p = i.get("picked")
        if not i["lines"]:
            text = "Write a line and it lands here as pads, one per syllable."
        elif p:
            text = "“%s” has %s" % (p["word"], state.plural(p["syllables"], "syllable"))
            text += " and rhymes here with %s." % ", ".join(p["rhymes"]) if p["rhymes"] else ". Nothing in this song rhymes with it yet."
        elif on:
            n = i["syllables"]
            fit = "fits" if i["lo"] <= n <= i["hi"] else ("%d over" % (n - i["hi"]) if n > i["hi"] else "room for %d more" % (i["lo"] - n))
            text = "%s, line %d: %s, %s." % (i["kind"] or "Verse", i["line"], state.plural(n, "syllable"), fit)
        else:
            text = self._hint or "One pad per syllable, tall ones are stressed. This beat fits %s a line; pads over the edge are too many." % aim
        self.read_label.text = text

    def _pick(self, word):
        self.raise_event("pick", word=str(word))

    @handle("play_button", "click")
    def play_button_click(self, **event_args):
        if self._m is not None:
            self._m.play()

    @handle("prev_button", "click")
    def prev_button_click(self, **event_args):
        if self._m is not None:
            self._m.page(-1)

    @handle("next_button", "click")
    def next_button_click(self, **event_args):
        if self._m is not None:
            self._m.page(1)
