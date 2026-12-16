"""Instant commands: common requests that run locally in milliseconds, with no model call."""
from __future__ import annotations

import re

_APPS = {
    "notepad": "notepad", "calculator": "calc", "paint": "mspaint", "file explorer": "explorer",
    "explorer": "explorer", "outlook": "outlook", "word": "winword", "excel": "excel",
    "edge": "msedge", "chrome": "chrome", "teams": "ms-teams:", "settings": "ms-settings:",
}


def parse(text: str) -> list[tuple[str, dict]] | None:
    """Return a list of (member, input) actions, ("open", {...}), or None if the model is needed."""
    t = text.strip().lower().rstrip(".!?")
    t = re.sub(r"^(please|skyfall|hey skyfall)[, ]+", "", t)
    m = re.fullmatch(r"scroll (up|down|left|right)(?: (?:a )?(little|lot|more))?", t)
    if m:
        amount = {"little": 2, "lot": 10, "more": 5}.get(m.group(2) or "", 5)
        return [("scroll", {"scroll_direction": m.group(1), "scroll_amount": amount})]
    m = re.fullmatch(r"(?:press|hit) ([a-z0-9+ ]+)", t)
    if m:
        combo = m.group(1).replace(" plus ", "+").replace(" ", "+")
        combo = {"enter": "Return", "escape": "Escape"}.get(combo, combo)
        return [("key", {"text": combo})]
    m = re.fullmatch(r"type (.+)", text.strip(), re.I)
    if m:
        return [("type", {"text": m.group(1)})]
    if t in ("next tab", "switch tab"):
        return [("key", {"text": "ctrl+Tab"})]
    if t in ("previous tab", "last tab"):
        return [("key", {"text": "ctrl+shift+Tab"})]
    if t in ("new tab",):
        return [("key", {"text": "ctrl+t"})]
    if t in ("close tab",):
        return [("key", {"text": "ctrl+w"})]
    if t in ("zoom in",):
        return [("key", {"text": "ctrl+plus"})]
    if t in ("zoom out",):
        return [("key", {"text": "ctrl+minus"})]
    if t in ("go back", "back"):
        return [("key", {"text": "alt+Left"})]
    if t in ("copy", "copy that"):
        return [("key", {"text": "ctrl+c"})]
    if t in ("paste", "paste it"):
        return [("key", {"text": "ctrl+v"})]
    if t in ("undo", "undo that"):
        return [("key", {"text": "ctrl+z"})]
    if t in ("show desktop",):
        return [("key", {"text": "super+d"})]
    m = re.fullmatch(r"(?:open|launch|start) (.+)", t)
    if m and m.group(1) in _APPS:
        return [("open", {"target": _APPS[m.group(1)]})]
    return None
