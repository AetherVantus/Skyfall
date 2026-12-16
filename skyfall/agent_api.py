"""Claude API backend: the computer use toolset (computer_toolset_20260801) on the Messages API.

Loop: send request + screenshot -> Claude returns member tool calls (often a batch) ->
we gate and run each one in order -> return one tool_result per call -> repeat.
"""
from __future__ import annotations

import logging
import time

from skyfall.executor import ActionError, Executor
from skyfall.prompts import system_prompt
from skyfall.gate import READ_ONLY as READ_ONLY_MEMBERS, Gate, describe_action  # noqa: F401
from skyfall.safety import StopFlag
from skyfall.screen import Screen, image_block

log = logging.getLogger("skyfall.api")

HALT_TEXT = "Not executed: an earlier computer action in this turn failed."
ALL_MEMBERS = [
    "screenshot", "zoom", "left_click", "right_click", "middle_click", "double_click", "triple_click",
    "left_click_drag", "mouse_move", "left_mouse_down", "left_mouse_up", "cursor_position",
    "scroll", "type", "key", "hold_key", "wait",
]

CUSTOM_TOOLS = [
    {
        "name": "tell_user",
        "description": "Show (and optionally speak) a short message to the user: progress, an answer, "
                       "or a question. Keep it to one or two sentences.",
        "input_schema": {
            "type": "object",
            "properties": {"message": {"type": "string"}},
            "required": ["message"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "show_draft",
        "description": "Show a draft (email, reply, message, document text) in a window where the user can "
                       "read, edit, copy it, or ask Skyfall to type it. Use for every email you write.",
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "e.g. 'Reply to Dana: project update'"},
                "body": {"type": "string", "description": "The full text. For emails start with 'Subject: ...'."},
            },
            "required": ["title", "body"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "ask_user_confirmation",
        "description": "Ask the user to approve a consequential step (send, submit, delete, pay, post, "
                       "change settings) BEFORE doing it. Returns 'approved' or 'declined'.",
        "input_schema": {
            "type": "object",
            "properties": {"summary": {"type": "string", "description": "One line: what you are about to do."}},
            "required": ["summary"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "read_project_file",
        "description": "Read the text of a reference document in the active project (PDF or text). "
                       "Use the exact file name from the project's document list.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "first_page": {"type": "integer", "description": "1-based; 1 for the start"},
            },
            "required": ["name", "first_page"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "point_at",
        "description": "Highlight a spot on the user's screen (in screenshot pixels) with a label, "
                       "to show them where to click. Mainly for guide mode.",
        "input_schema": {
            "type": "object",
            "properties": {
                "x": {"type": "integer"},
                "y": {"type": "integer"},
                "label": {"type": "string"},
            },
            "required": ["x", "y", "label"],
            "additionalProperties": False,
        },
        "strict": True,
    },
]


def read_project_file(cfg, name: str, first_page: int = 1, chunk_pages: int = 20) -> str:
    from skyfall.projects import get_project, read_text
    project = get_project(cfg.active_project)
    if project is None:
        return "No project is active. Ask the user which project to use."
    path = project.find_file(name)
    if path is None:
        return f"No file named {name!r} in project {project.name}."
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader
        try:
            reader = PdfReader(str(path))
        except Exception as e:
            return f"Couldn't open {path.name}: {type(e).__name__}"
        start = max(1, first_page)
        end = min(len(reader.pages), start + chunk_pages - 1)
        parts = [f"{path.name}: pages {start}-{end} of {len(reader.pages)}"]
        for i in range(start - 1, end):
            parts.append(f"[page {i + 1}]\n{reader.pages[i].extract_text() or ''}")
        if end < len(reader.pages):
            parts.append(f"(More pages: call again with first_page={end + 1}.)")
        return "\n".join(parts)[:60000]
    return read_text(path, max_chars=60000)


def toolset_entry(mode: str) -> dict:
    entry: dict = {"type": "computer_toolset_20260801"}
    if mode == "guide":
        entry["configs"] = {m: {"enabled": False} for m in ALL_MEMBERS if m not in READ_ONLY_MEMBERS}
    return entry


class ApiAgent:
    def __init__(self, cfg, ui, stop: StopFlag, history: list[str] | None = None):
        self.cfg = cfg
        self.ui = ui
        self.stop = stop
        self.history = history if history is not None else []
        self.screen = Screen(max_width=cfg.screenshot_max_width, monitor=cfg.monitor)
        self.executor = Executor(self.screen, stop, dry_run=(cfg.mode == "guide"),
                                 log=lambda *a: log.info("%s", a))
        self.gate = Gate(cfg, ui, self.screen, cursor=lambda: tuple(self.executor.pg.position()))
        self._client = None
        from skyfall.prompts import project_context
        self._system = system_prompt(cfg.mode, cfg.user_notes, project_context(cfg))  # fixed per request: cacheable

    @property
    def client(self):
        if self._client is None:
            import anthropic
            key = self.cfg.api_key
            # With no key saved, the SDK falls back to ANTHROPIC_API_KEY or an `ant auth login` profile.
            self._client = anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()
        return self._client

    # ------------------------------------------------------------------
    def _request_kwargs(self, messages):
        betas = ["thinking-display-updates-2026-08-18"]
        model, effort = self.cfg.effective_model()
        kwargs = dict(
            model=model,
            max_tokens=32000,
            system=self._system,
            thinking={"type": "adaptive", "display": "updates"},
            output_config={"effort": effort},
            tools=[toolset_entry(self.cfg.mode), *CUSTOM_TOOLS],
            cache_control={"type": "ephemeral"},
            messages=messages,
        )
        if self.cfg.opus_fast_mode and model == "claude-opus-5-5":
            kwargs["speed"] = "fast"
        if self.cfg.server_fallbacks and model in ("claude-opus-5-5", "claude-sonnet-5-5"):
            betas.append("server-side-fallback-2026-07-01")
            kwargs["fallbacks"] = "default"
        kwargs["betas"] = betas
        return kwargs

    def _first_message(self, request: str):
        img, _ = self.screen.screenshot()
        context = ""
        if self.history:
            context = "Earlier today you helped with:\n- " + "\n- ".join(self.history[-5:]) + "\n\n"
        return {
            "role": "user",
            "content": [
                {"type": "text", "text": f"{context}The user said: {request}\n\nCurrent screen:"},
                image_block(img),
            ],
        }

    def run(self, request: str) -> str:
        import anthropic

        messages = [self._first_message(request)]
        last_text = ""
        for step in range(self.cfg.max_steps):
            if self.stop.is_set():
                self.ui.say("Stopped.")
                return "stopped"
            self.ui.status("Thinking..." if step == 0 else f"Working (step {step + 1})...")
            try:
                with self.client.beta.messages.stream(**self._request_kwargs(messages)) as stream:
                    response = stream.get_final_message()
            except anthropic.AuthenticationError:
                self.ui.say("Claude rejected the API key. Open Settings and paste a valid key.")
                return "error"
            except anthropic.RateLimitError:
                self.ui.say("Claude is rate limiting this key right now. Try again in a minute.")
                return "error"
            except anthropic.APIStatusError as e:
                self.ui.say(f"Claude API error {e.status_code}: {e.message[:200]}")
                return "error"
            except anthropic.APIConnectionError:
                self.ui.say("Could not reach the Claude API. Check the internet connection or proxy.")
                return "error"

            if response.stop_reason == "refusal":
                self.ui.say("Claude declined this request.")
                return "refused"

            messages.append({"role": "assistant", "content": response.content})
            results = []
            halted = False
            last_computer = None  # (member name, result) of the last computer action in this batch
            for block in response.content:
                btype = getattr(block, "type", None)
                if btype == "thinking" and getattr(block, "thinking", ""):
                    self.ui.status(block.thinking.strip()[:200])
                elif btype == "text" and block.text.strip():
                    last_text = block.text.strip()
                    self.ui.say(last_text)
                elif btype == "tool_use":
                    results.append(self._handle_tool(block, halted))
                    if getattr(block, "toolset_name", None) == "computer":
                        last_computer = (block.name, results[-1])
                        if results[-1].get("is_error"):
                            halted = True
            self._attach_fresh_screenshot(last_computer)

            feedback = self._feedback()
            if not results and not feedback:
                if response.stop_reason == "max_tokens":
                    self.ui.say("The reply was cut off. Try a shorter request.")
                return last_text or "done"
            if feedback:
                results.append({"type": "text", "text": f"The user just said (while you were working): {feedback}\n"
                                                        "Adjust your plan to this right away."})
            messages.append({"role": "user", "content": results})

        self.ui.say(f"I stopped after {self.cfg.max_steps} steps. Tell me how to continue.")
        return "step-limit"

    def _attach_fresh_screenshot(self, last) -> None:
        """If a batch ended with an action rather than a look, attach the new screen to its result.
        Saves a full round trip: Claude sees the outcome without asking for a screenshot."""
        if not last or self.stop.is_set():
            return
        name, result = last
        if name in ("screenshot", "zoom") or result.get("is_error") or self.cfg.mode == "guide":
            return
        time.sleep(0.35)  # let the UI settle
        try:
            img, _ = self.screen.screenshot()
        except Exception:
            return
        content = result.get("content")
        if isinstance(content, list):
            content.append({"type": "text", "text": "Screen after this batch:"})
            content.append(image_block(img))

    def _feedback(self) -> str:
        fn = getattr(self.ui, "pending_feedback", None)
        return fn() if fn else ""

    # ------------------------------------------------------------------
    def _handle_tool(self, block, halted: bool) -> dict:
        name, inp, tid = block.name, dict(block.input or {}), block.id
        toolset = getattr(block, "toolset_name", None)

        if toolset == "computer":
            base = {"type": "tool_result", "tool_use_id": tid, "toolset_name": "computer"}
            if halted or self.stop.is_set():
                return {**base, "is_error": True, "content": HALT_TEXT}
            allowed, why = self._gate(name, inp)
            if not allowed:
                return {**base, "is_error": True, "content": why or "The user declined this action."}
            try:
                kind, value = self.executor.run(name, inp)
            except ActionError as e:
                return {**base, "is_error": True, "content": str(e)}
            except Exception as e:  # pyautogui failsafe, OS errors
                log.exception("action failed")
                return {**base, "is_error": True, "content": f"{type(e).__name__}: {e}"}
            if kind == "image":
                return {**base, "content": [image_block(value)]}
            return {**base, "content": [{"type": "text", "text": value}]}

        base = {"type": "tool_result", "tool_use_id": tid}
        if name == "tell_user":
            self.ui.say(str(inp.get("message", "")))
            return {**base, "content": "shown"}
        if name == "show_draft":
            self.ui.show_draft(str(inp.get("title", "Draft")), str(inp.get("body", "")))
            return {**base, "content": "Draft shown to the user."}
        if name == "ask_user_confirmation":
            ok = self.ui.confirm(str(inp.get("summary", "")))
            if ok:
                self.gate.note_approval()
            return {**base, "content": "approved" if ok else "declined"}
        if name == "read_project_file":
            return {**base, "content": read_project_file(self.cfg, str(inp.get("name", "")),
                                                         int(inp.get("first_page", 1) or 1))}
        if name == "point_at":
            m = self.screen.map
            if m is None:
                self.screen.screenshot()
                m = self.screen.map
            x, y = m.to_screen(inp.get("x", 0), inp.get("y", 0))
            self.ui.point_at(x, y, str(inp.get("label", "")))
            return {**base, "content": "shown"}
        return {**base, "is_error": True, "content": f"Unknown tool {name}"}

    def _gate(self, name: str, inp: dict) -> tuple[bool, str]:
        return self.gate.check(name, inp)
