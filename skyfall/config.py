"""Portable settings.

Everything Skyfall writes lives in ONE folder:
  1. <app folder>\\data           when the app folder is writable (USB stick, Desktop)
  2. %LOCALAPPDATA%\\Skyfall       otherwise (per-user, never needs admin)
  3. SKYFALL_DATA env var          overrides both

Nothing is written to the registry, Program Files, or system folders.
The API key is encrypted with Windows DPAPI (CryptProtectData), which ties it to
the current Windows user account and needs no admin rights.
"""
from __future__ import annotations

import base64
import json
import os
import sys
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"

MODELS = ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"]
BACKENDS = ["anthropic-api", "claude-code-cli", "ollama"]
MODES = ["auto", "confirm", "guide"]  # auto = act, ask before risky; confirm = ask every step; guide = never act
STT_ENGINES = ["auto", "whisper", "voice-typing", "off"]  # auto = whisper if bundled, else voice-typing
EFFORTS = ["low", "medium", "high"]
# Speed presets for the Claude backends: (model, effort)
SPEEDS = {
    "fast": ("claude-haiku-5-5", "low"),
    "balanced": ("claude-sonnet-5-5", "low"),
    "best": ("claude-opus-5-5", "medium"),
}
SPEED_NAMES = ["fast", "balanced", "best", "custom"]


def app_dir() -> Path:
    if getattr(sys, "frozen", False):  # PyInstaller build
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _writable(p: Path) -> bool:
    try:
        p.mkdir(parents=True, exist_ok=True)
        probe = p / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def data_dir() -> Path:
    env = os.environ.get("SKYFALL_DATA")
    if env:
        p = Path(env)
        p.mkdir(parents=True, exist_ok=True)
        return p
    portable = app_dir() / "data"
    if _writable(portable):
        return portable
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
    p = base / "Skyfall"
    p.mkdir(parents=True, exist_ok=True)
    return p


# ---------------------------------------------------------------- DPAPI ----
def _dpapi(data: bytes, encrypt: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    blob_in = BLOB(len(data), buf)
    blob_out = BLOB()
    crypt32 = ctypes.windll.crypt32
    fn = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
    CRYPTPROTECT_UI_FORBIDDEN = 0x1
    ok = fn(ctypes.byref(blob_in), None, None, None, None, CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(blob_out))
    if not ok:
        raise OSError("DPAPI call failed")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)


def protect_secret(secret: str) -> str:
    if not secret:
        return ""
    raw = secret.encode("utf-8")
    if IS_WINDOWS:
        return "dpapi:" + base64.b64encode(_dpapi(raw, True)).decode()
    # Non-Windows (development only): obfuscated, NOT encrypted.
    return "b64:" + base64.b64encode(raw).decode()


def unprotect_secret(stored: str) -> str:
    if not stored:
        return ""
    kind, _, payload = stored.partition(":")
    raw = base64.b64decode(payload)
    if kind == "dpapi":
        if not IS_WINDOWS:
            return ""
        try:
            return _dpapi(raw, False).decode("utf-8")
        except OSError:
            return ""  # different Windows user / machine
    if kind == "b64":
        return raw.decode("utf-8")
    return ""


# --------------------------------------------------------------- Config ----
@dataclass
class Config:
    backend: str = "anthropic-api"
    speed: str = "best"                 # fast | balanced | best | custom (custom uses model + effort below)
    model: str = "claude-opus-5-5"
    effort: str = "medium"
    opus_fast_mode: bool = False        # Claude Opus fast output (about 2x the price per token)
    api_key_protected: str = ""
    claude_cli_path: str = ""          # blank = find "claude" on PATH
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_preset: str = "auto"         # auto | laptop | balanced | desktop | custom (see hardware.py)
    ollama_model: str = "qwen3-vl:8b"   # used when ollama_preset is "custom"
    ollama_coordinates: str = "auto"    # auto | pixels | grid (0-1000)
    ollama_mode: str = "confirm"        # mode used with the local model (less accurate than Claude)
    fallback_to_ollama: bool = True     # if Claude can't be reached, use Ollama when it's running
    mode: str = "auto"
    stt_engine: str = "auto"
    whisper_model: str = "auto"         # auto picks tiny.en on small laptops, base.en otherwise
    monitor: str = "primary"            # primary | mouse (the screen the pointer is on) | 1, 2, 3...
    speak_replies: bool = False
    auto_stop_listening: bool = True    # stop recording when you pause
    hotkey: str = "<ctrl>+<space>"     # toggle talk
    max_steps: int = 40                 # model round trips per request
    screenshot_max_width: int = 1366    # docs: 1366x768 is a good cost/quality point
    server_fallbacks: bool = True       # retry on a fallback model if a request is declined
    hide_from_capture: bool = True      # keep Skyfall's own windows out of screenshots
    always_on_top: bool = True
    active_project: str = ""            # project slug; "" = none
    user_notes: str = ""                # free text added to the system prompt ("I use Outlook", "sign emails Mystic")
    extra: dict = field(default_factory=dict)

    # -- api key helpers
    @property
    def api_key(self) -> str:
        return unprotect_secret(self.api_key_protected)

    @api_key.setter
    def api_key(self, value: str) -> None:
        self.api_key_protected = protect_secret(value.strip())

    # -- resolved values
    def effective_model(self) -> tuple[str, str]:
        """(model, effort) for the chosen speed preset."""
        return SPEEDS.get(self.speed, (self.model, self.effort))

    def effective_ollama_model(self) -> str:
        from skyfall.hardware import resolve_model
        return resolve_model(self.ollama_preset, self.ollama_model)

    def effective_whisper_model(self) -> str:
        if self.whisper_model != "auto":
            return self.whisper_model
        from skyfall.hardware import detect, recommend_whisper
        return recommend_whisper(detect())

    # -- persistence
    @staticmethod
    def path() -> Path:
        return data_dir() / "settings.json"

    @classmethod
    def load(cls) -> "Config":
        p = cls.path()
        if not p.exists():
            return cls()
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        known = {f.name for f in fields(cls)}
        cfg = cls(**{k: v for k, v in raw.items() if k in known})
        cfg.validate()
        return cfg

    def validate(self) -> None:
        if self.backend not in BACKENDS:
            self.backend = "anthropic-api"
        if self.mode not in MODES:
            self.mode = "auto"
        if self.stt_engine not in STT_ENGINES:
            self.stt_engine = "auto"
        if self.ollama_mode not in MODES:
            self.ollama_mode = "confirm"
        if self.ollama_coordinates not in ("auto", "pixels", "grid"):
            self.ollama_coordinates = "auto"
        from skyfall.hardware import PRESET_NAMES
        if self.ollama_preset not in PRESET_NAMES:
            self.ollama_preset = "auto"
        if self.monitor not in ("primary", "mouse") and not str(self.monitor).isdigit():
            self.monitor = "primary"
        if self.speed not in SPEED_NAMES:
            self.speed = "best"
        if self.effort not in EFFORTS:
            self.effort = "medium"
        self.max_steps = max(1, min(int(self.max_steps), 200))
        self.screenshot_max_width = max(640, min(int(self.screenshot_max_width), 2576))

    def save(self) -> None:
        self.validate()
        p = self.path()
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        tmp.replace(p)
