from types import SimpleNamespace

import pytest

from cal.ui.keymap import event_to_spec, is_text_input, should_dispatch

SHIFT, CAPS, CTRL, ALT, NUMLOCK = 0x1, 0x2, 0x4, 0x8, 0x10


def ev(keysym, state=0):
    return SimpleNamespace(keysym=keysym, state=state)


@pytest.mark.parametrize("keysym,state,expected", [
    ("n", 0, "N"), ("N", CAPS, "N"), ("n", NUMLOCK, "N"), ("N", SHIFT, "Shift+N"),
    ("P", CTRL | SHIFT, "Ctrl+Shift+P"), ("z", CTRL, "Ctrl+Z"),
    ("z", CTRL | CAPS, "Ctrl+Z"), ("Z", CTRL | SHIFT | CAPS, "Ctrl+Shift+Z"),
    ("Return", 0, "Enter"), ("KP_Enter", 0, "Enter"), ("BackSpace", 0, "Backspace"),
    ("Delete", 0, "Delete"), ("space", 0, "Space"), ("Prior", 0, "PageUp"),
    ("Next", 0, "PageDown"), ("F5", 0, "F5"), ("F12", CTRL, "Ctrl+F12"),
    ("1", 0, "1"), ("Left", ALT, "Alt+Left"), ("Tab", 0, "Tab"),
    ("ISO_Left_Tab", SHIFT, "Shift+Tab"), ("Escape", 0, "Escape"),
    ("q", CTRL | ALT | SHIFT, "Ctrl+Alt+Shift+Q"),
])
def test_event_to_spec(keysym, state, expected):
    assert event_to_spec(ev(keysym, state)) == expected


@pytest.mark.parametrize("keysym", [
    "Shift_L", "Control_L", "Alt_R", "Caps_Lock", "Num_Lock", "exclam",
    "F13", "eacute", "KP_1", "", "Super_L",
])
def test_ignored_keys(keysym):
    assert event_to_spec(ev(keysym)) is None


@pytest.mark.parametrize("spec,in_input,expected", [
    ("N", False, True), ("N", True, False), ("Shift+N", True, False),
    ("Delete", True, False), ("Left", True, False), ("Enter", True, False),
    ("Ctrl+Z", True, True), ("Alt+Left", True, True), ("Ctrl+Shift+P", True, True),
    ("Escape", True, True), ("F5", True, True), ("F1", False, True),
])
def test_should_dispatch(spec, in_input, expected):
    assert should_dispatch(spec, in_input) is expected


def test_is_text_input():
    assert is_text_input(None) is False
    assert is_text_input(SimpleNamespace(winfo_class=lambda: "Entry")) is True
    assert is_text_input(SimpleNamespace(winfo_class=lambda: "Text")) is True
    assert is_text_input(SimpleNamespace(winfo_class=lambda: "Frame")) is False