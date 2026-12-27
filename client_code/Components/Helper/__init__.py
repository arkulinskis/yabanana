from anvil import *
import anvil.js
from anvil.js import window

from ._anvil_designer import HelperTemplate


class Helper(HelperTemplate):
    """The writing helpers panel. It's a JavaScript engine (it searches a 24,000-word dictionary on every keystroke
    and redraws a hundred suggestion chips), so this component only mounts it and passes clicks on as "insert"."""

    def __init__(self, **properties):
        self._scene, self._api = "", None
        super().__init__(**properties)
        self._mount(None)

    def _mount(self, skip):
        host = anvil.js.get_dom_node(self)
        if skip:  # a second mount: on an element of its own, or every click would count twice
            host.className = "yb-help-host"
            host.innerHTML = "<div></div>"
            host = host.firstElementChild
        self._api = window.YB.mountHelper(host, self._scene, self._insert, self._lang, skip)

    def lock(self, packed):
        """In a workshop room: the room's language stays, and words its filter holds back are not suggested."""
        self._mount(window.YB.room.skip(packed or ""))

    def redraw(self):
        """After the language was changed from outside."""
        if self._api is not None:
            self._api.redraw()

    def _lang(self, value):
        self.raise_event("lang", value=str(value))

    def _insert(self, text):
        self.raise_event("insert", text=str(text))

    def set_word(self, word):
        """Rhymes for the word at the writer's cursor (the Rhymes tab only)."""
        if self._api is not None:
            self._api.setWord(word or "")

    def show(self, tab, word=None):
        if self._api is not None:
            self._api.show(tab, word)

    @property
    def scene(self):
        return self._scene

    @scene.setter
    def scene(self, value):
        self._scene = value or ""
        if self._api is not None:
            self._api.setScene(self._scene)
