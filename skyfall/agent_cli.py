"""Claude Code CLI backend: drive Skyfall with a Claude subscription (Pro/Max) instead of an API key.

Each step saves a screenshot to data\\shots, asks `claude -p` (which reads the image with its Read
tool) for the next actions as JSON, runs them through the same executor and safety gate, and
continues the same Claude Code session with --resume.
"""
from __future__ import annotations

import json
import logging
import re
import shutil
import subprocess
import sys
import time

from skyfall.gate import Gate
from skyfall.config import data_dir
from skyfall.executor import ActionError, Executor
from skyfall.prompts import system_prompt
from skyfall.safety import StopFlag
from skyfall.screen import Screen

log = logging.getLogger("skyfall.cli")

PROTOCOL = """
You control the computer by replying with ONE JSON object and nothing else:
{
  "say": "short message for the user, or empty",
  "draft": {"title": "...", "body": "..."} or null,
  "confirm": "one-line summary of a consequential step you want approved first, or empty",
  "point": {"x": 0, "y": 0, "label": "..."} or null,
  "actions": [ {"name": "left_click", "input": {"coordinate": [x, y]}}, ... ],
  "done": true or false
}
Action names and inputs (coordinates are pixels in the screenshot you were given):
  left_click/right_click/double_click/triple_click/middle_click {"coordinate":[x,y], "text":"ctrl" optional}
  mouse_move {"coordinate":[x,y]}   left_click_drag {"start_coordinate":[x,y], "coordinate":[x,y]}
  scroll {"coordinate":[x,y], "scroll_direction":"up|down|left|right", "scroll_amount":3}
  type {"text":"..."}   key {"text":"ctrl+s", "repeat":1}   wait {"duration":1}
If "confirm" is set, leave "actions" empty; you will be told whether the user approved.
After your actions run you will get a new screenshot. Set "done": true when the task is finished.
"""


def find_claude(custom: str = "") -> str | None:
    if custom:
        return custom
    for name in ("claude", "claude.cmd", "claude.exe"):
        p = shutil.which(name)
        if p:
            return p
    return None


def parse_reply(text: str) -> dict:
    """Pull the JSON object out of the model's reply (tolerates code fences and stray prose)."""
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if m:
        text = m.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return {"say": text[:500], "actions": [], "done": True}
    try:
        obj = json.loads(text[start:end + 1])
    except ValueError:
        return {"say": text[:500], "actions": [], "done": True}
    if not isinstance(obj, dict):
        return {"say": str(obj)[:500], "actions": [], "done": True}
    acts = obj.get("actions") or []
    obj["actions"] = [a for a in acts if isinstance(a, dict) and isinstance(a.get("name"), str)]
    return obj


class CliAgent:
    def __init__(self, cfg, ui, stop: StopFlag, history: list[str] | None = None):
        self.cfg = cfg
        self.ui = ui
        self.stop = stop
        self.history = history if history is not None else []
        self.screen = Screen(max_width=cfg.screenshot_max_width, monitor=cfg.monitor)
        self.executor = Executor(self.screen, stop, dry_run=(cfg.mode == "guide"),
                                 log=lambda *a: log.info("%s", a))
        self.shots = data_dir() / "shots"
        self.shots.mkdir(parents=True, exist_ok=True)
        self.session_id: str | None = None
        self.gate = Gate(cfg, ui, self.screen, cursor=lambda: tuple(self.executor.pg.position()))

    def _call(self, prompt: str) -> str:
        exe = find_claude(self.cfg.claude_cli_path)
        if not exe:
            raise RuntimeError("Claude Code is not installed or not on PATH. Install it per-user, then run "
                               "`claude` once to sign in, or switch Settings to the Claude API backend.")
        from skyfall.prompts import project_context
        args = [exe, "-p", "--output-format", "json", "--allowedTools", "Read",
                "--append-system-prompt",
                system_prompt(self.cfg.mode, self.cfg.user_notes, project_context(self.cfg)) + PROTOCOL]
        from skyfall.projects import get_project
        project = get_project(self.cfg.active_project)
        if project is not None and project.docs.exists():
            args += ["--add-dir", str(project.docs)]  # lets Claude Code read the project's documents
        model, _ = self.cfg.effective_model()
        if model:
            args += ["--model", model]
        if self.session_id:
            args += ["--resume", self.session_id]
        flags = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW
        # The prompt goes on stdin so no quoting issues with cmd.exe.
        proc = subprocess.run(args, input=prompt, capture_output=True, text=True, encoding="utf-8",
                              cwd=str(self.shots), timeout=600, creationflags=flags)
        out = proc.stdout.strip()
        try:
            data = json.loads(out)
        except ValueError:
            raise RuntimeError((proc.stderr or out or "claude returned nothing")[:300])
        if data.get("session_id"):
            self.session_id = data["session_id"]
        if data.get("is_error"):
            raise RuntimeError(str(data.get("result", "Claude Code reported an error"))[:300])
        return str(data.get("result", ""))

    def _shot(self) -> str:
        img, m = self.screen.screenshot()
        path = self.shots / f"screen_{int(time.time() * 1000)}.png"
        img.save(path)
        # keep the folder small
        for old in sorted(self.shots.glob("screen_*.png"))[:-6]:
            try:
                old.unlink()
            except OSError:
                pass
        return f"Screenshot ({m.shot_w}x{m.shot_h} px) saved at: {path}\nRead it before deciding."

    def run(self, request: str) -> str:
        context = ""
        if self.history:
            context = "Earlier today you helped with:\n- " + "\n- ".join(self.history[-5:]) + "\n\n"
        prompt = f"{context}The user said: {request}\n\n{self._shot()}"
        say = ""
        for step in range(self.cfg.max_steps):
            if self.stop.is_set():
                self.ui.say("Stopped.")
                return "stopped"
            self.ui.status("Thinking (Claude Code)..." if step == 0 else f"Working (step {step + 1})...")
            try:
                reply = parse_reply(self._call(prompt))
            except (RuntimeError, subprocess.TimeoutExpired, OSError) as e:
                self.ui.say(str(e))
                return "error"
            say = str(reply.get("say") or "").strip()
            if say:
                self.ui.say(say)
            draft = reply.get("draft")
            if isinstance(draft, dict) and draft.get("body"):
                self.ui.show_draft(str(draft.get("title", "Draft")), str(draft["body"]))
            point = reply.get("point")
            if isinstance(point, dict) and "x" in point and "y" in point:
                if self.screen.map:
                    px, py = self._convert_xy([point["x"], point["y"]])
                    x, y = self.screen.map.to_screen(px, py)
                    self.ui.point_at(x, y, str(point.get("label", "")))
            confirm = str(reply.get("confirm") or "").strip()
            if confirm:
                ok = self.ui.confirm(confirm)
                if ok:
                    self.gate.note_approval()
                prompt = f"The user {'APPROVED' if ok else 'DECLINED'}: {confirm}\n\n{self._shot()}"
                continue
            feedback = []
            for act in reply["actions"]:
                name, inp = act["name"], self._convert_input(act.get("input") or {})
                allowed, why = self.gate.check(name, inp)
                if not allowed:
                    feedback.append(f"{name}: {why or 'declined by the user'} Stopped this batch.")
                    break
                try:
                    kind, value = self.executor.run(name, inp)
                    feedback.append(f"{name}: {'ok' if kind == 'image' else value}")
                except ActionError as e:
                    feedback.append(f"{name}: FAILED ({e}); stopped this batch.")
                    break
                except Exception as e:
                    feedback.append(f"{name}: FAILED ({type(e).__name__}: {e}); stopped this batch.")
                    break
            fn = getattr(self.ui, "pending_feedback", None)
            said = fn() if fn else ""
            if reply.get("done") and not reply["actions"] and not said:
                return say or "done"
            extra = f"\n\nThe user just said (while you were working): {said}\nAdjust your plan to this." if said else ""
            prompt = ("Results:\n" + "\n".join(feedback or ["(no actions)"]) + extra + "\n\n" + self._shot())
        self.ui.say(f"I stopped after {self.cfg.max_steps} steps. Tell me how to continue.")
        return "step-limit"

    # Coordinate hooks: identity here; the Ollama backend maps 0-1000 grids to screenshot pixels.
    def _convert_xy(self, xy):
        return xy

    def _convert_input(self, inp: dict) -> dict:
        if not isinstance(inp, dict):
            return {}
        out = dict(inp)
        for key in ("coordinate", "start_coordinate"):
            v = out.get(key)
            if isinstance(v, (list, tuple)) and len(v) == 2:
                out[key] = list(self._convert_xy(v))
        return out
