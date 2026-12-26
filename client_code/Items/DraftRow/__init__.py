from anvil import *
from anvil.js import window

from ._anvil_designer import DraftRowTemplate
from ... import state


class DraftRow(DraftRowTemplate):
    """Drafts: one kept copy. item = a row of drafts_list + open. Its button raises x-open (draft_id) on the panel."""

    def __init__(self, **properties):
        super().__init__(**properties)
        d = self.item
        self.classes["open"] = bool(d.get("open"))
        self.open_button.text = str(window.YB.whenText(d["when"]))
        state.set_control_attr(self.open_button, "aria-pressed", "true" if d.get("open") else "false")
        state.set_control_attr(self.open_button, "data-key", d["id"])
        self.what.text = (d["name"] or d["label"]) + (" · the song as it is now" if d.get("current") else "")
        bits = [state.plural(d["lines"], "line")]
        if d["added"]:
            bits.append("%d new" % d["added"])
        if d["gone"]:
            bits.append("%d gone" % d["gone"])
        self.change.text = " · ".join(bits + ["by " + d["who"]])

    @handle("open_button", "click")
    def open_button_click(self, **event_args):
        self.parent.raise_event("x-open", draft_id=self.item["id"])
