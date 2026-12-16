import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from PIL import Image

from skyfall.agent_ollama import OllamaAgent, ollama_available, uses_grid
from skyfall.config import Config
from skyfall.safety import StopFlag
from skyfall.screen import ScreenMap
from tests.test_core import FakeUI


@pytest.fixture
def fake_ollama():
    replies = [
        {"say": "Clicking Start", "actions": [{"name": "left_click", "input": {"coordinate": [500, 500]}}], "done": False},
        {"say": "Done", "actions": [], "done": True},
    ]
    seen = []

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"models": []}')

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            seen.append(body)
            reply = replies[min(len(seen) - 1, len(replies) - 1)]
            out = json.dumps({"message": {"role": "assistant", "content": json.dumps(reply)}}).encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}", seen
    srv.shutdown()


class RecExec:
    def __init__(self, screen):
        self.screen = screen
        self.ran = []

    def run(self, name, inp):
        self.ran.append((name, inp, self.screen.map.to_screen(*inp["coordinate"]) if "coordinate" in inp else None))
        return "text", "OK"


def test_uses_grid():
    assert uses_grid("qwen3-vl:8b", "auto")
    assert not uses_grid("qwen2.5vl:7b", "auto")
    assert uses_grid("llava", "grid")


def test_ollama_loop_with_grid_coordinates(tmp_path, monkeypatch, fake_ollama):
    url, seen = fake_ollama
    monkeypatch.setenv("SKYFALL_DATA", str(tmp_path))
    assert ollama_available(url)
    cfg = Config()
    cfg.ollama_url = url
    cfg.ollama_preset = "balanced"
    cfg.mode = "auto"
    ui = FakeUI()
    agent = OllamaAgent(cfg, ui, StopFlag())

    def shot():
        agent.screen.map = ScreenMap(0, 0, 1920, 1080, 1366, 768)
        return Image.new("RGB", (1366, 768)), agent.screen.map

    agent.screen.screenshot = shot
    agent.executor = RecExec(agent.screen)
    assert agent.run("open start") == "Done"
    name, inp, real = agent.executor.ran[0]
    assert name == "left_click" and inp["coordinate"] == [683.0, 384.0] and real == (960, 540)
    # only the newest screenshot is kept in the history
    assert sum(1 for m in seen[1]["messages"] if m.get("images")) == 1
    assert seen[0]["format"] == "json" and seen[0]["model"] == "qwen3-vl:8b"
    assert ui.said == ["Clicking Start", "Done"]


def test_ollama_unreachable_message(tmp_path, monkeypatch):
    monkeypatch.setenv("SKYFALL_DATA", str(tmp_path))
    cfg = Config()
    cfg.ollama_url = "http://127.0.0.1:9"
    ui = FakeUI()
    agent = OllamaAgent(cfg, ui, StopFlag())
    agent.screen.screenshot = lambda: (Image.new("RGB", (10, 10)), ScreenMap(0, 0, 10, 10, 10, 10))
    assert agent.run("hi") == "error"
    assert "Ollama" in ui.said[0]


def test_fallback_to_ollama(tmp_path, monkeypatch, fake_ollama):
    url, _ = fake_ollama
    monkeypatch.setenv("SKYFALL_DATA", str(tmp_path))
    import skyfall.agent_api as api
    import skyfall.agent_ollama as ol
    monkeypatch.setattr(api.ApiAgent, "run", lambda self, text: "error")
    monkeypatch.setattr(ol.OllamaAgent, "run", lambda self, text: f"local:{self.cfg.mode}")
    from skyfall.app import run_backend
    cfg = Config()
    cfg.ollama_url = url
    ui = FakeUI()
    assert run_backend(cfg, ui, StopFlag(), [], "x") == "local:confirm"
    assert "local model" in ui.said[0]
    cfg.fallback_to_ollama = False
    assert run_backend(cfg, FakeUI(), StopFlag(), [], "x") == "error"
