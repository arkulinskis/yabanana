import anvil.server
from anvil import *
from anvil.js import window

from ._anvil_designer import DraftsTemplate
from ... import lifetime, state

MARK = {"back": ("+", "Would come back: "), "away": ("−", "Would go: ")}


class Drafts(DraftsTemplate):
    """Studio → Drafts: the kept copies of one song (server: Drafts.py), what changed since, bring one back (closes with
    the server's desk), keep one by hand, download them all with their dates."""

    def __init__(self, song_id, **properties):
        super().__init__(**properties)
        self.song_id, self.open_id = song_id, None
        self.view_part.visible = False
        state.control(self.name_box).setAttribute("maxlength", "60")
        state.set_control_attr(self.name_box, "aria-label", "Name for this draft (optional)")
        self.list_panel.add_event_handler("x-open", self._open)
        self._load()

    def _call(self, fn, *args):
        self.msg.visible = False
        try:
            r = anvil.server.call(fn, *args)
        except anvil.server.AppOfflineError:
            r = {"ok": False, "error": "You seem to be offline. Try again in a moment."}
        if not r.get("ok"):
            self.msg.text, self.msg.visible = str(r.get("error") or "That didn't work."), True
            return None
        return r

    def _load(self):
        r = self._call("drafts_list", self.song_id)
        if r is None:
            self.keep_button.enabled = self.record_button.enabled = False
            return
        self.title = r["title"]
        self.rows = r["drafts"]
        self._draw()
        self.hint.text = "Pick a draft on the list." if self.rows else "No drafts yet. Write a line and keep it."
        self.record_button.enabled = bool(self.rows)
        self.limit_label.text = ("%d of up to %d drafts kept for this song. The first one and the ones you shared always stay."
                                 % (len(self.rows), r["limit"]))
        self.more_button.visible = bool(r["more"]) and lifetime.gate_on()

    def _draw(self):
        self.list_panel.items = [dict(d, open=d["id"] == self.open_id) for d in self.rows]

    def _open(self, draft_id, **event_args):
        r = self._call("draft_open", draft_id)
        if r is None:
            return
        self.open_id = draft_id
        self._draw()
        d = r["draft"]
        self.hint.visible, self.view_part.visible = False, True
        self.view_title.text = d["title"]
        state.heading(self.view_title, 3)
        same = not r["back"] and not r["away"]
        self.view_note.text = "The same words as now." if same else "Bringing it back returns %s and takes out %s of today's." % (
            state.plural(r["back"], "line"), state.plural(r["away"], "line"))
        self.restore_button.visible = not same
        esc = window.UI.esc
        html = []
        for x in r["rows"]:
            if x["kind"] == "head":
                html.append("<h4>%s</h4>" % esc(x["text"]))
            else:
                sign, say = MARK.get(x["kind"], ("", ""))
                html.append('<p class="%s"><i aria-hidden="true">%s</i><span class="ui-sr">%s</span><span>%s</span></p>' % (
                    x["kind"], sign, say, esc(x["text"])))
        self.dom_nodes["words"].innerHTML = "".join(html)

    @handle("keep_button", "click")
    def keep_button_click(self, **event_args):
        if self._call("draft_keep", self.song_id, self.name_box.text or ""):
            self.name_box.text = ""
            state.toast("Kept, with today's date.", "ok")
            self._load()

    @handle("name_box", "pressed_enter")
    def name_box_pressed_enter(self, **event_args):
        self.keep_button_click()

    @handle("restore_button", "click")
    def restore_button_click(self, **event_args):
        r = self._call("draft_restore", self.open_id)
        if r is not None:
            self.raise_event("x-close-alert", value=r["desk"])

    @handle("record_button", "click")
    def record_button_click(self, **event_args):
        r = self._call("draft_record", self.song_id)
        if r is not None:
            window.YB.saveText(self.title + " drafts", r["text"])

    @handle("more_button", "click")
    def more_button_click(self, **event_args):
        lifetime.offer("Keeping 200 drafts per song")

    @handle("done_button", "click")
    def done_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)
