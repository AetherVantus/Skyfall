from types import SimpleNamespace

from PIL import Image

from skyfall.screen import ScreenMap
from tests.test_core import make_agent


class FakeStream:
    def __init__(self, msg):
        self.msg = msg

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get_final_message(self):
        return self.msg


def test_mid_task_correction_reaches_claude(tmp_path, monkeypatch):
    a, ui = make_agent(tmp_path, monkeypatch)
    said = ["no, use the other file"]
    ui.pending_feedback = lambda: said.pop() if said else ""
    a.screen.screenshot = lambda: (Image.new("RGB", (20, 20)), ScreenMap(0, 0, 20, 20, 20, 20))
    replies = [
        SimpleNamespace(stop_reason="tool_use", content=[SimpleNamespace(
            type="tool_use", name="left_click", input={"coordinate": [5, 5]}, id="t1", toolset_name="computer")]),
        SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text="Switched files.")]),
    ]
    sent = []

    def stream(**kw):
        sent.append([dict(m) if isinstance(m, dict) else m for m in kw["messages"]])
        return FakeStream(replies[len(sent) - 1])

    a._client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(stream=stream)))
    assert a.run("open the report") == "Switched files."
    last_user = sent[1][-1]["content"]
    assert last_user[0]["type"] == "tool_result"
    assert last_user[-1]["type"] == "text" and "other file" in last_user[-1]["text"]


def test_screenshot_attached_after_action_batch(tmp_path, monkeypatch):
    a, ui = make_agent(tmp_path, monkeypatch)
    a.screen.screenshot = lambda: (Image.new("RGB", (20, 20)), ScreenMap(0, 0, 20, 20, 20, 20))
    monkeypatch.setattr("time.sleep", lambda s: None)
    result = {"type": "tool_result", "content": [{"type": "text", "text": "OK"}]}
    a._attach_fresh_screenshot(("left_click", result))
    assert result["content"][-1]["type"] == "image"
    assert result["content"][-1]["source"]["media_type"] == "image/jpeg"
    shot = {"type": "tool_result", "content": [{"type": "image"}]}
    a._attach_fresh_screenshot(("screenshot", shot))
    assert len(shot["content"]) == 1
