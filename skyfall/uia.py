"""Windows UI Automation checks: what is under the pointer, and what has keyboard focus.

Used by the safety gate so "draft first, never send without review" doesn't depend on the
model remembering to ask. Works as a normal user (UI Automation is the accessibility API
that screen readers use). No admin.
"""
from __future__ import annotations

import logging
import re
import sys
import threading
from dataclasses import dataclass

log = logging.getLogger("skyfall.uia")

# Words on buttons, links and menu items that commit something.
RISKY = re.compile(
    r"\b(send|submit|post|publish|delete|remove|discard|empty|pay|purchase|buy|order|checkout|check\s?out|"
    r"transfer|approve|sign|accept|confirm|unsubscribe|uninstall|reset|wipe|erase|share|forward)\b",
    re.I,
)
BUTTONLIKE = {50000, 50005, 50011, 50031, 50020}  # Button, Hyperlink, MenuItem, SplitButton, Text (web buttons)
MAX_NAME = 60


@dataclass
class Target:
    names: list[str]
    is_password: bool = False

    @property
    def risky_name(self) -> str | None:
        for n in self.names:
            if n and len(n) <= MAX_NAME and RISKY.search(n):
                return n
        return None


class UIA:
    """One instance per thread (COM apartment)."""

    def __init__(self) -> None:
        self._uia = None
        self._walker = None
        self._point = None
        self.available = False
        self._thread = threading.get_ident()
        if sys.platform != "win32":
            return
        try:
            import comtypes
            import comtypes.client
            comtypes.CoInitialize()
            try:
                from comtypes.gen import UIAutomationClient as UIAC
            except ImportError:
                comtypes.client.GetModule("UIAutomationCore.dll")
                from comtypes.gen import UIAutomationClient as UIAC
            self._uia = comtypes.client.CreateObject(UIAC.CUIAutomation, interface=UIAC.IUIAutomation)
            self._walker = self._uia.ControlViewWalker
            self._point = UIAC.tagPOINT
            self.available = True
        except Exception:
            log.exception("UI Automation unavailable")

    def _describe(self, el) -> Target:
        names, pw = [], False
        try:
            pw = bool(el.CurrentIsPassword)
        except Exception:
            pass
        cur, depth = el, 0
        while cur is not None and depth < 3:
            try:
                name = (cur.CurrentName or "").strip()
                ctype = int(cur.CurrentControlType)
            except Exception:
                break
            if name and (depth == 0 or ctype in BUTTONLIKE):
                names.append(name)
            try:
                cur = self._walker.GetParentElement(cur)
            except Exception:
                break
            depth += 1
        return Target(names, pw)

    def at_point(self, x: int, y: int) -> Target | None:
        if not self.available:
            return None
        try:
            return self._describe(self._uia.ElementFromPoint(self._point(int(x), int(y))))
        except Exception:
            log.debug("ElementFromPoint failed", exc_info=True)
            return None

    def focused(self) -> Target | None:
        if not self.available:
            return None
        try:
            return self._describe(self._uia.GetFocusedElement())
        except Exception:
            log.debug("GetFocusedElement failed", exc_info=True)
            return None
