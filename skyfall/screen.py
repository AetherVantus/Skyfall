"""Screen capture sized for Claude's computer use toolset.

Coordinates Claude returns are in the pixel space of the screenshot we send.
We downscale the primary monitor and map coordinates back with ScreenMap.
"""
from __future__ import annotations

import base64
import io
import math
import sys
from dataclasses import dataclass

# High-resolution image tier (Claude 4.7 and later): 2576 px long edge, 4784 visual tokens.
MAX_EDGE = 2576
MAX_TOKENS = 4784


def enable_dpi_awareness() -> None:
    """Use physical pixels everywhere so capture and clicks line up on scaled displays."""
    if sys.platform != "win32":
        return
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor aware
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def resized_size(width: int, height: int, max_edge: int = MAX_EDGE, max_tokens: int = MAX_TOKENS) -> tuple[int, int]:
    """Largest aspect-preserving size that fits Claude's image limits (from the vision docs)."""
    def fits(w: int, h: int) -> bool:
        return (math.ceil(w / 28) * 28 <= max_edge and math.ceil(h / 28) * 28 <= max_edge
                and math.ceil(w / 28) * math.ceil(h / 28) <= max_tokens)

    if fits(width, height):
        return width, height
    if height > width:
        h, w = resized_size(height, width, max_edge, max_tokens)
        return w, h
    aspect = width / height
    lo, hi = 1, width
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if fits(mid, max(round(mid / aspect), 1)):
            lo = mid
        else:
            hi = mid
    return lo, max(round(lo / aspect), 1)


def target_size(width: int, height: int, max_width: int) -> tuple[int, int]:
    w, h = resized_size(width, height)
    if w > max_width:
        h = max(1, round(h * max_width / w))
        w = max_width
    return w, h


@dataclass
class ScreenMap:
    """Maps screenshot pixels <-> real desktop pixels for one monitor."""
    left: int
    top: int
    real_w: int
    real_h: int
    shot_w: int
    shot_h: int

    def to_screen(self, x: float, y: float) -> tuple[int, int]:
        x = min(max(float(x), 0.0), self.shot_w - 1)
        y = min(max(float(y), 0.0), self.shot_h - 1)
        return (self.left + round(x * self.real_w / self.shot_w),
                self.top + round(y * self.real_h / self.shot_h))

    def to_shot(self, sx: int, sy: int) -> tuple[int, int]:
        return (round((sx - self.left) * self.shot_w / self.real_w),
                round((sy - self.top) * self.shot_h / self.real_h))

    def region_to_screen(self, region) -> tuple[int, int, int, int]:
        x0, y0 = self.to_screen(region[0], region[1])
        x1, y1 = self.to_screen(region[2], region[3])
        return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


class Screen:
    def __init__(self, max_width: int = 1366, monitor: str = "primary"):
        self.max_width = max_width
        self.monitor = str(monitor)
        self.map: ScreenMap | None = None
        self._mon = None  # monitor chosen at the last full screenshot; zoom reuses it

    def _grab(self, box=None):
        import mss
        from PIL import Image
        with mss.mss() as sct:
            if box is None or self._mon is None:
                self._mon = pick_monitor(sct.monitors, self.monitor, _cursor_pos())
            mon = self._mon
            if box is None:
                box = mon
            raw = sct.grab(box)
            img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
        return mon, img

    def screenshot(self):
        """Returns (PIL image at model size, ScreenMap)."""
        from PIL import Image
        mon, img = self._grab()
        w, h = target_size(img.width, img.height, self.max_width)
        if (w, h) != img.size:
            img = img.resize((w, h), Image.LANCZOS)
        self.map = ScreenMap(mon["left"], mon["top"], mon["width"], mon["height"], w, h)
        return img, self.map

    def zoom(self, region):
        """Full-resolution crop of a region (given in screenshot pixels), scaled to fit our usual size."""
        from PIL import Image
        if self.map is None:
            self.screenshot()
        x0, y0, x1, y1 = self.map.region_to_screen(region)
        if x1 - x0 < 2 or y1 - y0 < 2:
            raise ValueError("zoom region is empty")
        _, img = self._grab({"left": x0, "top": y0, "width": x1 - x0, "height": y1 - y0})
        tw, th = target_size(img.width, img.height, self.max_width)
        scale = min(tw / img.width, th / img.height, self.map.shot_w / img.width, self.map.shot_h / img.height)
        if scale < 1:
            img = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))), Image.LANCZOS)
        return img


def _cursor_pos():
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes
    pt = wintypes.POINT()
    if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
        return pt.x, pt.y
    return None


def pick_monitor(monitors: list, choice: str, cursor=None) -> dict:
    """monitors is mss's list (index 0 = all screens combined).

    "primary": the screen at (0, 0), which Windows always gives the primary display.
    "mouse":   the screen the pointer is on (handy with a laptop plus an external monitor).
    "2", "3":  that screen in Windows' order.
    """
    screens = monitors[1:] or monitors
    if choice.isdigit():
        i = int(choice)
        return screens[min(max(i, 1), len(screens)) - 1]
    if choice == "mouse" and cursor:
        x, y = cursor
        for m in screens:
            if m["left"] <= x < m["left"] + m["width"] and m["top"] <= y < m["top"] + m["height"]:
                return m
    for m in screens:
        if m["left"] == 0 and m["top"] == 0:
            return m
    return screens[0]


def image_block(img, quality: int = 80) -> dict:
    """JPEG is several times smaller than PNG for screenshots, so uploads are faster."""
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=quality, optimize=False)
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                        "data": base64.b64encode(buf.getvalue()).decode()}}


def png_b64(img) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def exclude_window_from_capture(hwnd: int) -> bool:
    """Hide a window from screenshots (Windows 10 2004+). Keeps Skyfall's own UI out of what Claude sees."""
    if sys.platform != "win32" or not hwnd:
        return False
    import ctypes
    WDA_EXCLUDEFROMCAPTURE = 0x11
    return bool(ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE))
