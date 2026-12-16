import json
import sys
from types import SimpleNamespace

import pytest


from skyfall import instant
from skyfall.agent_api import ApiAgent, toolset_entry, HALT_TEXT
from skyfall.agent_cli import parse_reply
from skyfall.config import Config, protect_secret, unprotect_secret
from skyfall.gate import Gate
from skyfall.uia import Target
from skyfall.keys import parse_combo, modifiers
from skyfall.safety import StopFlag, is_commit_key, looks_risky_text
from skyfall.screen import ScreenMap, resized_size, target_size


def test_resized_size_matches_docs_example_standard_tier():
    assert resized_size(1920, 1080, 1568, 1568) == (1456, 819)
    assert resized_size(1075, 1520, 1568, 1568) == (924, 1307)


def test_target_size_caps_width():
    w, h = target_size(2560, 1440, 1366)
    assert w == 1366 and h == 768


def test_screen_map_round_trip_and_clamp():
    m = ScreenMap(left=-1920, top=0, real_w=1920, real_h=1080, shot_w=1366, shot_h=768)
    assert m.to_screen(0, 0) == (-1920, 0)
    x, y = m.to_screen(683, 384)
    assert abs(x - (-960)) <= 1 and abs(y - 540) <= 1
    assert m.to_screen(99999, -5) == (-1920 + round(1365 * 1920 / 1366), 0)
    assert m.to_shot(*m.to_screen(500, 300)) == (500, 300)


def test_keys():
    assert parse_combo("ctrl+s") == ["ctrl", "s"]
    assert parse_combo("Return") == ["enter"]
    assert parse_combo("super+d") == ["win", "d"]
    assert parse_combo("ctrl+plus") == ["ctrl", "+"]
    assert parse_combo("alt+Tab") == ["alt", "tab"]
    assert modifiers("ctrl+shift") == ["ctrl", "shift"]
    assert is_commit_key(parse_combo("ctrl+Return"))
    assert not is_commit_key(parse_combo("ctrl+s"))


def test_risky_text():
    assert looks_risky_text("Send the email to Dana")
    assert not looks_risky_text("scroll a bit")


def test_instant_commands():
    assert instant.parse("scroll down") == [("scroll", {"scroll_direction": "down", "scroll_amount": 5})]
    assert instant.parse("Please press ctrl plus t") == [("key", {"text": "ctrl+t"})]
    assert instant.parse("open notepad") == [("open", {"target": "notepad"})]
    assert instant.parse("type Hello World") == [("type", {"text": "Hello World"})]
    assert instant.parse("draft a reply to the email from Sam") is None


def test_parse_reply_variants():
    r = parse_reply('```json\n{"say":"hi","actions":[{"name":"left_click","input":{"coordinate":[1,2]}}],"done":false}\n```')
    assert r["say"] == "hi" and r["actions"][0]["name"] == "left_click"
    r = parse_reply("Sure! {\"say\": \"done\", \"actions\": [], \"done\": true}")
    assert r["done"] is True
    r = parse_reply("no json here")
    assert r["done"] is True and r["actions"] == []
    r = parse_reply('{"actions": ["bad", {"name": "key", "input": {"text": "Return"}}]}')
    assert len(r["actions"]) == 1


def test_secret_round_trip_non_windows():
    s = protect_secret("sk-ant-test")
    assert s and "sk-ant-test" not in s
    assert unprotect_secret(s) == "sk-ant-test"


def test_config_save_load(tmp_path, monkeypatch):
    monkeypatch.setenv("SKYFALL_DATA", str(tmp_path))
    c = Config()
    c.mode = "bogus"
    c.max_steps = 9999
    c.save()
    c2 = Config.load()
    assert c2.mode == "auto" and c2.max_steps == 200


def test_guide_mode_disables_action_members():
    e = toolset_entry("guide")
    assert e["type"] == "computer_toolset_20260801"
    assert e["configs"]["left_click"] == {"enabled": False}
    assert "screenshot" not in e["configs"]
    assert "configs" not in toolset_entry("auto")


class FakeUI:
    def __init__(self, approve=True):
        self.approve = approve
        self.said, self.drafts, self.asked = [], [], []

    def status(self, t): pass
    def say(self, t): self.said.append(t)
    def show_draft(self, title, body): self.drafts.append((title, body))
    def confirm(self, s): self.asked.append(s); return self.approve
    def point_at(self, x, y, label): pass


class FakeExecutor:
    def __init__(self):
        self.ran = []

    def run(self, name, inp):
        self.ran.append(name)
        if name == "left_click" and inp.get("coordinate") == [0, 0]:
            from skyfall.executor import ActionError
            raise ActionError("boom")
        return "text", "OK"


class FakeUIA:
    available = True
    under = Target(["Body text"])
    focus = Target(["Message"])

    def at_point(self, x, y):
        return self.under

    def focused(self):
        return self.focus


def _block(name, inp, toolset="computer", bid="t1"):
    return SimpleNamespace(type="tool_use", name=name, input=inp, id=bid, toolset_name=toolset)


def make_agent(tmp_path, monkeypatch, mode="auto", approve=True):
    monkeypatch.setenv("SKYFALL_DATA", str(tmp_path))
    cfg = Config()
    cfg.mode = mode
    ui = FakeUI(approve)
    a = ApiAgent(cfg, ui, StopFlag())
    a.executor = FakeExecutor()
    a.gate = Gate(cfg, ui, a.screen, cursor=lambda: (1, 1), uia_factory=FakeUIA)
    return a, ui


def test_tool_results_echo_toolset_name(tmp_path, monkeypatch):
    a, ui = make_agent(tmp_path, monkeypatch)
    r = a._handle_tool(_block("left_click", {"coordinate": [5, 5]}), halted=False)
    assert r["toolset_name"] == "computer" and not r.get("is_error")
    r = a._handle_tool(_block("type", {"text": "x"}), halted=True)
    assert r["is_error"] and r["content"] == HALT_TEXT


def test_failed_action_is_error(tmp_path, monkeypatch):
    a, ui = make_agent(tmp_path, monkeypatch)
    r = a._handle_tool(_block("left_click", {"coordinate": [0, 0]}), halted=False)
    assert r["is_error"] and "boom" in r["content"]


def test_commit_key_needs_confirmation(tmp_path, monkeypatch):
    a, ui = make_agent(tmp_path, monkeypatch, approve=False)
    r = a._handle_tool(_block("key", {"text": "ctrl+Return"}), halted=False)
    assert r["is_error"] and ui.asked
    assert "key" not in a.executor.ran


def test_confirm_mode_asks_for_clicks_not_screenshots(tmp_path, monkeypatch):
    a, ui = make_agent(tmp_path, monkeypatch, mode="confirm", approve=True)
    a._handle_tool(_block("screenshot", {}), halted=False)
    assert ui.asked == []
    a._handle_tool(_block("left_click", {"coordinate": [3, 3]}), halted=False)
    assert len(ui.asked) == 1


def test_custom_tools(tmp_path, monkeypatch):
    a, ui = make_agent(tmp_path, monkeypatch, approve=False)
    r = a._handle_tool(_block("show_draft", {"title": "Reply", "body": "Subject: hi"}, toolset=None), halted=False)
    assert ui.drafts == [("Reply", "Subject: hi")] and "toolset_name" not in r
    r = a._handle_tool(_block("ask_user_confirmation", {"summary": "Send email"}, toolset=None), halted=False)
    assert r["content"] == "declined"


def test_request_kwargs_shape(tmp_path, monkeypatch):
    a, ui = make_agent(tmp_path, monkeypatch)
    kw = a._request_kwargs([])
    assert kw["model"] == "claude-opus-5-5"
    assert kw["thinking"] == {"type": "adaptive", "display": "updates"}
    assert kw["fallbacks"] == "default"
    assert "server-side-fallback-2026-07-01" in kw["betas"]
    a.cfg.speed = "fast"
    kw = a._request_kwargs([])
    assert kw["model"] == "claude-haiku-5-5" and kw["output_config"] == {"effort": "low"}
    assert "fallbacks" not in kw and "speed" not in kw
    a.cfg.speed, a.cfg.opus_fast_mode = "best", True
    assert a._request_kwargs([])["speed"] == "fast"
    a.cfg.speed, a.cfg.model, a.cfg.effort = "custom", "claude-sonnet-5-5", "high"
    kw = a._request_kwargs([])
    assert kw["model"] == "claude-sonnet-5-5" and "speed" not in kw
    json.dumps(kw["tools"])


@pytest.mark.skipif(sys.platform == "win32", reason="on Windows this really relaunches the process")
def test_privileges_noop_off_windows():
    from skyfall.privileges import ensure_not_admin
    assert ensure_not_admin() == "ok"


def test_resolve_engine(monkeypatch):
    from skyfall import voice
    monkeypatch.setattr(voice, "whisper_available", lambda: False)
    assert voice.resolve_engine("auto") == "voice-typing"
    monkeypatch.setattr(voice, "whisper_available", lambda: True)
    assert voice.resolve_engine("auto") == "whisper"
    assert voice.resolve_engine("off") == "off"


def test_old_engine_name_migrates(tmp_path, monkeypatch):
    monkeypatch.setenv("SKYFALL_DATA", str(tmp_path))
    (tmp_path / "settings.json").write_text('{"stt_engine": "windows"}')
    assert Config.load().stt_engine == "auto"


def test_parse_hotkey():
    from skyfall.winkeys import parse_hotkey, MOD_CONTROL, MOD_ALT, VK_SPACE
    assert parse_hotkey("<ctrl>+<space>") == (MOD_CONTROL, VK_SPACE)
    assert parse_hotkey("ctrl+alt+k") == (MOD_CONTROL | MOD_ALT, ord("K"))
    assert parse_hotkey("f9") == (0, 0x78)
    with pytest.raises(ValueError):
        parse_hotkey("ctrl+")


def test_redact_and_delete(tmp_path, monkeypatch):
    monkeypatch.setenv("SKYFALL_DATA", str(tmp_path))
    from skyfall.privacy import delete_local_data, redact_action
    assert redact_action({"text": "ctrl+s"}) == {"text": "ctrl+s"}
    assert redact_action({"text": "Dear Dana, the deck is attached"})["text"] == "<31 characters>"
    (tmp_path / "shots").mkdir()
    (tmp_path / "shots" / "a.png").write_bytes(b"x")
    (tmp_path / "last_utterance.wav").write_bytes(b"x")
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "skyfall.log.1").write_text("old")
    delete_local_data()
    assert not (tmp_path / "shots").exists() and not (tmp_path / "last_utterance.wav").exists()
    assert not (tmp_path / "logs" / "skyfall.log.1").exists()
