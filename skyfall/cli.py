"""Command line: `python -m skyfall.cli "summarize the email on screen" [--guide] [--yes]`."""
from __future__ import annotations

import argparse

from skyfall.config import Config
from skyfall.safety import KillSwitch, StopFlag
from skyfall.screen import enable_dpi_awareness
from skyfall.ui_bridge import ConsoleUI


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="skyfall", description="Skyfall voice and screen agent (text mode)")
    p.add_argument("request", help="what you want done")
    p.add_argument("--guide", action="store_true", help="look and explain only; never click or type")
    p.add_argument("--confirm", action="store_true", help="ask before every action")
    p.add_argument("--yes", action="store_true", help="auto-approve confirmations (careful)")
    p.add_argument("--backend", choices=["anthropic-api", "claude-code-cli"])
    p.add_argument("--model")
    a = p.parse_args(argv)

    enable_dpi_awareness()
    cfg = Config.load()
    if a.guide:
        cfg.mode = "guide"
    elif a.confirm:
        cfg.mode = "confirm"
    if a.backend:
        cfg.backend = a.backend
    if a.model:
        cfg.model = a.model
    stop = StopFlag()
    KillSwitch(stop.set).start()
    ui = ConsoleUI(auto_approve=a.yes)
    if cfg.backend == "claude-code-cli":
        from skyfall.agent_cli import CliAgent as Agent
    else:
        from skyfall.agent_api import ApiAgent as Agent
    result = Agent(cfg, ui, stop).run(a.request)
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
