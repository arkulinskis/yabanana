from anvil import *
import anvil.server
from anvil.js import window

from ._anvil_designer import VerseTemplate
from ... import router, state, yb


class Verse(VerseTemplate):
    """#verse/<code>: four bars somebody sent you, and room for the next four (server: Friend.py). No account needed. The
    machine shows both together; what is typed is kept in this browser until it is sent."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.code = str(args[0]) if args else ""
        self._draw_t = None
        self.d = r = anvil.server.call("friend_open", self.code)
        if not r["ok"] or r["status"] != "open":
            self._closed(r)
            return
        self.closed_part.visible = False
        router.set_title("Your turn")
        n = r["want"]
        self.title.text = "%s wrote %s. You write what comes next." % (r["by"], "these bars" if len(r["lines"]) > 1 else "this line")
        state.heading(self.title, 1)
        self.lead.text = "From “%s”. Four more bars is %s here, on the beat %s at %d BPM." % (r["title"], state.plural(n, "line"), yb.beat(r["beat"])["name"], r["bpm"])
        self.dom_nodes["lines"].innerHTML = "".join("<p>%s</p>" % window.UI.esc(x) for x in r["lines"])
        window.YB.words.setLang(window.YB.words.langOf(r.get("lang") or "", "\n".join(r["lines"])))
        window.YB.flow.french(r["scene"])
        self.helper.scene = r["scene"]
        self.helper.redraw()
        for box, name, most in ((self.text_box, "Your lines", 1200), (self.name_box, "Your first name or pen name", 24)):
            state.set_control_attr(box, "aria-label", name)
            state.control(box).setAttribute("maxlength", str(most))
        me = state.me() or {}
        self.name_box.text = str(me.get("name") or "") if me.get("named") else ""
        self.text_box.text = state.store_get("verse:" + self.code, "") or ""
        self.until.text = "This link works until %s." % state.short_date(r["until"])
        self.keeps.text = ("What is kept: this name and your lines. Only %s sees them, and they go into the song only if %s says yes. "
                           "If not, they are erased. Either way the note is gone after 30 days." % (r["by"], r["by"]))
        if r.get("mine"):
            self.send_button.enabled = False
            self._say("This is your own link. Send it to a friend.")
        self._draw()
        if not yb.words_ready():
            yb.when_words(self._draw)

    def _say(self, text):
        self.msg.text, self.msg.visible = text or "", bool(text)

    def _closed(self, r, title="This verse is closed"):
        self.write_part.visible, self.closed_part.visible = False, True
        self.closed_title.text = title
        state.heading(self.closed_title, 1)
        self.closed_text.text = r.get("error") or "%s has an answer already, or took the link back." % (r.get("by") or "The writer")
        self.song_link.visible = bool(r.get("song_id"))
        if r.get("song_id"):
            router.link(self.song_link, "song", r["song_id"])

    def _draw(self, *args):
        self._draw_t = None
        r = self.d
        text = self.text_box.text or ""
        self.dom_nodes["flow"].innerHTML = window.YB.flowHtml(text, r["beat"], r["bpl"], None)
        self.machine.draw([{"kind": r["by"], "text": "\n".join(r["lines"])}, {"kind": "You", "text": text}], r["scene"], r["beat"], r["bpm"], r["bpl"])

    @handle("text_box", "change")
    def text_box_change(self, **event_args):
        state.store_set("verse:" + self.code, self.text_box.text or "")
        if getattr(self.dom_nodes["help"], "open"):
            self.helper.set_word(str(window.YB.wordAtCaret(state.control(self.text_box)) or ""))
        if self._draw_t is not None:
            window.clearTimeout(self._draw_t)
        self._draw_t = window.setTimeout(self._draw, 300)

    @handle("helper", "insert")
    def helper_insert(self, text, **event_args):
        have = self.text_box.text or ""
        self.text_box.text = have + ("" if not have or have[-1].isspace() else " ") + text
        self.text_box_change()

    @handle("helper", "lang")
    def helper_lang(self, value, **event_args):
        self._draw()

    @handle("send_button", "click")
    def send_button_click(self, **event_args):
        self._say("")
        self.send_button.enabled = False
        try:
            r = anvil.server.call("friend_answer", self.code, self.name_box.text or "", self.text_box.text or "", self.show_box.checked)
        finally:
            self.send_button.enabled = True
        if not r["ok"]:
            self._say(r["error"])
            return
        state.store_set("verse:" + self.code, None)
        yb.stop_beat()
        self._closed({"error": "%s sees your lines now and decides if they go into the song." % self.d["by"]}, "Sent. Nice one.")
        window.scrollTo(0, 0)

    @handle("", "hide")
    def form_hide(self, **event_args):
        if self._draw_t is not None:
            window.clearTimeout(self._draw_t)
