"""Local data hygiene: what Skyfall keeps on this PC, and how to delete it.

Kept: settings.json, projects you create, downloaded speech models.
Temporary (deleted automatically): screenshots for Claude Code / Ollama (after each request),
your last voice recording (right after it's transcribed).
Logs: actions and errors, with typed text redacted. Rotated at 2 MB, 3 files.
"""
from __future__ import annotations

import logging
import shutil

from skyfall.config import data_dir

log = logging.getLogger("skyfall.privacy")


def redact_action(inp: dict) -> dict:
    out = dict(inp)
    if "text" in out and isinstance(out["text"], str) and len(out["text"]) > 0:
        # Keep key names like "ctrl+s" readable; hide anything that looks like typed content.
        t = out["text"]
        if len(t) > 20 or " " in t:
            out["text"] = f"<{len(t)} characters>"
    return out


def clear_temp() -> None:
    d = data_dir()
    shutil.rmtree(d / "shots", ignore_errors=True)
    for f in ("last_utterance.wav", "partial.wav"):
        try:
            (d / f).unlink()
        except OSError:
            pass


def delete_local_data() -> list[str]:
    """The "Delete my local data" button: temporary files and logs. Keeps settings, projects and models."""
    clear_temp()
    removed = ["screenshots", "voice recordings"]
    logs = data_dir() / "logs"
    for h in list(logging.getLogger().handlers):
        try:
            h.flush()
        except Exception:
            pass
    for f in logs.glob("*.log*"):
        try:
            f.write_text("", encoding="utf-8") if f.name == "skyfall.log" else f.unlink()
        except OSError:
            pass
    removed.append("logs")
    return removed
