"""Simple hardware check to pick a local model that fits laptops and desktops.

Uses only Win32 calls (GlobalMemoryStatusEx, GetSystemPowerStatus): no admin, no PowerShell, no WMI.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass

# Local vision model presets (Ollama tags). Sizes are approximate download sizes.
PRESETS = {
    "laptop": {"model": "qwen3-vl:4b", "label": "Laptop (light)", "size": "about 3 GB",
               "needs": "8 GB of memory or more"},
    "balanced": {"model": "qwen3-vl:8b", "label": "Balanced", "size": "about 6 GB",
                 "needs": "16 GB of memory, or a graphics card with 8 GB"},
    "desktop": {"model": "qwen3-vl:30b", "label": "Desktop (powerful)", "size": "about 20 GB",
                "needs": "32 GB of memory, or a graphics card with 24 GB"},
}
PRESET_NAMES = ["auto", "laptop", "balanced", "desktop", "custom"]


@dataclass
class Hardware:
    ram_gb: float
    has_battery: bool
    on_battery: bool
    cpu_count: int

    @property
    def kind(self) -> str:
        return "laptop" if self.has_battery else "desktop"

    def describe(self) -> str:
        power = ", on battery" if self.on_battery else ""
        return f"{self.kind}, {self.ram_gb:.0f} GB memory, {self.cpu_count} CPU threads{power}"


def detect() -> Hardware:
    ram, has_batt, on_batt = 0.0, False, False
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class MEMSTAT(ctypes.Structure):
            _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        class POWER(ctypes.Structure):
            _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                        ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                        ("BatteryLifeTime", wintypes.DWORD), ("BatteryFullLifeTime", wintypes.DWORD)]

        m = MEMSTAT()
        m.dwLength = ctypes.sizeof(m)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            ram = m.ullTotalPhys / 2**30
        p = POWER()
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(p)):
            has_batt = p.BatteryFlag not in (128, 255)  # 128 = no system battery, 255 = unknown
            on_batt = has_batt and p.ACLineStatus == 0
    else:
        try:
            ram = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30
        except (ValueError, OSError, AttributeError):
            ram = 0.0
    return Hardware(ram_gb=ram, has_battery=has_batt, on_battery=on_batt, cpu_count=os.cpu_count() or 1)


def recommend(hw: Hardware) -> str:
    """Pick a preset that should run smoothly on this machine."""
    if hw.ram_gb and hw.ram_gb < 14:
        return "laptop"
    if hw.ram_gb >= 30 and not hw.has_battery:
        return "desktop"
    if hw.on_battery:
        return "laptop"
    return "balanced"


def resolve_model(preset: str, custom_model: str, hw: Hardware | None = None) -> str:
    if preset == "custom":
        return custom_model
    if preset not in PRESETS:
        preset = recommend(hw or detect())
    return PRESETS[preset]["model"]


def recommend_whisper(hw: Hardware) -> str:
    return "tiny.en" if (hw.ram_gb and hw.ram_gb < 8) or hw.cpu_count <= 4 else "base.en"
