"""The callbacks an agent uses to talk to the user interface (thread-safe in the Tk app)."""
from __future__ import annotations

from typing import Protocol


class UIBridge(Protocol):
    def status(self, text: str) -> None: ...
    def say(self, text: str) -> None: ...
    def show_draft(self, title: str, body: str) -> None: ...
    def confirm(self, summary: str) -> bool: ...
    def point_at(self, x: int, y: int, label: str) -> None: ...


class ConsoleUI:
    """Used by the command line (`python -m skyfall.cli`) and tests."""

    def __init__(self, auto_approve: bool = False):
        self.auto_approve = auto_approve

    def status(self, text: str) -> None:
        print(f"[..] {text}")

    def say(self, text: str) -> None:
        print(f"Skyfall: {text}")

    def show_draft(self, title: str, body: str) -> None:
        print(f"--- {title} ---\n{body}\n---")

    def confirm(self, summary: str) -> bool:
        if self.auto_approve:
            return True
        try:
            return input(f"Allow: {summary}? [y/N] ").strip().lower().startswith("y")
        except EOFError:
            return False

    def point_at(self, x: int, y: int, label: str) -> None:
        print(f"[point] ({x},{y}) {label}")

    def pending_feedback(self) -> str:
        return ""
