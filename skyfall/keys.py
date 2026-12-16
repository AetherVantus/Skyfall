"""Translate Claude's key names (xdotool-style, e.g. "ctrl+s", "Return", "super") to pyautogui names."""
from __future__ import annotations

_ALIASES = {
    "return": "enter", "enter": "enter", "kp_enter": "enter",
    "escape": "esc", "esc": "esc",
    "backspace": "backspace", "back_space": "backspace",
    "delete": "delete", "del": "delete",
    "tab": "tab", "space": "space",
    "ctrl": "ctrl", "control": "ctrl", "control_l": "ctrl", "control_r": "ctrlright",
    "alt": "alt", "alt_l": "alt", "alt_r": "altright", "option": "alt",
    "shift": "shift", "shift_l": "shift", "shift_r": "shiftright",
    "super": "win", "super_l": "win", "win": "win", "windows": "win", "meta": "win", "cmd": "win", "command": "win",
    "up": "up", "down": "down", "left": "left", "right": "right",
    "page_up": "pageup", "pageup": "pageup", "prior": "pageup",
    "page_down": "pagedown", "pagedown": "pagedown", "next": "pagedown",
    "home": "home", "end": "end", "insert": "insert",
    "caps_lock": "capslock", "capslock": "capslock",
    "print": "printscreen", "printscreen": "printscreen",
    "menu": "apps", "minus": "-", "plus": "+", "equal": "=", "comma": ",", "period": ".",
    "slash": "/", "backslash": "\\", "semicolon": ";", "apostrophe": "'", "grave": "`",
    "bracketleft": "[", "bracketright": "]",
}


def key_name(name: str) -> str:
    n = name.strip()
    low = n.lower()
    if low in _ALIASES:
        return _ALIASES[low]
    if low.startswith("f") and low[1:].isdigit():
        return low
    if len(n) == 1:
        return n.lower()
    return low


def parse_combo(combo: str) -> list[str]:
    """'ctrl+shift+t' -> ['ctrl','shift','t']; a lone '+' stays a key."""
    combo = combo.strip()
    if combo == "+":
        return ["+"]
    parts = [p for p in combo.split("+") if p != ""]
    if combo.endswith("++"):
        parts.append("+")
    return [key_name(p) for p in parts]


def modifiers(text: str | None) -> list[str]:
    if not text:
        return []
    return [k for k in parse_combo(text) if k in ("ctrl", "alt", "shift", "win")]
