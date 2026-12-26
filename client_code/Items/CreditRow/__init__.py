from anvil import *

from ._anvil_designer import CreditRowTemplate
from ... import state


class CreditRow(CreditRowTemplate):
    """Write together → Who wrote what: item = {names, lines, share} (share: 0 to 1 of the longest bar)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self.fill.style["width"] = "%d%%" % round(self.item["share"] * 100)
        self.n.text = state.plural(self.item["lines"], "line")
