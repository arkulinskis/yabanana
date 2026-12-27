import json
import time

import anvil.js
import anvil.server
from anvil import *
from anvil.js import window

from ._anvil_designer import EditorTemplate
from ... import router, state, yb
from ...Items.SectionEditor import SectionEditor

BPL = [(0.5, "bpl_half"), (1, "bpl_one"), (2, "bpl_two")]
ASK_MAX = 140  # Songs.ASK_MAX on the server
FIELDS = ("title", "scene", "mood", "beat", "bpm", "bars_per_line", "ask", "lang")
SYNC_MS = 3000       # with a co-writer: how often the desk asks for their words
SYNC_SLOW_MS = 9000  # ... after five quiet minutes
RETRY_MS = 8000      # a save that didn't get through is tried again


class Editor(EditorTemplate):
    """#studio/<id>: the writer's desk. Title, scene, mood, beat (12, with preview), tempo, bars per line, the step
    lights, sections (Items/SectionEditor: kind + text + the flow strip), the helper panel (rhymes for the word at the
    cursor, similes, metaphors, themes, sparks; a bottom sheet on phones), the Flow map, Say it, autosave, Play, Perform, Share to the
    stage / Unpublish, More (lyric video, delete), "Ask your reviewers" (one question pinned on the song page). A draft started from the
    Weekly Bar Challenge shows the challenge's rule above the sections with live checks (YB.challengeHtml), and the
    flow strip aims at the rule's syllable count. Unsaved changes are saved when you leave the page.

    Nobody loses a line: every save sends the words this desk last got from the server (_base) next to the ones on the
    screen, the server merges by line (Merge.py), and what comes back is laid over anything typed meanwhile
    (YB.together.rebase). With a co-writer (Dialogs/Together) the desk also asks for news every few seconds. Until a save
    has gone through, the words are kept in this browser too (_keep_copy) and put back the next time the song opens."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.song_id = args[0] if args else ""
        self.song = {}
        self._dirty = self._saving = False
        self._save_t = self._preview_t = self._check_t = self._sync_t = self._machine_t = None
        self._guests: dict = {}
        self._written = []  # the sections with who wrote each line (`by`), as the server last had them
        self._base, self._meta = [], {}  # the words and settings as the server last had them
        self._shown = self._retrying = False
        self._gone = False  # removed from the song (or it was deleted) while the desk was open
        self._line = 0  # the line being written (which page the Verse machine shows)
        self._news_at = 0
        self._dlg = None  # the open Together dialog, kept up to date by _sync
        self.chal: dict = {}  # the Weekly Bar Challenge this draft was started for ({} = none)
        self._last = None  # the section editor the helper inserts into
        self._unsub = None
        self._unload = anvil.js.report_exceptions(self._before_unload)
        self._on_beat = anvil.js.report_exceptions(self._player_event)
        self.mood_box.items = [("None", "")] + [(m, m) for m in yb.MOODS]
        state.set_control_attr(self.mood_box, "aria-label", "Mood")
        state.set_control_attr(self.title_box, "aria-label", "Title")
        state.control(self.title_box).setAttribute("maxlength", "80")
        state.control(self.ask_box).setAttribute("maxlength", str(ASK_MAX))
        state.set_control_attr(self.ask_box, "aria-label", "Ask your reviewers (optional)")
        self.dom_nodes["bpm"].addEventListener("input", anvil.js.report_exceptions(self._bpm_input))
        self.dom_nodes["written_box"].addEventListener("toggle", anvil.js.report_exceptions(self._draw_written))
        self.dom_nodes["preview_box"].addEventListener("toggle", anvil.js.report_exceptions(self._preview_toggle))
        self.dom_nodes["flow_box"].addEventListener("toggle", anvil.js.report_exceptions(self._flow_toggle))
        self.sections_panel.add_event_handler("x-sec", self._section_event)
        r = anvil.server.call("get_draft", self.song_id)
        if not r.get("ok"):
            self.desk.visible, self.missing.visible = False, True
            self.missing_text.text = r.get("error") or "This song isn't yours."
            return
        self.desk.visible, self.missing.visible = True, False
        self.song = r["song"]
        self._flow_api = None
        self._set_language()
        self._written = self.song.get("sections") or []
        self.song["sections"] = [self._sec(x) for x in self.song.get("sections") or []] or [
            {"id": "s0", "kind": "Verse", "text": ""}]
        self.song["bpm"] = self.song.get("bpm") or yb.beat(self.song["beat"])["bpm"]
        router.set_title(self.song["title"])
        self.title_box.text = "" if self.song["title"] == "Untitled" else self.song["title"]
        rx = self.song.get("remix_of")
        self.remix_part.visible = bool(rx)
        if rx:
            self.remix_link.text = rx["title"]
            router.link(self.remix_link, "song", rx["id"])
            self.remix_by.text = "by " + rx["author"]["name"]
        self.mood_box.selected_value = self.song.get("mood") if self.song.get("mood") in yb.MOODS else ""
        self.ask_box.text = self.song.get("ask") or ""
        self._draw_ask()
        self.chal = dict(self.song.get("challenge") or {})
        self._draw_challenge()
        self.helper.scene = self.song["scene"]
        self.helper.redraw()
        self._base = [dict(x) for x in self.song["sections"]]
        self._meta = {k: self.song.get(k) for k in FIELDS}
        self.machine_part.visible = bool(state.store_get("machineOpen", window.innerWidth >= 720))  # phones: words first
        self._draw_machine_button()
        self._put_back()
        if state.store_get("previewOpen"):
            self.dom_nodes["preview_box"].setAttribute("open", "")
        if state.store_get("flowOpen"):
            self.dom_nodes["flow_box"].setAttribute("open", "")
        self._draw_status()
        self._draw_together()
        self._draw_ctl()
        self._draw_sections()
        if not yb.words_ready():
            yb.when_words(self._words_loaded)

    def _editors(self):
        """The section editors on the page, in order."""
        return [c for c in self.sections_panel.get_components() if isinstance(c, SectionEditor)]

    @staticmethod
    def _sec(x):
        return {"id": x.get("id") or "", "kind": x.get("kind") or "Verse", "text": x.get("text") or ""}

    def _index(self, sec_id):
        for i, x in enumerate(self.song["sections"]):
            if x["id"] == sec_id:
                return i
        return -1

    # ---------------------------------------------------------------- the song's language (rhymes, syllables, the flow map)
    def _set_language(self):
        """What the writer chose in the helper, else what the words look like."""
        window.YB.words.setLang(window.YB.words.langOf(self.song.get("lang") or "", "\n".join(yb.song_lines(self.song.get("sections")))))
        window.YB.flow.french(self.song["scene"])

    @handle("helper", "lang")
    def helper_lang(self, value, **event_args):
        self.song["lang"] = value
        self._recount()
        self._mark_dirty()

    def _recount(self):
        window.YB.flow.french(self.song["scene"])
        for ed in self._editors():
            ed.set_beat(self.song["beat"], self.song.get("bars_per_line") or 1)
        self.machine.recount()
        self._draw_preview()
        self._draw_machine()

    # ---- the Flow map: syllables per bar and where there is room to breathe (theme/assets/yb-flow.js)
    def _flow_toggle(self, event):
        state.store_set("flowOpen", bool(getattr(self.dom_nodes["flow_box"], "open")))
        self._draw_flow()

    def _draw_flow(self):
        if not getattr(self.dom_nodes["flow_box"], "open"):
            return
        if self._flow_api is None:
            self._flow_api = window.YB.flow.mount(self.dom_nodes["flow_map"], yb.to_js({}))
        s = self.song
        self._flow_api.set(yb.to_js({"lines": yb.song_lines(s["sections"]), "beat": s["beat"], "bpm": s["bpm"], "bpl": s.get("bars_per_line") or 1}))

    # ---------------------------------------------------------------- drawing
    def _words_loaded(self, error):
        if not error:
            for ed in self._editors():
                ed.set_beat(self.song["beat"], self.song.get("bars_per_line") or 1)
            self._draw_preview()
            self._draw_machine()
            self._draw_checks()

    # ---- the Verse machine (Components/Machine): the page's own words as pads, under the beat's controls
    def _draw_machine(self, *args):
        self._machine_t = None
        if self.machine_part.visible:
            s = self.song
            self.machine.draw(s["sections"], s["scene"], s["beat"], s["bpm"], s.get("bars_per_line") or 1, self._target())
            self.machine.focus_line(self._line)
        self._draw_flow()

    def _machine_soon(self, ms=350):
        if self._machine_t is not None:
            window.clearTimeout(self._machine_t)
        self._machine_t = window.setTimeout(self._draw_machine, ms)

    def _draw_machine_button(self):
        on = self.machine_part.visible
        self.machine_button.text = "Hide the machine" if on else "Show the machine"
        state.set_control_attr(self.machine_button, "aria-expanded", "true" if on else "false")
        self.play_button.visible = self.steps.visible = not on  # the machine has its own play button and step lights

    @handle("machine_button", "click")
    def machine_button_click(self, **event_args):
        self.machine_part.visible = not self.machine_part.visible
        state.store_set("machineOpen", self.machine_part.visible)
        self._draw_machine_button()
        self._draw_machine()

    @handle("machine", "pick")
    def machine_pick(self, word, **event_args):
        self.helper.set_word(word)

    # ---- the Weekly Bar Challenge (a draft started from #challenge: Challenges.draft_info on the server)
    def _target(self):
        """The challenge's syllables-per-line rule, if it has one: the flow strip aims at it instead of the beat's."""
        rule = (self.chal or {}).get("check") or {}
        return rule.get("syll")

    def _draw_challenge(self):
        c = self.chal
        self.chal_part.visible = bool(c)
        if not c:
            return
        self.chal_week.text = "%s challenge" % c["label"]
        self.chal_title.text = c["title"]
        self.chal_rule.text = c["rule"]
        router.link(self.chal_link, "challenge", c["week"])
        if c.get("status") == "open":
            self.chal_when.text = ("Share it to the stage before Sunday midnight UTC (%s) to enter. "
                                   "Entries are ranked by bananas." % yb.time_left(c["ends"]))
        else:
            self.chal_when.text = "This challenge has closed. You can still share the song; it just won't count."
        self._draw_checks()

    def _draw_checks(self, *args):
        self._check_t = None
        if not self.chal:
            return
        text = "\n".join(sec["text"] for sec in self.song["sections"])
        self.dom_nodes["chal_checks"].innerHTML = window.YB.challengeHtml(text, yb.to_js(self.chal.get("check") or {}),
                                                                          self.chal.get("lines") or 0, self.chal.get("flip") or "")

    def _draw_ask(self):
        n = len(self.ask_box.text or "")
        self.ask_hint.text = "Pinned above the reviews on your song page. %d/%d" % (n, ASK_MAX)

    def _draw_status(self):
        pub = self.song.get("status") == "published"
        self.on_stage.visible, self.draft_badge.visible = pub, not pub
        state.set_attr(self.on_stage, "href", router.href("song", self.song_id))
        self.publish_button.visible = self._owner()
        self.publish_button.text = "Unpublish" if pub else "Share to the stage"
        self.publish_button.role = ["btn", "ic-lock"] if pub else ["btn", "btn-primary", "ic-banana"]

    def _draw_ctl(self):
        s, b = self.song, yb.beat(self.song["beat"])
        for el, key in ((self.sc_rap, "rap"), (self.sc_poetry, "poetry"), (self.sc_pop, "pop")):
            el.classes["on"] = s["scene"] == key
        self.beat_button.text = b["name"] + " ▾"
        state.set_control_attr(self.beat_button, "aria-label", "Beat: %s. Pick another beat" % b["name"])
        self.dom_nodes["bpm"].value = str(s["bpm"])
        self.bpm_value.text = str(s["bpm"])
        bpl = s.get("bars_per_line") or 1
        for value, name in BPL:
            getattr(self, name).classes["on"] = bpl == value
        self.steps.beat = b["key"]
        self._draw_play()

    def _draw_play(self):
        p = window.YB.player
        on = bool(p.playing) and p.owner == "studio"
        self.play_button.role = ["btn", "btn-sm", "btn-icon", "ic-stop" if on else "ic-play"] + (["btn-primary"] if on else [])
        self.play_button.text = "Stop the beat" if on else "Play the beat"

    def _draw_sections(self):
        s = self.song
        n = len(s["sections"])
        self.sections_panel.items = [{"index": i, "count": n, "kind": sec["kind"], "text": sec["text"], "beat": s["beat"],
                                      "bpl": s.get("bars_per_line") or 1, "scene": s["scene"], "target": self._target(),
                                      "id": sec["id"]}
                                     for i, sec in enumerate(s["sections"])]
        self._last = None
        self._draw_preview()
        self._draw_machine()

    def _draw_preview(self, *args):
        self._preview_t = None
        if getattr(self.dom_nodes["preview_box"], "open"):
            self.preview.sections = [dict(x) for x in self.song["sections"]]

    def _preview_toggle(self, event):
        state.store_set("previewOpen", bool(getattr(self.dom_nodes["preview_box"], "open")))
        self._draw_preview()

    # ---------------------------------------------------------------- saving
    def _payload(self):
        """The words, and only the settings that changed here (a co-writer may be changing the others)."""
        out = {k: self.song.get(k) for k in FIELDS if self.song.get(k) != self._meta.get(k)}
        out["sections"] = [dict(x) for x in self.song["sections"]]
        return out

    def _status(self, text, icon, dirty):
        self.save_text.text = text
        for name in ("check", "edit", "refresh", "info"):
            self.save_icon.classes["ic-" + name] = name == icon
        self.save_box.classes["dirty"] = dirty

    def _mark_dirty(self, wait=1400):
        self._dirty = True
        self._status("Unsaved changes", "edit", True)
        self._keep_copy()
        if self._gone:
            return
        if self._save_t is not None:
            window.clearTimeout(self._save_t)
        self._save_t = window.setTimeout(self._autosave, wait)

    def _autosave(self):
        self._save_t = None
        if self._saving:  # a save or a sync is on its way: right after it
            self._save_t = window.setTimeout(self._autosave, 300)
            return
        self.save(quiet=True)

    def save(self, quiet=False):
        """Save now if anything changed. True when everything is saved."""
        if self._save_t is not None:
            window.clearTimeout(self._save_t)
            self._save_t = None
        waited = 0
        while self._saving and waited < 200:
            time.sleep(0.05)
            waited += 1
        if not self._dirty or self._gone:
            return not self._dirty
        if self._saving:
            return False
        self._saving, self._dirty = True, False
        self._status("Saving…", "refresh", False)
        sent = self._payload()
        again = False
        try:
            r = anvil.server.call_s("save_song", self.song_id, sent, [dict(x) for x in self._base])
        except anvil.server.AppOfflineError:
            again = True
            r = {"ok": False, "error": "You seem to be offline. Your words are kept in this browser, and we'll keep trying."}
        except Exception as e:  # never stay stuck on "Saving": say it, keep the words, try again
            print("save_song failed: %r" % e)
            again = True
            r = {"ok": False, "error": "That didn't save. Your words are kept in this browser, and we'll keep trying."}
        self._saving = False
        if not r.get("ok"):
            self._dirty = True
            self._keep_copy()
            self._status("Not saved, trying again" if again else "Not saved", "info", True)
            if not (quiet and again and self._retrying):
                state.toast(r.get("error") or "That didn't save.", "error")
            self._retrying = again
            if again and self._save_t is None and self._shown:
                self._save_t = window.setTimeout(self._autosave, RETRY_MS)
            return False
        self._retrying = False
        self._catch_up(r["desk"], sent)
        if r.get("beat_locked"):
            state.toast("Your words are saved. The beat %s comes with lifetime access, so the song keeps the beat it had." % yb.beat(sent.get("beat") or "")["name"])
        if r.get("clashes"):
            state.toast("You both changed the same line, so both versions are in the song. Keep the one you like.")
        if self._dirty:
            self._mark_dirty()
        else:
            self._drop_copy()
            self._status("Saved", "check", False)
        return True

    def _catch_up(self, desk, sent=None):
        """Lay the server's words over the screen, keeping whatever was typed since `sent` (None: since _base)."""
        base = sent["sections"] if sent else self._base
        r = json.loads(str(window.YB.together.rebase(json.dumps(base), json.dumps(self.song["sections"]),
                                                     json.dumps(desk["sections"]))))
        self._base = [self._sec(x) for x in desk["sections"]]
        self._written = desk["sections"]
        self._draw_written()
        self.song["rev"] = desk.get("rev") or 0
        redraw = False
        for k in FIELDS:
            was = sent.get(k, self._meta.get(k)) if sent else self._meta.get(k)
            if self.song.get(k) == was and desk.get(k) != was:
                self.song[k] = desk.get(k)
                redraw = True
            self._meta[k] = desk.get(k)
        if desk.get("status") and desk["status"] != self.song.get("status"):
            self.song["status"] = desk["status"]
            self._draw_status()
        if redraw:
            self._show_fields()
        if not r["same"]:
            self.song["sections"] = r["sections"]
            if r["moved"]:
                self._redraw_in_place()
            else:
                for ed, x in zip(self._editors(), r["sections"]):
                    ed.show_text(x["text"], x["kind"])
                self._draw_preview()
                self._machine_soon()
            self._draw_checks()
        clean = window.YB.together.clean
        now_ = [(x["id"], x["kind"], str(clean(x["text"]))) for x in self.song["sections"]]
        if now_ != [(x["id"], x["kind"], str(clean(x["text"]))) for x in self._base]:
            self._dirty = True

    def _show_fields(self):
        """Settings that changed somewhere else, on this desk's controls."""
        s = self.song
        self.title_box.text = "" if s["title"] == "Untitled" else s["title"]
        router.set_title(s["title"])
        self.mood_box.selected_value = s.get("mood") if s.get("mood") in yb.MOODS else ""
        self.ask_box.text = s.get("ask") or ""
        self._draw_ask()
        self.helper.scene = s["scene"]
        self._set_language()
        self.helper.redraw()
        self._draw_ctl()
        for ed in self._editors():
            ed.set_beat(s["beat"], s.get("bars_per_line") or 1)
        self._machine_soon()

    def _redraw_in_place(self):
        """Redraw the sections without taking the cursor away from someone who is typing."""
        el = window.document.activeElement
        ed = next((x for x in self._editors() if state.control(x.text_box) == el), None)
        place = str(window.YB.together.place(el)) if ed is not None else None
        at = ed.item["id"] if ed is not None else None
        self._draw_sections()
        if at is not None:
            for x in self._editors():
                if x.item["id"] == at:
                    self._last = x
                    window.YB.together.restore(state.control(x.text_box), place)

    # ---- the copy in this browser, for as long as something isn't saved
    def _copy_key(self):
        return "unsaved:%s:%s" % ((state.me() or {}).get("id"), self.song_id)

    def _keep_copy(self):
        state.store_set(self._copy_key(), json.dumps({"base": self._base, "sections": self.song["sections"]}))

    def _drop_copy(self):
        state.store_set(self._copy_key(), None)

    def _put_back(self):
        """Words a closed tab or a dead battery left behind: merged into the song as it is now."""
        raw = state.store_get(self._copy_key())
        if not raw:
            return
        try:
            c = json.loads(str(raw))
            r = json.loads(str(window.YB.together.rebase(json.dumps(c["base"]), json.dumps(c["sections"]), json.dumps(self.song["sections"]))))
        except Exception as e:
            print("unreadable browser copy: %r" % e)
            self._drop_copy()
            return
        clean = window.YB.together.clean
        if [str(clean(x["text"])) for x in r["sections"]] == [str(clean(x["text"])) for x in self.song["sections"]]:
            self._drop_copy()
            return
        self.song["sections"] = r["sections"]
        state.toast("Some words weren't saved last time. They're back in the song.", "ok")
        self._mark_dirty()

    # ---------------------------------------------------------------- writing together
    def _owner(self):
        t = self.song.get("together") or {}
        return bool(t.get("owner")) or not t.get("ready")

    def _draw_together(self):
        t = self.song.get("together") or {}
        self.together_button.visible = bool(t.get("ready"))
        self.drafts_button.visible = bool(t.get("ready"))
        others = [p for p in t.get("people") or [] if not p.get("me")]
        self.together_button.text = "Write together" if not others else "Writing with %s" % (
            others[0]["name"].split(" ")[0] if len(others) == 1 else "%d others" % len(others))
        waiting = self.song.get("friend") or 0
        if waiting:
            self.together_button.text = "A friend wrote back" if waiting == 1 else "%d friends wrote back" % waiting
        self.together_button.role = ["btn", "ic-users"] + (["btn-primary"] if waiting else [])
        here = [p for p in others if p.get("here")]
        self.here_part.visible = bool(others)
        if others:
            if here:
                self.here_text.text = " · ".join("%s is here%s" % (p["name"].split(" ")[0], ", in the " + p["place"].lower() if p.get("place") else "") for p in here)
            else:
                self.here_text.text = "%s isn't here right now. Your lines will be waiting." % others[0]["name"].split(" ")[0]
            self.here_part.classes["on"] = bool(here)
        self._draw_written()
        if self._dlg is not None:
            self._dlg.show_info(t)

    def _draw_written(self, *args):
        """Who wrote each line, from the saved words: there as soon as a second writer is, drawn while it's open."""
        people = (self.song.get("together") or {}).get("people") or []
        ids = {i for x in self._written for b in x.get("by") or [] for i in b.split("+")}
        self.written_part.visible = bool(people) and bool(len(people) > 1 or ids - {"", next((p["id"] for p in people if p["owner"]), "")})
        for i in ids:
            if i.startswith("guest:"):  # lines from "Verse for a friend"
                self._guests[i] = i[6:] + " (a friend)" if i[6:] else "A friend"
        if not self.written_part.visible or not getattr(self.dom_nodes["written_box"], "open"):
            return
        owner = next((p["id"] for p in people if p["owner"]), "")
        names = {p["id"]: "You" if p.get("me") else p["name"] for p in people}
        names["src"] = "The original song"
        names.update(self._guests)
        colour = {p["id"]: 1 + i % 4 for i, p in enumerate(people)}
        rows, last = [], None
        for x in self._written:
            lines = x["text"].split("\n")
            by = (list(x.get("by") or []) + [""] * len(lines))[:len(lines)]
            for text, b in zip(lines, by):
                if text.strip():
                    who = [i or owner for i in b.split("+")]
                    label = " & ".join(names.get(i, "A former writer") for i in who)
                    rows.append({"names": label, "text": text, "n": colour.get(who[0], 0) if len(who) == 1 else 0,
                                 "first": label != last})
                    last = label
        if rows != self.written_panel.items:
            self.written_panel.items = rows

    def _sync_soon(self, ms=None):
        if self._sync_t is not None:
            window.clearTimeout(self._sync_t)
            self._sync_t = None
        t = self.song.get("together") or {}
        if not self._shown or self._gone or not t.get("ready"):
            return
        if len(t.get("people") or []) < 2 and not t.get("code"):
            return  # nobody else, and nobody on the way
        slow = window.Date.now() - self._news_at > 300000
        self._sync_t = window.setTimeout(self._sync, ms or (SYNC_SLOW_MS if slow else SYNC_MS))

    def _place(self):
        ed = self._last
        i = self._index(ed.item["id"]) if ed is not None and ed in self._editors() else -1
        return self.song["sections"][i]["kind"] if i >= 0 else ""

    def _sync(self):
        self._sync_t = None
        if self._saving or window.document.hidden:
            self._sync_soon()
            return
        self._saving = True
        try:
            r = anvil.server.call_s("together_sync", self.song_id, self.song.get("rev") or 0, self._place())
        except Exception as e:  # offline, or the server is restarting: ask again later
            print("sync failed: %r" % e)
            r = None
        self._saving = False
        if not self._shown:
            return
        if r and r.get("gone"):
            self._gone = True
            self._status("Closed", "info", True)
            state.toast(r["error"], "error")
            return
        if r and r.get("ok"):
            self.song["together"] = r["together"]
            if r.get("desk"):
                self._news_at = window.Date.now()
                self._catch_up(r["desk"])
                if self._dirty:
                    self._mark_dirty()
            self._draw_together()
        self._sync_soon()

    @handle("together_button", "click")
    def together_button_click(self, **event_args):
        from ...Dialogs.Together import Together
        if self._owner():
            self.save(quiet=True)  # a friend can only be sent lines that are saved
        self._dlg = Together(self.song_id, self.song.get("together") or {}, self._together_changed, yb.song_lines(self.song["sections"]), self._friend_lines)
        left = alert(self._dlg, buttons=[], large=True, role="app-dialog")
        self._dlg = None
        if left == "left":
            self._gone, self._dirty = True, False
            self._drop_copy()
            router.go("studio")

    def _friend_lines(self, desk, waiting):
        """A friend's lines went into the song (Dialogs/Together)."""
        self.song["friend"] = waiting
        self._catch_up(desk)
        self._draw_together()
        self._recount()

    def _together_changed(self, info):
        self.song["together"] = info
        self._news_at = window.Date.now()
        self._draw_together()
        self._sync_soon(1500)

    # ---------------------------------------------------------------- drafts and takes
    @handle("drafts_button", "click")
    def drafts_button_click(self, **event_args):
        if not self.save():
            return
        from ...Dialogs.Drafts import Drafts
        desk = alert(Drafts(self.song_id), buttons=[], large=True, role="app-dialog")
        if desk:
            self._catch_up(desk)
            self._draw_sections()
            state.toast("That draft is back. Today's words are kept as a draft too.", "ok")

    @handle("record_button", "click")
    def record_button_click(self, **event_args):
        if not yb.song_lines(self.song["sections"]):
            state.toast("Write a line first, then record it over the beat.")
            return
        yb.stop_beat()
        from ...Dialogs.Takes import Takes
        r = alert(Takes(dict(self.song)), buttons=[], large=True, role="app-dialog")
        if r:
            self._video(r["video"])

    def _video(self, take=None):
        if not yb.song_lines(self.song["sections"]):
            state.toast("Write a line first, then make a video of it.")
            return
        yb.stop_beat()
        from ...Dialogs.LyricVideo import LyricVideo
        me = state.me() or {}
        alert(LyricVideo(dict(self.song), me.get("name") if me.get("named") else "", take), buttons=[], large=True, role="app-dialog")

    # ---------------------------------------------------------------- say it
    @handle("say_button", "click")
    def say_button_click(self, **event_args):
        from ...Dialogs.SayIt import SayIt
        r = alert(SayIt(dict(self.song), str(window.YB.words.lang)), buttons=[], large=True, role="app-dialog")
        if not r:
            return
        secs = self.song["sections"]
        if len(secs) == 1 and not secs[0]["text"].strip():
            secs[0]["text"] = r["text"]
        else:
            secs.append({"id": self._new_id(), "kind": "Stanza" if self.song["scene"] == "poetry" else "Verse", "text": r["text"]})
        if r["lang"] != self.song.get("lang") and r["lang"] != str(window.YB.words.lang):
            self.song["lang"] = r["lang"]
            self._set_language()
            self.helper.redraw()
        self._draw_sections()
        self._mark_dirty()
        eds = self._editors()
        if eds:
            self._last = eds[-1]
        state.toast("In the song. Fix what we misheard.", "ok")

    def _before_unload(self, event):
        if self._dirty or self._saving:
            event.preventDefault()
            event.returnValue = ""

    @handle("", "show")
    def form_show(self, **event_args):
        window.addEventListener("beforeunload", self._unload)
        if self._unsub is None:
            self._unsub = window.YB.player.on(self._on_beat)
        if self.song:
            self._shown = True
            self._news_at = window.Date.now()
            self._draw_machine()
            self._sync_soon()

    @handle("", "hide")
    def form_hide(self, **event_args):
        window.removeEventListener("beforeunload", self._unload)
        if self._unsub is not None:
            self._unsub()
            self._unsub = None
        self._shown = False
        for t in (self._sync_t, self._save_t, self._machine_t):
            if t is not None:
                window.clearTimeout(t)
        self._sync_t = self._save_t = self._machine_t = None
        if self._dirty and self.song and not self._gone:
            try:
                r = anvil.server.call_s("save_song", self.song_id, self._payload(), self._base)
                if r.get("ok"):
                    self._dirty = False
                    self._drop_copy()
                else:
                    state.toast("%s Your last words are kept in this browser: open the song again." % (r.get("error") or ""), "error")
            except Exception as e:  # the browser copy brings the words back
                print("couldn't save on leaving: %r" % e)

    def _player_event(self, ev):
        if ev.type == "state":
            self._draw_play()

    # ---------------------------------------------------------------- the top controls
    @handle("title_box", "change")
    def title_box_change(self, **event_args):
        self.song["title"] = (self.title_box.text or "").strip() or "Untitled"
        self._mark_dirty()

    def scene_click(self, event):
        old = self.song["scene"]
        self.song["scene"] = str(event.currentTarget.getAttribute("data-v"))
        beats = (self.chal or {}).get("beats") or {}
        if beats and self.song["beat"] == beats.get(old) and beats.get(self.song["scene"]) not in (None, self.song["beat"]):
            # a challenge entry follows the scene to that scene's challenge beat
            b = yb.beat(beats[self.song["scene"]])
            self.song["beat"], self.song["bpm"], self.song["bars_per_line"] = b["key"], b["bpm"], b.get("lines") or 1
            state.toast("The challenge's %s beat: %s." % (yb.scene_name(self.song["scene"]).lower(), b["name"]))
        self.helper.scene = self.song["scene"]
        self._draw_ctl()
        self._draw_sections()
        self._mark_dirty()

    @handle("ask_box", "change")
    def ask_box_change(self, **event_args):
        self.song["ask"] = (self.ask_box.text or "").strip()[:ASK_MAX]
        self._draw_ask()
        self._mark_dirty()

    @handle("mood_box", "change")
    def mood_box_change(self, **event_args):
        self.song["mood"] = self.mood_box.selected_value or ""
        self._mark_dirty()

    def _beat_changed(self):
        self._draw_ctl()
        self._machine_soon(60)
        for ed in self._editors():
            ed.set_beat(self.song["beat"], self.song.get("bars_per_line") or 1)
        self._mark_dirty()

    @handle("beat_button", "click")
    def beat_button_click(self, **event_args):
        from ...Dialogs.BeatPicker import BeatPicker
        key = alert(BeatPicker(current=self.song["beat"]), buttons=[], large=True, role="app-dialog")
        if not key:
            return
        b = yb.beat(key)
        self.song["beat"], self.song["bpm"], self.song["bars_per_line"] = b["key"], b["bpm"], b.get("lines") or 1
        self._beat_changed()
        state.toast("%s it is. Aim for %s syllables per line." % (b["name"], yb.target_text(b)))

    @handle("play_button", "click")
    def play_button_click(self, **event_args):
        window.YB.player.toggle(self.song["beat"], yb.to_js({"bpm": self.song["bpm"], "owner": "studio"}))
        self._draw_play()

    def _bpm_input(self, event):
        self.song["bpm"] = int(self.dom_nodes["bpm"].value)
        self.bpm_value.text = str(self.song["bpm"])
        p = window.YB.player
        if p.playing and p.owner == "studio":
            p.setBpm(self.song["bpm"])
        self._machine_soon()
        self._mark_dirty()

    def bpl_click(self, event):
        v = float(event.currentTarget.getAttribute("data-v"))
        self.song["bars_per_line"] = int(v) if v >= 1 else v
        self._beat_changed()

    # ---------------------------------------------------------------- sections
    def _section_event(self, action, sec, value=None, editor=None, **event_args):
        secs = self.song["sections"]
        index = self._index(sec)
        if index < 0:  # a co-writer removed it a moment ago
            return
        if action == "focus":
            self._last = editor
        elif action == "caret":
            self.helper.set_word(value)
        elif action == "line":  # the cursor moved to another line: the machine turns to it
            self._line = sum(len([x for x in y["text"].split("\n") if x.strip()]) for y in secs[:index]) + int(value or 0)
            if self._machine_t is None:
                self.machine.focus_line(self._line)
        elif action == "text":
            secs[index]["text"] = value or ""
            self._mark_dirty()
            self._machine_soon()
            if self._preview_t is not None:
                window.clearTimeout(self._preview_t)
            self._preview_t = window.setTimeout(self._draw_preview, 220)
            if self.chal:
                if self._check_t is not None:
                    window.clearTimeout(self._check_t)
                self._check_t = window.setTimeout(self._draw_checks, 260)
        elif action == "kind":
            secs[index]["kind"] = value
            self._mark_dirty()
            self._draw_preview()
            self._machine_soon()
        elif action == "move":
            j = index + value
            if 0 <= j < len(secs):
                secs[index], secs[j] = secs[j], secs[index]
                self._draw_sections()
                self._mark_dirty()
        elif action == "dup":
            secs.insert(index + 1, {"id": self._new_id(), "kind": secs[index]["kind"], "text": secs[index]["text"]})
            self._draw_sections()
            self._mark_dirty()
            state.toast("Section repeated: handy for choruses.")
        elif action == "del":
            if secs[index]["text"].strip() and not confirm(
                    "Delete this %s?" % secs[index]["kind"].lower(), buttons=[("Cancel", False), ("Delete", True)],
                    role="app-dialog"):
                return
            index = self._index(sec)  # the song may have moved on while the question was open
            if index < 0:
                return
            secs = self.song["sections"]
            secs.pop(index)
            if not secs:
                secs.append({"id": self._new_id(), "kind": "Verse", "text": ""})
            self._draw_sections()
            self._mark_dirty()

    @staticmethod
    def _new_id():
        return str(window.YB.together.id())

    def _add(self, kind):
        self.song["sections"].append({"id": self._new_id(), "kind": kind, "text": ""})
        self._draw_sections()
        self._mark_dirty()
        eds = self._editors()
        if eds:
            eds[-1].focus_text()
            self._last = eds[-1]

    @handle("add_verse", "click")
    def add_verse_click(self, **event_args):
        self._add("Verse")

    @handle("add_chorus", "click")
    def add_chorus_click(self, **event_args):
        self._add("Chorus")

    @handle("add_hook", "click")
    def add_hook_click(self, **event_args):
        self._add("Hook")

    @handle("add_bridge", "click")
    def add_bridge_click(self, **event_args):
        self._add("Bridge")

    @handle("add_stanza", "click")
    def add_stanza_click(self, **event_args):
        self._add("Stanza")

    # ---------------------------------------------------------------- the helper panel
    @handle("helper", "insert")
    def helper_insert(self, text, **event_args):
        eds = self._editors()
        target = self._last if self._last in eds else (eds[-1] if eds else None)
        if target is None:
            return
        added = target.insert(text)
        self._last = target
        state.toast('Added "%s"' % added)

    @handle("help_open", "click")
    def help_open_click(self, **event_args):
        self.help_wrap.classes["open"] = True

    @handle("help_close", "click")
    def help_close_click(self, **event_args):
        self.help_wrap.classes["open"] = False

    # ---------------------------------------------------------------- the bar's buttons
    @handle("perform_button", "click")
    def perform_button_click(self, **event_args):
        self.save()
        yb.perform(dict(self.song, author=state.me()))

    @handle("publish_button", "click")
    def publish_button_click(self, **event_args):
        flag = self.song.get("status") != "published"
        self.publish_button.enabled = False
        try:
            if not self.save():
                return
            r = state.call("set_published", self.song_id, flag)
        finally:
            self.publish_button.enabled = True
        if not r:
            return
        self.song["status"] = r["status"]
        self._draw_status()
        if flag:
            yb.confetti(self.publish_button, 30, None, 10)
            if self.chal and self.chal.get("status") == "open":
                state.toast("It's on the stage and in the %s challenge!" % self.chal["label"], "ok")
            else:
                state.toast("It's on the stage! 🍌", "ok")
        else:
            state.toast("Back to drafts. Only you can see it now.")

    @handle("more_button", "click")
    def more_button_click(self, **event_args):
        from ...Dialogs.SongMore import SongMore
        what = alert(SongMore(self._owner()), buttons=[], role="app-dialog")
        if what == "video":
            self._video()
        elif what == "delete":
            self._delete()

    def _delete(self):
        if confirm("It leaves the Stage and goes to the bin in your notebook. You can bring it back for 30 days.",
                   title='Delete "%s"?' % self.song["title"], buttons=[("Cancel", False), ("Delete", True)], role="app-dialog"):
            self.save()
            if state.call("trash_song", self.song_id) is not None:
                self._gone, self._dirty = True, False
                self._drop_copy()
                state.toast("In the bin. You have 30 days to change your mind.")
                router.go("studio")
