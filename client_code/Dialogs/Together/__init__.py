import json

import anvil.server
from anvil import *

from ._anvil_designer import TogetherTemplate
from ... import lifetime, router, state, yb


class Together(TogetherTemplate):
    """Studio → Write together: who is in, the invite link (server: Together.py), who wrote how many lines, leaving and
    removing. `changed(info)` tells the editor about a change made here; the editor calls show_info() with news it gets
    while this is open. Closes with "left" when a co-writer leaves."""

    def __init__(self, song_id, info, changed, lines=None, desk=None, **properties):
        super().__init__(**properties)
        self.song_id, self._changed, self._seen, self._sure = song_id, changed, None, False
        state.control(self.url_box).setAttribute("readonly", "")
        state.set_control_attr(self.url_box, "aria-label", "Invite link")
        self.people_panel.add_event_handler("x-remove", self._remove)
        self.lines, self._desk, self.bars, self._from = lines or [], desk, 4, 0
        self.friend_panel.add_event_handler("x-do", self._friend_do)
        self.pick_panel.add_event_handler("x-pick", self._pick)
        self.friend_part.visible = self.pick_part.visible = False
        if info.get("owner"):
            self._friends(anvil.server.call_s("friend_list", song_id))
        self.show_info(info)

    # ---------------------------------------------------------------- verse for a friend (server: Friend.py)
    def _friends(self, r):
        self.friend_msg.visible = False
        if not r.get("ok"):
            self.friend_msg.text, self.friend_msg.visible = r.get("error") or "That didn't work.", True
            return False
        self.friend_part.visible = bool(r["ready"])
        self.friend_panel.items = r["verses"]
        self.bars = r.get("bars") or 4
        if r.get("desk") and self._desk is not None:
            self._desk(r["desk"], len([v for v in r["verses"] if v["status"] == "answered"]))
        return True

    def _friend_do(self, action, verse, **event_args):
        if action == "close":
            self._friends(anvil.server.call("friend_close", verse))
        elif self._friends(anvil.server.call("friend_decide", verse, action == "yes")):
            state.toast("The lines are at the end of your song." if action == "yes" else "Not used. Their words are erased.", "ok")

    def _pick(self, index, **event_args):
        self._from = max(0, min(index, len(self.lines) - self.bars))
        self._draw_pick()

    def _draw_pick(self):
        n = min(self.bars, len(self.lines))
        self.pick_label.text = "These %s go out. Tap another line to start there." % state.plural(n, "line")
        self.pick_panel.items = [{"i": i, "text": x, "on": self._from <= i < self._from + n} for i, x in enumerate(self.lines)]

    @handle("friend_button", "click")
    def friend_button_click(self, **event_args):
        if not self.lines:
            self.friend_msg.text, self.friend_msg.visible = "Write a few lines first.", True
            return
        if not self.pick_part.visible:
            self._from = max(0, len(self.lines) - self.bars)
            self._draw_pick()
            self.pick_part.visible, self.friend_button.text = True, "Make the link"
            return
        self.friend_button.enabled = False
        try:
            done = self._friends(anvil.server.call("friend_send", self.song_id, self.lines[self._from:self._from + self.bars]))
        finally:
            self.friend_button.enabled = True
        if done:
            self.pick_part.visible, self.friend_button.text = False, "Send bars to a friend"
            state.toast("The link is ready. Copy it and send it to one friend.", "ok")

    def show_info(self, info):
        key = json.dumps(info, sort_keys=True)
        if key == self._seen:
            return
        self._seen, self.info = key, info
        owner = bool(info.get("owner"))
        people = info.get("people") or []
        self.people_panel.items = [dict(p, can_remove=owner and not p["owner"]) for p in people]
        code = info.get("code") or ""
        self.invite_part.visible = owner
        self.link_part.visible = bool(code)
        self.url_box.text = yb.page_url(router.href("join", code)) if code else ""
        self.invite_button.visible = not code and not info.get("full")
        n = info.get("seats") or 1
        self.seats_label.text = "Room for %s on this song, %d in." % (state.plural(n, "co-writer"), info.get("used") or 0)
        self.more_button.visible = bool(info.get("full") and info.get("more")) and lifetime.gate_on()
        rows = info.get("credits") or []
        top = max([r["lines"] for r in rows] or [1])
        self.credits_part.visible = len(people) > 1 or len(rows) > 1
        self.credits_panel.items = [dict(r, share=r["lines"] / top) for r in rows]
        self.leave_button.visible = not owner

    def _call(self, fn, *args):
        self.msg.visible = False
        try:
            r = anvil.server.call(fn, *args)
        except anvil.server.AppOfflineError:
            r = {"ok": False, "error": "You seem to be offline. Try again in a moment."}
        if not r.get("ok"):
            self.msg.text, self.msg.visible = str(r.get("error") or "That didn't work."), True
            return None
        if r.get("together"):
            self._changed(r["together"])
            self.show_info(r["together"])
        return r

    @handle("invite_button", "click")
    def invite_button_click(self, **event_args):
        self._call("together_invite", self.song_id)

    @handle("close_link_button", "click")
    def close_link_button_click(self, **event_args):
        if self._call("together_invite", self.song_id, False):
            state.toast("The link doesn't work any more.")

    @handle("copy_button", "click")
    def copy_button_click(self, **event_args):
        if yb.copy_text(self.url_box.text):
            state.toast("Link copied. Send it to your co-writer.", "ok")
        else:
            box = state.control(self.url_box)
            box.focus()
            box.select()
            state.toast("Copy the selected link (Ctrl+C, or press and hold on a phone).")

    @handle("more_button", "click")
    def more_button_click(self, **event_args):
        lifetime.offer("Room for 3 co-writers")

    def _remove(self, user_id, **event_args):
        self._call("together_leave", self.song_id, user_id)

    @handle("leave_button", "click")
    def leave_button_click(self, **event_args):
        if not self._sure:
            self._sure = True
            self.leave_button.text = "Really leave? Your lines stay in the song"
            return
        if self._call("together_leave", self.song_id):
            self.raise_event("x-close-alert", value="left")

    @handle("done_button", "click")
    def done_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)
