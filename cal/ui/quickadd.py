"""Natural-language Quick Add dialog with a live parser preview."""
from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass
from datetime import datetime, tzinfo
from typing import Callable

from cal.core.dateparser import ParseResult, Span, parse
from cal.core.models import Event
from cal.core.quickadd import QuickAddError, parse_result_to_event
from cal.ui.ctk import ctk


SPAN_COLORS = {
    "date": "#7dcfff",
    "time": "#bb9af7",
    "range": "#bb9af7",
    "duration": "#e0af68",
    "allday": "#9ece6a",
    "recur": "#f7768e",
}


def preview_text(result: ParseResult) -> str:
    """Return a compact, deterministic summary suitable for the live UI."""
    if result.start is None or result.end is None:
        return "Chưa nhận ra ngày hoặc giờ"
    if result.all_day:
        when = result.start.strftime("%d/%m/%Y · cả ngày")
    else:
        when = (
            f"{result.start:%d/%m/%Y · %H:%M}–"
            f"{result.end:%H:%M}"
        )
    if result.rrule:
        when += f" · {result.rrule}"
    return f"{result.title or '(chưa có tiêu đề)'}\n{when}"


def span_segments(text: str, spans: list[Span]) -> list[tuple[str, str | None]]:
    """Split input into `(text, kind)` segments for syntax highlighting."""
    segments: list[tuple[str, str | None]] = []
    cursor = 0
    for span in sorted(spans, key=lambda item: item.start):
        start = max(cursor, min(len(text), span.start))
        end = max(start, min(len(text), span.end))
        if cursor < start:
            segments.append((text[cursor:start], None))
        if start < end:
            segments.append((text[start:end], span.kind))
        cursor = end
    if cursor < len(text):
        segments.append((text[cursor:], None))
    return segments


@dataclass
class QuickAddState:
    text: str = ""
    now: datetime | None = None
    result: ParseResult | None = None

    def update(self, text: str) -> ParseResult:
        self.text = text
        self.result = parse(text, now=self.now)
        return self.result


class QuickAdd(ctk.CTkToplevel):
    def __init__(
        self,
        master,
        *,
        tz: tzinfo | None,
        on_save: Callable[[Event], None],
        on_close: Callable[[], None],
    ):
        super().__init__(master)
        self._tz = tz
        self._on_save = on_save
        self._on_close = on_close
        self._closed = False
        self._state = QuickAddState()

        self.title("Quick Add")
        self.geometry("680x260")
        self.minsize(520, 240)
        self.transient(master)
        self.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            self, text="Thêm nhanh", anchor="w",
            font=ctk.CTkFont(size=20, weight="bold"),
        ).grid(row=0, column=0, sticky="ew", padx=20, pady=(18, 8))

        self.text = tk.Text(
            self, height=2, wrap="word", font=("TkDefaultFont", 14),
            background="#242424", foreground="#ededed", insertbackground="white",
            relief="flat", padx=12, pady=10,
        )
        self.text.grid(row=1, column=0, sticky="ew", padx=20)
        for kind, color in SPAN_COLORS.items():
            self.text.tag_configure(kind, foreground=color)

        self.preview = ctk.CTkLabel(
            self, text="Nhập ví dụ: Họp với Tuấn thứ 6 15h", anchor="w",
            justify="left", text_color=("#555555", "#b0b0b0"),
        )
        self.preview.grid(row=2, column=0, sticky="ew", padx=20, pady=(12, 4))

        self.error = ctk.CTkLabel(
            self, text="", anchor="w", text_color="#e5534b")
        self.error.grid(row=3, column=0, sticky="ew", padx=20)

        hint = ctk.CTkLabel(
            self, text="Enter lưu  ·  Shift+Enter xuống dòng  ·  Esc đóng",
            anchor="w", text_color=("#666666", "#929292"),
        )
        hint.grid(row=4, column=0, sticky="ew", padx=20, pady=(8, 14))

        self.text.bind("<KeyRelease>", self._changed)
        self.text.bind("<Return>", self._submit_key)
        self.text.bind("<Escape>", self._close_key)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(0, self._activate)

    def _activate(self) -> None:
        if self.winfo_exists():
            self.grab_set()
            self.text.focus_set()

    def _changed(self, _event=None) -> None:
        value = self.text.get("1.0", "end-1c")
        result = self._state.update(value)
        self.preview.configure(text=preview_text(result))
        self.error.configure(text="")
        for kind in SPAN_COLORS:
            self.text.tag_remove(kind, "1.0", "end")
        for span in result.spans:
            self.text.tag_add(
                span.kind, f"1.0+{span.start}c", f"1.0+{span.end}c")

    def _submit_key(self, event: tk.Event) -> str | None:
        if event.state & 0x0001:  # Shift+Enter
            return None
        self._submit()
        return "break"

    def _close_key(self, _event: tk.Event) -> str:
        self.close()
        return "break"

    def _submit(self) -> None:
        result = self._state.update(self.text.get("1.0", "end-1c"))
        try:
            event = parse_result_to_event(result, self._tz)
        except QuickAddError as exc:
            self.error.configure(text=str(exc))
            return
        self._on_save(event)
        self.close()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()
        self._on_close()
