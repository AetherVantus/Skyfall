"""Runs computer-use member actions on the real Windows desktop with pyautogui.

pyautogui sends input with SendInput as the current user: no driver, no admin.
Note: Windows (UIPI) blocks input into windows running as administrator when Skyfall
runs with normal or restricted rights. That is expected and is part of the safety story.
"""
from __future__ import annotations

import time

from skyfall.keys import modifiers, parse_combo
from skyfall.safety import StopFlag

MEMBERS = {
    "screenshot", "zoom", "left_click", "right_click", "middle_click", "double_click", "triple_click",
    "left_click_drag", "mouse_move", "left_mouse_down", "left_mouse_up", "cursor_position",
    "scroll", "type", "key", "hold_key", "wait",
}


class ActionError(Exception):
    pass


class Executor:
    def __init__(self, screen, stop: StopFlag, dry_run: bool = False, log=None):
        self.screen = screen
        self.stop = stop
        self.dry_run = dry_run
        self.log = log or (lambda *_: None)
        self._pg = None

    @property
    def pg(self):
        if self._pg is None:
            import pyautogui
            pyautogui.FAILSAFE = True   # slam the mouse into a screen corner to abort
            pyautogui.PAUSE = 0.05
            self._pg = pyautogui
        return self._pg

    # ------------------------------------------------------------ helpers --
    def _xy(self, coord):
        if coord is None:
            return None
        if not isinstance(coord, (list, tuple)) or len(coord) != 2:
            raise ActionError(f"bad coordinate {coord!r}")
        if self.screen.map is None:
            self.screen.screenshot()
        return self.screen.map.to_screen(coord[0], coord[1])

    def _with_mods(self, text, fn):
        mods = modifiers(text)
        for m in mods:
            self.pg.keyDown(m)
        try:
            fn()
        finally:
            for m in reversed(mods):
                self.pg.keyUp(m)

    def _click(self, inp, button="left", clicks=1):
        xy = self._xy(inp.get("coordinate"))

        def go():
            if xy:
                self.pg.click(xy[0], xy[1], clicks=clicks, interval=0.06, button=button)
            else:
                self.pg.click(clicks=clicks, interval=0.06, button=button)

        self._with_mods(inp.get("text"), go)

    # ------------------------------------------------------------ dispatch --
    def run(self, name: str, inp: dict):
        """Run one member. Returns ("image", PIL.Image) or ("text", str)."""
        if self.stop.is_set():
            raise ActionError("Stopped by the user.")
        if name not in MEMBERS:
            raise ActionError(f"Unknown or unimplemented member: {name}")
        from skyfall.privacy import redact_action
        self.log("action", name, redact_action(inp))

        if name == "screenshot":
            img, _ = self.screen.screenshot()
            return "image", img
        if name == "zoom":
            region = inp.get("region")
            if not region or len(region) != 4:
                raise ActionError("zoom needs region [x0, y0, x1, y1]")
            return "image", self.screen.zoom(region)
        if name == "cursor_position":
            if self.screen.map is None:
                self.screen.screenshot()
            x, y = self.pg.position()
            sx, sy = self.screen.map.to_shot(x, y)
            return "text", f"X={sx},Y={sy}"
        if name == "wait":
            if self.stop.sleep(min(float(inp.get("duration", 1)), 300)):
                raise ActionError("Stopped by the user.")
            return "text", "OK"

        if self.dry_run:
            return "text", "OK (guide mode: not executed)"

        if name == "left_click":
            self._click(inp)
        elif name == "right_click":
            self._click(inp, button="right")
        elif name == "middle_click":
            self._click(inp, button="middle")
        elif name == "double_click":
            self._click(inp, clicks=2)
        elif name == "triple_click":
            self._click(inp, clicks=3)
        elif name == "mouse_move":
            x, y = self._xy(inp.get("coordinate"))
            self.pg.moveTo(x, y, duration=0.15)
        elif name == "left_mouse_down":
            self.pg.mouseDown()
        elif name == "left_mouse_up":
            self.pg.mouseUp()
        elif name == "left_click_drag":
            sx, sy = self._xy(inp.get("start_coordinate"))
            ex, ey = self._xy(inp.get("coordinate"))

            def drag():
                self.pg.moveTo(sx, sy, duration=0.1)
                self.pg.mouseDown()
                self.pg.moveTo(ex, ey, duration=0.4)
                self.pg.mouseUp()

            self._with_mods(inp.get("text"), drag)
        elif name == "scroll":
            xy = self._xy(inp.get("coordinate"))
            amount = int(inp.get("scroll_amount", 3))
            direction = inp.get("scroll_direction", "down")

            def scroll():
                if xy:
                    self.pg.moveTo(xy[0], xy[1], duration=0.05)
                # On Windows pyautogui passes the value straight to the wheel event: 120 = one notch.
                delta = max(1, min(amount, 50)) * 120
                if direction in ("up", "down"):
                    self.pg.scroll(delta if direction == "up" else -delta)
                else:
                    self.pg.hscroll(delta if direction == "right" else -delta)

            self._with_mods(inp.get("text"), scroll)
        elif name == "type":
            self.type_text(str(inp.get("text", "")))
        elif name == "key":
            combo = parse_combo(str(inp.get("text", "")))
            for _ in range(max(1, min(int(inp.get("repeat", 1)), 100))):
                if self.stop.is_set():
                    raise ActionError("Stopped by the user.")
                self.pg.hotkey(*combo)
        elif name == "hold_key":
            combo = parse_combo(str(inp.get("text", "")))
            for k in combo:
                self.pg.keyDown(k)
            try:
                self.stop.sleep(min(float(inp.get("duration", 1)), 300))
            finally:
                for k in reversed(combo):
                    self.pg.keyUp(k)
        time.sleep(0.08)
        return "text", "OK"

    def type_text(self, text: str) -> None:
        """Paste through the clipboard: fast, and handles any Unicode (pyautogui.write only does ASCII)."""
        if not text:
            return
        try:
            import pyperclip
            old = None
            try:
                old = pyperclip.paste()
            except Exception:
                pass
            pyperclip.copy(text)
            self.pg.hotkey("ctrl", "v")
            time.sleep(0.15)
            if old is not None:
                try:
                    pyperclip.copy(old)
                except Exception:
                    pass
        except Exception:
            self.pg.write(text, interval=0.01)
