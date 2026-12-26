import random

from anvil import *
from anvil.js import window

from ._anvil_designer import LandingTemplate
from ... import lifetime, router, state

# The app's video on the Addanapp YouTube channel (APP_MAKER/youtube/manifest.json), shown in the Watch section.
YT_VIDEO = "TwZemZxbquE"
# The step-by-step how-to video (APP_MAKER/youtube/watch_both.py), the second frame in the Watch section.
YT_HOWTO = "RgMPw6HWCzQ"

# The machine's examples: made up for this page (never lines from real songs). Scene -> beat, tempo, words.
EXAMPLES = {
    "rap": ("boombap", 90, "Rent is due, the kettle is singing in the kitchen\nSame three chords and a neighbour who is itching\n"
                           "to knock on the wall, but the wall keeps the time\nso I nod at the plaster and I hand it a rhyme"),
    "poetry": ("iambic", 96, "The lamp went out. I kept your chair in place\nand set the clock to run a minute slow,\n"
                             "so all night long there'd be a little space\nbetween the dark and where I let you go"),
    "pop": ("fourfloor", 120, "Left my coat on your side of the door\nnow I dance in the cold and I want it more\n"
                              "keep the coat, keep the coat\nI got summer in my throat"),
}
OWN_MAX = 8  # lines a visitor can put in before "Keep writing this"


class Landing(LandingTemplate):
    """#landing: what visitors see first (also "About" for members). The promise for three scenes (rap, poetry, pop),
    the Verse machine with an example per scene (a visitor's own lines replace it and come along to #studio/new), the
    studio's tools, live random songs from the Stage, how reviews work, FAQ, the videos. The first scene shown is random."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        me = state.me()
        self.guest_cta.visible = not me
        self.member_cta.visible = bool(me)
        if me:
            state.set_attr(self.band_link, "href", "#studio/new")
            self.dom_nodes["band_text"].textContent = "Write a song"
        self.own = []
        self.scene = random.choice(["rap", "poetry", "pop"])
        self.price_line.visible = False
        state.set_control_attr(self.try_box, "aria-label", "Put your own line in")
        state.control(self.try_box).setAttribute("maxlength", "120")
        self._draw_machine()
        window.setTimeout(self._price, 1500)
        self.dom_nodes["yt_cover"].addEventListener("click", self._play)
        self.dom_nodes["yt_cover_howto"].addEventListener("click", self._play_howto)
        d = state.call_quiet("shuffle", None, 6) or {"songs": []}
        self.live_panel.items = d["songs"]
        self.live_empty.visible = not d["songs"]

    def _price(self):
        self.price_line.visible = lifetime.gate_on()

    # ---- the machine
    def _draw_machine(self):
        for el, k in ((self.tab_rap, "rap"), (self.tab_poetry, "poetry"), (self.tab_pop, "pop")):
            el.classes["on"] = k == self.scene
            self.rig.classes["sc-" + k] = k == self.scene
        beat, bpm, words = EXAMPLES[self.scene]
        self.machine.hint = ("Your own lines. One pad per syllable, cables join the rhymes." if self.own else
                             "An example we made up. One pad per syllable, cables join the rhymes.")
        self.machine.draw([{"kind": "Stanza" if self.scene == "poetry" else "Verse", "text": "\n".join(self.own) or words}],
                          self.scene, beat, bpm, 1)

    def scene_click(self, event):
        self.scene = str(event.currentTarget.getAttribute("data-v"))
        window.YB.player.stop()
        self._draw_machine()

    @handle("add_button", "click")
    def add_button_click(self, **event_args):
        line = (self.try_box.text or "").strip()
        if not line:
            state.focus(self.try_box)
            return
        if len(self.own) >= OWN_MAX:
            state.toast("That's a verse. Keep writing it in the studio.")
            return
        self.own.append(line)
        self.try_box.text = ""
        self.try_box.placeholder = "And the next line"
        self.keep_button.visible = True
        self._draw_machine()
        self.machine.focus_line(len(self.own) - 1)
        state.focus(self.try_box)

    @handle("try_box", "pressed_enter")
    def try_box_pressed_enter(self, **event_args):
        self.add_button_click()

    @handle("keep_button", "click")
    def keep_button_click(self, **event_args):
        state.store_set("frontLines", "\n".join(self.own))
        router.go("studio", "new")

    def _play(self, event):
        """Swap the video's cover for YouTube's player (privacy-enhanced); nothing loads from YouTube before this click."""
        self.dom_nodes["yt_frame"].innerHTML = (
            '<iframe src="https://www.youtube-nocookie.com/embed/' + YT_VIDEO + '?autoplay=1&rel=0&playsinline=1" '
            'title="Yabanana video" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen '
            'referrerpolicy="strict-origin-when-cross-origin"></iframe>')


    def _play_howto(self, event):
        """Swap the how-to video's cover for YouTube's player (privacy-enhanced); nothing loads from YouTube before this click."""
        self.dom_nodes["yt_frame_howto"].innerHTML = (
            '<iframe src="https://www.youtube-nocookie.com/embed/' + YT_HOWTO + '?autoplay=1&rel=0&playsinline=1" '
            'title="Yabanana how-to video" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen '
            'referrerpolicy="strict-origin-when-cross-origin"></iframe>')