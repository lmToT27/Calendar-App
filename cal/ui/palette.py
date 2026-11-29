"""Command Palette nổi trên cửa sổ chính."""
from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from dataclasses import dataclass, field
from typing import Callable, Sequence

from cal.core.commands import CommandRegistry, SearchHit, merge_positions
from cal.ui.ctk import ctk

RESULT_LIMIT = 8
ROW_HEIGHT = 48


def highlighted_segments(
    title: str,
    positions: Sequence[int],
) -> list[tuple[str, bool]]:
    """Chia title thành các đoạn ``(text, matched)`` để UI tô đậm."""
    valid = sorted({position for position in positions if 0 <= position < len(title)})
    spans = merge_positions(valid)
    segments: list[tuple[str, bool]] = []
    cursor = 0
    for start, end in spans:
        if cursor < start:
            segments.append((title[cursor:start], False))
        segments.append((title[start:end], True))
        cursor = end
    if cursor < len(title):
        segments.append((title[cursor:], False))
    return segments


@dataclass
class PaletteState:
    """Trạng thái độc lập UI của palette, dùng được trong unit test."""

    registry: CommandRegistry
    limit: int = RESULT_LIMIT
    excluded_ids: frozenset[str] = frozenset()
    query: str = ""
    hits: list[SearchHit] = field(default_factory=list, init=False)
    selected_index: int = field(default=0, init=False)

    def __post_init__(self) -> None:
        self.update_query(self.query)

    @property
    def selected(self) -> SearchHit | None:
        if not self.hits:
            return None
        return self.hits[self.selected_index]

    def update_query(self, query: str) -> None:
        self.query = query
        search_limit = self.limit + len(self.excluded_ids)
        self.hits = [
            hit for hit in self.registry.search(query, search_limit)
            if hit.command.id not in self.excluded_ids
        ][:self.limit]
        self.selected_index = 0

    def move(self, direction: int) -> SearchHit | None:
        if not self.hits:
            return None
        self.selected_index = (self.selected_index + direction) % len(self.hits)
        return self.selected

    def select(self, index: int) -> SearchHit | None:
        if not 0 <= index < len(self.hits):
            return None
        self.selected_index = index
        return self.selected


class CommandPalette(ctk.CTkToplevel):
    """Cửa sổ tìm và chạy lệnh bằng bàn phím hoặc chuột."""

    def __init__(
        self,
        master,
        *,
        registry: CommandRegistry,
        on_execute: Callable[[str], None],
        on_close: Callable[[], None],
    ):
        super().__init__(master)
        self._master = master
        self._registry = registry
        self._on_execute = on_execute
        self._on_close_callback = on_close
        self._closed = False
        self._state = PaletteState(
            registry,
            excluded_ids=frozenset({"app.palette"}),
        )

        self.title("Command Palette")
        self.geometry("680x460")
        self.minsize(480, 300)
        self.resizable(True, False)
        self.transient(master)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(
            self,
            text="Command Palette",
            font=ctk.CTkFont(size=19, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=20, pady=(18, 8))

        self.query_var = tk.StringVar()
        self.entry = ctk.CTkEntry(
            self,
            textvariable=self.query_var,
            placeholder_text="Nhập tên lệnh…",
            height=40,
            font=ctk.CTkFont(size=14),
        )
        self.entry.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 12))

        self.canvas = tk.Canvas(
            self,
            background="#242424",
            highlightthickness=0,
            height=RESULT_LIMIT * ROW_HEIGHT,
            cursor="hand2",
        )
        self.canvas.grid(row=2, column=0, sticky="nsew", padx=20)

        ctk.CTkLabel(
            self,
            text="↑↓ chọn  ·  Enter chạy  ·  Esc đóng",
            text_color=("#666666", "#a0a0a0"),
            anchor="w",
        ).grid(row=3, column=0, sticky="ew", padx=20, pady=(10, 14))

        self._normal_font = tkfont.nametofont("TkDefaultFont").copy()
        self._normal_font.configure(size=12)
        self._bold_font = self._normal_font.copy()
        self._bold_font.configure(weight="bold")
        self._key_font = self._normal_font.copy()
        self._key_font.configure(size=10)

        self.query_var.trace_add("write", self._query_changed)
        self._enable_input_methods()
        self.entry.bind("<Up>", self._move_up)
        self.entry.bind("<Down>", self._move_down)
        self.entry.bind("<Return>", self._execute_from_key)
        self.entry.bind("<KP_Enter>", self._execute_from_key)
        self.entry.bind("<Escape>", self._close_from_key)
        self.canvas.bind("<Configure>", lambda _event: self._draw())
        self.canvas.bind("<Motion>", self._on_pointer_move)
        self.canvas.bind("<Button-1>", self._on_click)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(0, self._activate)

    def focus_search(self) -> None:
        self.lift()
        self.entry.focus_set()
        self.entry.select_range(0, "end")

    def _activate(self) -> None:
        if not self.winfo_exists():
            return
        self._center_over_master()
        self.focus_search()
        self._draw()

    def _enable_input_methods(self) -> None:
        """Bật XIM để bộ gõ như Fcitx có thể composition trong Entry."""
        try:
            self.tk.call("tk", "useinputmethods", True)
        except tk.TclError:
            # Một số Tk/platform không cung cấp subcommand này; Entry vẫn dùng
            # cơ chế nhập mặc định của nền tảng.
            pass

    def _center_over_master(self) -> None:
        self.update_idletasks()
        master_width = max(self._master.winfo_width(), 480)
        width = min(max(master_width - 100, 480), 720)
        height = self.winfo_height()
        x = self._master.winfo_rootx() + (master_width - width) // 2
        y = self._master.winfo_rooty() + max(
            30, (self._master.winfo_height() - height) // 3)
        self.geometry(f"{width}x{height}+{x}+{y}")

    def _query_changed(self, *_args) -> None:
        self._state.update_query(self.query_var.get())
        self._draw()

    def _move_up(self, _event: tk.Event) -> str:
        self._state.move(-1)
        self._draw()
        return "break"

    def _move_down(self, _event: tk.Event) -> str:
        self._state.move(1)
        self._draw()
        return "break"

    def _execute_from_key(self, _event: tk.Event) -> str:
        self._activate_selected()
        return "break"

    def _close_from_key(self, _event: tk.Event) -> str:
        self.close()
        return "break"

    def _row_at(self, y: int) -> int | None:
        index = y // ROW_HEIGHT
        return index if 0 <= index < len(self._state.hits) else None

    def _on_pointer_move(self, event: tk.Event) -> None:
        index = self._row_at(event.y)
        if index is not None and index != self._state.selected_index:
            self._state.select(index)
            self._draw()

    def _on_click(self, event: tk.Event) -> None:
        index = self._row_at(event.y)
        if index is None:
            return
        self._state.select(index)
        self._activate_selected()

    def _activate_selected(self) -> None:
        selected = self._state.selected
        if selected is None:
            return
        command_id = selected.command.id
        self.close()
        self._master.after_idle(lambda: self._on_execute(command_id))

    def _draw(self) -> None:
        if not self.winfo_exists():
            return
        self.canvas.delete("all")
        width = max(self.canvas.winfo_width(), 1)
        if not self._state.hits:
            self.canvas.create_text(
                16,
                24,
                anchor="w",
                text="Không tìm thấy lệnh",
                fill="#a0a0a0",
                font=self._normal_font,
            )
            return

        for index, hit in enumerate(self._state.hits):
            top = index * ROW_HEIGHT
            selected = index == self._state.selected_index
            if selected:
                self.canvas.create_rectangle(
                    0, top, width, top + ROW_HEIGHT,
                    fill="#1f6aa5", outline="",
                )
            title_x = 16
            title_y = top + ROW_HEIGHT // 2
            for text, matched in highlighted_segments(
                hit.command.title, hit.positions,
            ):
                font = self._bold_font if matched else self._normal_font
                color = "#ffffff" if selected or matched else "#ededed"
                self.canvas.create_text(
                    title_x,
                    title_y,
                    anchor="w",
                    text=text,
                    fill=color,
                    font=font,
                )
                title_x += font.measure(text)

            keys = ", ".join(self._registry.keys_for(hit.command.id))
            if keys:
                self.canvas.create_text(
                    width - 16,
                    title_y,
                    anchor="e",
                    text=keys,
                    fill="#ffffff" if selected else "#a0a0a0",
                    font=self._key_font,
                )

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self.destroy()
        self._on_close_callback()
