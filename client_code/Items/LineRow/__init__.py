from anvil import *

from ._anvil_designer import LineRowTemplate


class LineRow(LineRowTemplate):
    """Editor → Who wrote each line: item = {names, text, n, first}. n = the writer's colour (0 = more than one writer or
    nobody here now); first = the first line in a run by the same writer: only that one shows the name."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self.box.classes["w%d" % self.item["n"]] = True
        self.box.classes["first"] = bool(self.item["first"])
