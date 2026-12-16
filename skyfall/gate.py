"""The client-side safety gate every action passes through, whatever the model decided.

Rules (in addition to the model's own ask_user_confirmation):
- Never type into a password field.
- Confirm mode: ask before every action that changes something.
- Draft-first: before a click (or Enter/Space on a focused control), read the control with
  Windows UI Automation. If it's labelled Send, Submit, Delete, Pay, Post, etc., ask the user,
  unless they approved that exact step through the model's confirmation in the last 90 seconds.
- Commit shortcuts (Ctrl+Enter, Alt+S, Delete, Alt+F4) always ask.
- If UI Automation is unavailable and strict_send_guard is on, every click asks.
"""
from __future__ import annotations

import logging
import time

from skyfall.keys import parse_combo
from skyfall.safety import is_commit_key

log = logging.getLogger("skyfall.gate")

READ_ONLY = {"screenshot", "zoom", "cursor_position", "wait", "mouse_move"}
CLICKS = {"left_click", "right_click", "middle_click", "double_click", "triple_click", "left_mouse_up"}
APPROVAL_WINDOW = 90.0


def describe_action(name: str, inp: dict) -> str:
    if name == "type":
        t = str(inp.get("text", ""))
        return f'type "{t[:80]}{"..." if len(t) > 80 else ""}"'
    if name == "key":
        return f"press {inp.get('text')}"
    if "coordinate" in inp:
        return f"{name.replace('_', ' ')} at {inp['coordinate']}"
    return name.replace("_", " ")


class Gate:
    def __init__(self, cfg, ui, screen, cursor=None, uia_factory=None):
        self.cfg = cfg
        self.ui = ui
        self.screen = screen
        self.cursor = cursor              # callable returning the real cursor (x, y)
        self._uia_factory = uia_factory
        self._uia = None
        self._approved_at = 0.0

    @property
    def uia(self):
        if self._uia is None:
            if self._uia_factory:
                self._uia = self._uia_factory()
            else:
                from skyfall.uia import UIA
                self._uia = UIA()  # created on the agent thread (COM apartment)
        return self._uia

    def note_approval(self) -> None:
        self._approved_at = time.monotonic()

    def _consume_recent_approval(self) -> bool:
        if time.monotonic() - self._approved_at < APPROVAL_WINDOW:
            self._approved_at = 0.0
            return True
        return False

    def _real_xy(self, inp: dict):
        c = inp.get("coordinate")
        if isinstance(c, (list, tuple)) and len(c) == 2 and self.screen.map is not None:
            return self.screen.map.to_screen(c[0], c[1])
        return self.cursor() if self.cursor else None

    def check(self, name: str, inp: dict) -> tuple[bool, str]:
        """Returns (allowed, message for the model if not allowed)."""
        if name in READ_ONLY:
            return True, ""
        if self.cfg.mode == "guide":
            return True, ""  # the executor runs nothing in guide mode
        if name == "type":
            t = self.uia.focused()
            if t is not None and t.is_password:
                return False, ("Blocked: Skyfall never types into password fields. "
                               "Ask the user to type it themselves.")
        if self.cfg.mode == "confirm":
            ok = self.ui.confirm(describe_action(name, inp))
            return ok, "" if ok else "The user declined this action."

        risky = None
        if name in CLICKS:
            xy = self._real_xy(inp)
            target = self.uia.at_point(*xy) if xy else None
            if target is not None:
                risky = target.risky_name
                if risky:
                    risky = f'click "{risky}"'
            elif not self.uia.available and getattr(self.cfg, "strict_send_guard", True):
                ok = self.ui.confirm(f"{describe_action(name, inp)} (Skyfall couldn't check what this button is)")
                return ok, "" if ok else "The user declined this action."
        elif name == "key":
            combo = parse_combo(str(inp.get("text", "")))
            if is_commit_key(combo):
                risky = f"{describe_action(name, inp)} (this shortcut often sends or deletes)"
            elif combo in (["enter"], ["space"]):
                target = self.uia.focused()
                if target is not None and target.risky_name:
                    risky = f'press {combo[0]} on "{target.risky_name}"'
        if risky:
            if self._consume_recent_approval():
                log.info("allowed %s: approved by the user moments ago", risky)
                return True, ""
            ok = self.ui.confirm(risky)
            return ok, "" if ok else "The user declined this step. Keep it as a draft and tell them."
        return True, ""
