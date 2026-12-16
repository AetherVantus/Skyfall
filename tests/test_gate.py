from skyfall.config import Config
from skyfall.gate import Gate
from skyfall.screen import ScreenMap
from skyfall.uia import Target
from tests.test_core import FakeUI


class UIA:
    def __init__(self, under=None, focus=None, available=True):
        self.under, self.focus, self.available = under, focus, available

    def at_point(self, x, y):
        return self.under

    def focused(self):
        return self.focus


class Scr:
    map = ScreenMap(0, 0, 1920, 1080, 1366, 768)


def gate(uia, approve=True, mode="auto"):
    cfg = Config()
    cfg.mode = mode
    ui = FakeUI(approve)
    return Gate(cfg, ui, Scr(), cursor=lambda: (5, 5), uia_factory=lambda: uia), ui


def test_target_risky_names():
    assert Target(["Send"]).risky_name == "Send"
    assert Target(["Inbox", "Delete"]).risky_name == "Delete"
    assert Target(["Reply"]).risky_name is None
    assert Target(["x" * 61 + " send"]).risky_name is None  # long text is content, not a button


def test_send_button_click_asks_and_can_be_declined():
    g, ui = gate(UIA(under=Target(["Send"])), approve=False)
    ok, why = g.check("left_click", {"coordinate": [100, 100]})
    assert not ok and "draft" in why and ui.asked == ['click "Send"']


def test_recent_model_approval_skips_second_prompt_once():
    g, ui = gate(UIA(under=Target(["Send"])), approve=False)
    g.note_approval()
    assert g.check("left_click", {"coordinate": [1, 1]}) == (True, "")
    assert ui.asked == []
    ok, _ = g.check("left_click", {"coordinate": [1, 1]})   # approval used up
    assert not ok


def test_plain_click_passes():
    g, ui = gate(UIA(under=Target(["File name box"])))
    assert g.check("left_click", {"coordinate": [1, 1]}) == (True, "")
    assert ui.asked == []


def test_enter_on_focused_send_button_asks():
    g, ui = gate(UIA(focus=Target(["Send"])), approve=True)
    assert g.check("key", {"text": "Return"}) == (True, "")
    assert ui.asked == ['press enter on "Send"']


def test_password_field_blocks_typing_even_when_approving():
    g, ui = gate(UIA(focus=Target(["Password"], is_password=True)), approve=True)
    ok, why = g.check("type", {"text": "hunter2"})
    assert not ok and "password" in why.lower()


def test_strict_guard_when_uia_missing():
    g, ui = gate(UIA(available=False), approve=True)
    g.uia.at_point = lambda x, y: None
    assert g.check("left_click", {"coordinate": [1, 1]})[0]
    assert ui.asked and "couldn't check" in ui.asked[0]


def test_guide_mode_never_prompts():
    g, ui = gate(UIA(under=Target(["Send"])), mode="guide")
    assert g.check("left_click", {"coordinate": [1, 1]}) == (True, "")
