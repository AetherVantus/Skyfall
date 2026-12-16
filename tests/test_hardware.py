from skyfall.hardware import Hardware, PRESETS, recommend, recommend_whisper, resolve_model
from skyfall.screen import pick_monitor

MONS = [
    {"left": -1920, "top": 0, "width": 3840, "height": 1080},     # mss index 0: all screens
    {"left": -1920, "top": 0, "width": 1920, "height": 1080},     # external monitor, left of laptop
    {"left": 0, "top": 0, "width": 2560, "height": 1600},         # laptop panel (primary)
]


def test_pick_monitor():
    assert pick_monitor(MONS, "primary") is MONS[2]
    assert pick_monitor(MONS, "mouse", (-100, 500)) is MONS[1]
    assert pick_monitor(MONS, "mouse", None) is MONS[2]
    assert pick_monitor(MONS, "1") is MONS[1]
    assert pick_monitor(MONS, "9") is MONS[2]


def test_recommend_presets():
    assert recommend(Hardware(8, True, False, 8)) == "laptop"
    assert recommend(Hardware(16, True, False, 12)) == "balanced"
    assert recommend(Hardware(16, True, True, 12)) == "laptop"       # on battery
    assert recommend(Hardware(64, False, False, 24)) == "desktop"
    assert recommend(Hardware(32, True, False, 16)) == "balanced"     # big laptop stays balanced
    assert recommend(Hardware(16, False, False, 8)) == "balanced"


def test_resolve_model():
    hw = Hardware(8, True, False, 4)
    assert resolve_model("auto", "x", hw) == PRESETS["laptop"]["model"]
    assert resolve_model("desktop", "x", hw) == "qwen3-vl:30b"
    assert resolve_model("custom", "llava:13b", hw) == "llava:13b"
    assert recommend_whisper(hw) == "tiny.en"
    assert recommend_whisper(Hardware(32, False, False, 16)) == "base.en"
