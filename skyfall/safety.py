"""Safety: kill switch (Esc twice), risk checks, and the per-request stop flag."""
from __future__ import annotations

import re
import threading
import time

RISKY_WORDS = re.compile(
    r"\b(send|submit|delete|remove|erase|purchase|buy|pay|payment|checkout|order|transfer|wire|"
    r"sign\s*out|log\s*out|uninstall|format|shutdown|restart|password|publish|post|approve|confirm)\b",
    re.I,
)

# Keys that commit something in most apps (Send in Outlook is ctrl+enter / alt+s).
COMMIT_KEYS = {("ctrl", "enter"), ("alt", "s"), ("delete",), ("shift", "delete"), ("alt", "f4")}


class StopFlag:
    """Set by Esc-Esc, the Stop button, or a new request. Checked between every action."""

    def __init__(self) -> None:
        self._ev = threading.Event()

    def set(self) -> None:
        self._ev.set()

    def clear(self) -> None:
        self._ev.clear()

    def is_set(self) -> bool:
        return self._ev.is_set()

    def sleep(self, seconds: float) -> bool:
        """Sleep but wake early on stop. Returns True if stopped."""
        return self._ev.wait(max(0.0, seconds))


class KillSwitch:
    """Global Esc-Esc within 1 second stops the agent. Uses a per-user keyboard hook (no admin)."""

    def __init__(self, on_kill) -> None:
        self.on_kill = on_kill
        self._last = 0.0
        self._listener = None

    def start(self) -> None:
        try:
            from pynput import keyboard
        except Exception:
            return

        def on_press(key):
            if key == keyboard.Key.esc:
                now = time.monotonic()
                if now - self._last < 1.0:
                    self._last = 0.0
                    self.on_kill()
                else:
                    self._last = now

        self._listener = keyboard.Listener(on_press=on_press)
        self._listener.daemon = True
        self._listener.start()

    def stop(self) -> None:
        if self._listener:
            self._listener.stop()


def looks_risky_text(text: str) -> bool:
    return bool(RISKY_WORDS.search(text or ""))


def is_commit_key(combo: list[str]) -> bool:
    return tuple(combo) in COMMIT_KEYS
