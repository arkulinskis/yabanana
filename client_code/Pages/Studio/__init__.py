import anvil.server
from anvil import *
from anvil.js import window

from ._anvil_designer import StudioTemplate
from ... import state


class Studio(StudioTemplate):
    """#studio: your notebook of drafts and shared songs, with totals, this week's challenge banner and "New since
    your last visit" (reviews, bananas and remixes on your songs: Songs.my_activity). The last visit is remembered in
    this browser (state.store "activitySeen" = the server's time), so nothing new is stored on the server and each
    item shows up once. Songs you write with someone are in the list too. At the bottom: everything as one text file,
    and the bin (deleted songs for 30 days). Members only."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.bin_panel.add_event_handler("x-changed", self._changed)
        self._news(self._load() > 0)

    def _load(self):
        d = state.call("my_songs")
        t = d["totals"]
        self.chal.data = d.get("challenge")
        self.t_published.text, self.t_drafts.text = str(t["published"]), str(t["drafts"])
        self.t_drafts_word.text = "draft" if t["drafts"] == 1 else "drafts"
        self.t_upvotes.text, self.t_reviews.text = str(t["upvotes"]), str(t["reviews"])
        self.songs_panel.items = d["songs"]
        self.songs_panel.visible = bool(d["songs"])
        self.empty.visible = not d["songs"]
        self.export_button.visible = bool(d["songs"])
        self.bin_part.visible = bool(d["bin"])
        self.bin_title.text = "Bin (%d)" % len(d["bin"])
        self.bin_panel.items = d["bin"]
        return t["published"]

    def _changed(self, **event_args):
        self._load()

    @handle("export_button", "click")
    def export_button_click(self, **event_args):
        r = state.call("export_songs")
        if r:
            window.YB.saveText("notebook", r["text"])
            state.toast("Saved %s." % state.plural(r["songs"], "song"), "ok")

    def _news(self, has_shared):
        seen = state.store_get("activitySeen")
        try:
            a = anvil.server.call_s("my_activity", seen)
        except Exception as e:  # the notebook still works without it
            print("my_activity failed: %r" % e)
            self.news_part.visible = False
            return
        events = a.get("events") or []
        self.news_part.visible = bool(events) or (bool(seen) and has_shared)
        self.news_title.text = "New since your last visit" if seen else "On your songs lately"
        self.news_panel.items = events
        self.news_panel.visible = bool(events)
        self.news_none.visible = not events
        self.news_none.text = "All caught up: no new reviews, bananas, remixes or followers since your last visit."
        if a.get("now"):
            state.store_set("activitySeen", a["now"])
