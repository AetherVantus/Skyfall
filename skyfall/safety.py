"""Safety: kill switch (Esc twice), risk checks, and the per-request stop flag."""
from __future__ import annotations

import re
import threading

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
    """Esc pressed twice within 1 second stops the agent (Win32 key polling, no admin, no hook library)."""

    def __init__(self, on_kill) -> None:
        from skyfall.winkeys import EscEscWatcher
        self._w = EscEscWatcher(on_kill)

    def start(self) -> None:
        self._w.start()

    def stop(self) -> None:
        self._w.stop()


def looks_risky_text(text: str) -> bool:
    return bool(RISKY_WORDS.search(text or ""))


def is_commit_key(combo: list[str]) -> bool:
    return tuple(combo) in COMMIT_KEYS
