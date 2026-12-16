"""Ollama backend: a local open vision model on this PC, for when Claude isn't available.

Talks to Ollama's HTTP API (default http://127.0.0.1:11434) with only the standard library.
Uses the same JSON action protocol, executor and safety gate as the Claude Code backend.
Everything stays on this computer. Local models are less accurate than Claude at reading
screens and choosing where to click, so Skyfall starts Ollama sessions in confirm mode unless
you change "ollama_mode" in Settings.

Setup: install Ollama for your user (ollama.com), then `ollama pull qwen3-vl:8b`
(or another vision model such as qwen2.5vl:7b or gemma3).
"""
from __future__ import annotations

import base64
import io
import json
import logging
import urllib.error
import urllib.request

from skyfall.agent_cli import PROTOCOL, CliAgent

log = logging.getLogger("skyfall.ollama")

GRID = 1000  # Qwen3-VL answers in a 0-1000 grid relative to the image


def uses_grid(model: str, setting: str) -> bool:
    if setting == "pixels":
        return False
    if setting == "grid":
        return True
    return "qwen3-vl" in model.lower() or "qwen3vl" in model.lower()


def ollama_available(url: str, timeout: float = 1.5) -> bool:
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/api/tags", timeout=timeout) as r:
            return r.status == 200
    except (urllib.error.URLError, OSError, ValueError):
        return False


class OllamaAgent(CliAgent):
    def __init__(self, cfg, ui, stop, history=None):
        super().__init__(cfg, ui, stop, history)
        self.messages: list[dict] = []
        self._pending_image: str | None = None
        self.model = cfg.effective_ollama_model()
        self.grid = uses_grid(self.model, cfg.ollama_coordinates)

    def _coord_note(self) -> str:
        if self.grid:
            return ("\nCoordinates: give x and y on a 0-1000 grid relative to the screenshot "
                    "(0,0 is top-left, 1000,1000 is bottom-right).")
        m = self.screen.map
        size = f"{m.shot_w}x{m.shot_h}" if m else "the screenshot's"
        return f"\nCoordinates: give x and y in pixels of the {size} screenshot (0,0 is top-left)."

    def _convert_xy(self, xy):
        if not self.grid or self.screen.map is None:
            return xy
        m = self.screen.map
        return [float(xy[0]) * m.shot_w / GRID, float(xy[1]) * m.shot_h / GRID]

    def _shot(self) -> str:
        img, m = self.screen.screenshot()
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        self._pending_image = base64.b64encode(buf.getvalue()).decode()
        return f"Current screenshot attached ({m.shot_w}x{m.shot_h} px)."

    def _call(self, prompt: str) -> str:
        if not self.messages:
            from skyfall.prompts import project_context, system_prompt
            self.messages.append({"role": "system",
                                  "content": system_prompt(self.cfg.mode, self.cfg.user_notes,
                                                           project_context(self.cfg)) + PROTOCOL})
        # Keep only the newest screenshot in the history: small local context windows.
        for msg in self.messages:
            msg.pop("images", None)
        user = {"role": "user", "content": prompt + self._coord_note()}
        if self._pending_image:
            user["images"] = [self._pending_image]
            self._pending_image = None
        self.messages.append(user)
        body = json.dumps({
            "model": self.model,
            "messages": self.messages,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.1, "num_ctx": 16384},
            "keep_alive": "10m",
        }).encode()
        req = urllib.request.Request(self.cfg.ollama_url.rstrip("/") + "/api/chat", data=body,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                data = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:200]
            if e.code == 404:
                raise RuntimeError(f"Ollama doesn't have the model '{self.model}' yet. "
                                   f"Open a terminal and run: ollama pull {self.model}")
            raise RuntimeError(f"Ollama error {e.code}: {detail}")
        except (urllib.error.URLError, OSError) as e:
            raise RuntimeError(f"Couldn't reach Ollama at {self.cfg.ollama_url} ({e}). Is Ollama running?")
        content = (data.get("message") or {}).get("content", "")
        self.messages.append({"role": "assistant", "content": content})
        return content
