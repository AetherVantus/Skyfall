"""Global keyboard helpers built directly on the Win32 API (no third-party hook library).

- GlobalHotkey: RegisterHotKey on a dedicated thread with its own message loop. Per-user, no admin.
- EscEscWatcher: polls GetAsyncKeyState for Esc and fires when it is pressed twice within 1 second.
On other platforms both are no-ops (development only).
"""
from __future__ import annotations

import logging
import sys
import threading
import time

log = logging.getLogger("skyfall.keys")

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000
VK_ESCAPE, VK_SPACE = 0x1B, 0x20
WM_HOTKEY, WM_QUIT = 0x0312, 0x0012
_MODS = {"ctrl": MOD_CONTROL, "control": MOD_CONTROL, "alt": MOD_ALT, "shift": MOD_SHIFT,
         "win": MOD_WIN, "super": MOD_WIN, "cmd": MOD_WIN}
_NAMED = {"space": VK_SPACE, "enter": 0x0D, "tab": 0x09, "esc": VK_ESCAPE, "pause": 0x13,
          "insert": 0x2D, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22}


def parse_hotkey(text: str) -> tuple[int, int]:
    """'<ctrl>+<space>' or 'ctrl+alt+k' -> (modifiers, virtual key code)."""
    mods, vk = 0, 0
    for part in text.lower().replace("<", "").replace(">", "").split("+"):
        part = part.strip()
        if not part:
            continue
        if part in _MODS:
            mods |= _MODS[part]
        elif part in _NAMED:
            vk = _NAMED[part]
        elif part.startswith("f") and part[1:].isdigit() and 1 <= int(part[1:]) <= 24:
            vk = 0x70 + int(part[1:]) - 1
        elif len(part) == 1 and part.isalnum():
            vk = ord(part.upper())
        else:
            raise ValueError(f"unknown key {part!r} in hotkey {text!r}")
    if not vk:
        raise ValueError(f"hotkey {text!r} has no main key")
    return mods, vk


class GlobalHotkey:
    def __init__(self, hotkey: str, callback) -> None:
        self.mods, self.vk = parse_hotkey(hotkey)
        self.callback = callback
        self._thread_id = None
        self.ok = False

    def start(self) -> None:
        if sys.platform != "win32":
            return
        ready = threading.Event()
        threading.Thread(target=self._run, args=(ready,), daemon=True).start()
        ready.wait(2)

    def _run(self, ready: threading.Event) -> None:
        import ctypes
        from ctypes import wintypes
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        self._thread_id = kernel32.GetCurrentThreadId()
        self.ok = bool(user32.RegisterHotKey(None, 1, self.mods | MOD_NOREPEAT, self.vk))
        ready.set()
        if not self.ok:
            log.warning("hotkey already in use by another app")
            return
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                try:
                    self.callback()
                except Exception:
                    log.exception("hotkey callback failed")
        user32.UnregisterHotKey(None, 1)

    def stop(self) -> None:
        if sys.platform == "win32" and self._thread_id:
            import ctypes
            ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)


class EscEscWatcher:
    def __init__(self, on_trigger, window: float = 1.0) -> None:
        self.on_trigger = on_trigger
        self.window = window
        self._stop = threading.Event()

    def start(self) -> None:
        if sys.platform != "win32":
            return
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        import ctypes
        get = ctypes.windll.user32.GetAsyncKeyState
        was_down, last = False, 0.0
        while not self._stop.wait(0.025):
            down = bool(get(VK_ESCAPE) & 0x8000)
            if down and not was_down:
                now = time.monotonic()
                if now - last < self.window:
                    last = 0.0
                    try:
                        self.on_trigger()
                    except Exception:
                        log.exception("stop failed")
                else:
                    last = now
            was_down = down

    def stop(self) -> None:
        self._stop.set()
