"""Chuyển sự kiện phím của Tk thành chuỗi phím chuẩn của CAL."""
from __future__ import annotations

import re
import tkinter as tk
from typing import Any

from cal.core.keybinds import KeyParseError, parse_key

# Bit trong event.state (X11). Lock (Caps) = 0x2 và NumLock = 0x10 cố ý bị bỏ qua.
_SHIFT, _CONTROL, _ALT = 0x1, 0x4, 0x8

_IGNORED = {
    "Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R",
    "Meta_L", "Meta_R", "Super_L", "Super_R", "Caps_Lock", "Num_Lock",
    "Scroll_Lock", "ISO_Level3_Shift", "Mode_switch",
}
_KEYSYM_TO_NAME = {
    "Return": "Enter", "KP_Enter": "Enter", "Escape": "Escape",
    "Delete": "Delete", "BackSpace": "Backspace", "Tab": "Tab",
    "ISO_Left_Tab": "Tab", "space": "Space", "Up": "Up", "Down": "Down",
    "Left": "Left", "Right": "Right", "Home": "Home", "End": "End",
    "Prior": "PageUp", "Next": "PageDown",
}
_FKEY = re.compile(r"F(?:[1-9]|1[0-2])$")
_TEXT_CLASSES = {"Entry", "Text", "TEntry", "Spinbox", "TSpinbox", "TCombobox"}


def event_to_spec(event: Any) -> str | None:
    """Sự kiện KeyPress -> 'Ctrl+Shift+P'. None nếu không phải phím CAL hỗ trợ
    (phím bổ trợ đứng một mình, ký hiệu, F13+, ...)."""
    keysym = event.keysym
    if keysym in _IGNORED:
        return None
    name = _KEYSYM_TO_NAME.get(keysym)
    if name is None:
        if len(keysym) == 1 and keysym.isascii() and keysym.isalnum():
            name = keysym.upper()
        elif _FKEY.match(keysym):
            name = keysym
        else:
            return None
    state = event.state
    mods = []
    if state & _CONTROL:
        mods.append("Ctrl")
    if state & _ALT:
        mods.append("Alt")
    if state & _SHIFT:
        mods.append("Shift")
    try:
        return parse_key("+".join(mods + [name]))
    except KeyParseError:
        return None


def is_text_input(widget: Any) -> bool:
    if widget is None:
        return False
    try:
        return widget.winfo_class() in _TEXT_CLASSES
    except tk.TclError:
        return False


def should_dispatch(spec: str, in_text_input: bool) -> bool:
    """Khi đang gõ chữ, chỉ để lệnh chạy nếu phím không phải ký tự gõ thường."""
    if not in_text_input:
        return True
    *mods, key = spec.split("+")
    if "Ctrl" in mods or "Alt" in mods:
        return True
    return key == "Escape" or bool(_FKEY.match(key))