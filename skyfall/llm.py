"""One-shot JSON answers from whichever brain is configured (used by the submittal builder)."""
from __future__ import annotations

import json
import logging
import subprocess
import sys
import urllib.error
import urllib.request

log = logging.getLogger("skyfall.llm")


class NoModel(RuntimeError):
    pass


def ask_json(cfg, system: str, user: str, schema: dict) -> dict:
    errors = []
    order = [cfg.backend]
    if cfg.backend != "ollama" and cfg.fallback_to_ollama:
        order.append("ollama")
    for backend in order:
        try:
            if backend == "anthropic-api":
                return _api(cfg, system, user, schema)
            if backend == "claude-code-cli":
                return _cli(cfg, system, user, schema)
            if backend == "ollama":
                return _ollama(cfg, system, user, schema)
        except Exception as e:  # try the next backend
            log.warning("%s failed: %s", backend, e)
            errors.append(f"{backend}: {e}")
    raise NoModel("; ".join(errors) or "no model configured")


def _api(cfg, system, user, schema) -> dict:
    import anthropic
    client = anthropic.Anthropic(api_key=cfg.api_key) if cfg.api_key else anthropic.Anthropic()
    # Planning documents is worth the best model, whatever the click-speed preset is.
    model, effort = ("claude-opus-5-5", "medium") if cfg.speed != "custom" else (cfg.model, cfg.effort)
    with client.messages.stream(
        model=model,
        max_tokens=32000,
        system=system,
        messages=[{"role": "user", "content": user}],
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
    ) as stream:
        msg = stream.get_final_message()
    if msg.stop_reason == "refusal":
        raise RuntimeError("Claude declined this request")
    text = next(b.text for b in msg.content if b.type == "text")
    return json.loads(text)


def _cli(cfg, system, user, schema) -> dict:
    from skyfall.agent_cli import find_claude, parse_reply
    exe = find_claude(cfg.claude_cli_path)
    if not exe:
        raise RuntimeError("Claude Code not found")
    prompt = (f"{user}\n\nReply with ONE JSON object only, matching this JSON schema:\n{json.dumps(schema)}")
    flags = 0x08000000 if sys.platform == "win32" else 0
    proc = subprocess.run([exe, "-p", "--output-format", "json", "--append-system-prompt", system],
                          input=prompt, capture_output=True, text=True, encoding="utf-8", timeout=900,
                          creationflags=flags)
    data = json.loads(proc.stdout)
    if data.get("is_error"):
        raise RuntimeError(str(data.get("result"))[:200])
    obj = parse_reply(str(data.get("result", "")))
    obj.pop("actions", None)
    return obj


def _ollama(cfg, system, user, schema) -> dict:
    body = json.dumps({
        "model": cfg.effective_ollama_model(),
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "stream": False, "format": schema, "options": {"temperature": 0, "num_ctx": 32768},
    }).encode()
    req = urllib.request.Request(cfg.ollama_url.rstrip("/") + "/api/chat", data=body,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            data = json.loads(r.read().decode("utf-8"))
    except (urllib.error.URLError, OSError) as e:
        raise RuntimeError(f"Ollama unreachable: {e}")
    return json.loads(data["message"]["content"])
