"""Cửa sổ chính của CAL."""
from __future__ import annotations

import logging
import sys
import tkinter as tk
import traceback

import customtkinter as ctk

from cal.core import paths
from cal.core.commands import Command, CommandRegistry, History
from cal.core.database import Database
from cal.ui.keymap import event_to_spec, is_text_input, should_dispatch
from cal.ui.views.timeline import Timeline

log = logging.getLogger(__name__)

STATUS_MS = 5000
ERROR_COLOR = "#e5534b"


class App(ctk.CTk):
    def __init__(self, db: Database, registry: CommandRegistry, history: History):
        super().__init__()
        self.db = db
        self.registry = registry
        self.history = history
        self._status_job: str | None = None

        self.title("CAL")
        self.geometry("1000x700")
        self.minsize(600, 400)
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self.main = ctk.CTkFrame(self)
        self.main.grid(row=0, column=0, sticky="nsew", padx=8, pady=(8, 0))
        self.main.grid_rowconfigure(0, weight=1)
        self.main.grid_columnconfigure(0, weight=1)
        self.timeline = Timeline(self.main, self.db)
        self.timeline.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)

        self.status = ctk.CTkLabel(self, text="", anchor="w")
        self.status.grid(row=1, column=0, sticky="ew", padx=12, pady=6)
        self._status_default_color = self.status.cget("text_color")

        self.registry.on_error = self._on_command_error
        self._register_commands()
        self._load_keybinds()

        self.bind("<KeyPress>", self._on_key)
        self.protocol("WM_DELETE_WINDOW", self.quit_app)

    # ---- trạng thái -----------------------------------------------------
    def set_status(self, text: str, *, error: bool = False, ms: int = STATUS_MS) -> None:
        if self._status_job is not None:
            self.after_cancel(self._status_job)
        self.status.configure(
            text=text, text_color=ERROR_COLOR if error else self._status_default_color)
        self._status_job = self.after(ms, self._clear_status)

    def _clear_status(self) -> None:
        self._status_job = None
        self.status.configure(text="")

    # ---- lệnh -----------------------------------------------------------
    def _register_commands(self) -> None:
        reg = self.registry
        reg.register(Command("app.quit", "Thoát CAL", self.quit_app, ("Ctrl+Q",)))
        reg.register(Command("edit.undo", "Hoàn tác", self._undo, ("Ctrl+Z",)))
        reg.register(Command("edit.redo", "Làm lại", self._redo,
                             ("Ctrl+Shift+Z", "Ctrl+Y")))
        reg.register(Command("help.shortcuts", "Xem phím tắt", self._show_shortcuts, ("F1",)))
        reg.register(Command("debug.error", "Gây lỗi thử (debug)", self._debug_error))

    def _load_keybinds(self) -> None:
        result = self.registry.load_keybinds_file(paths.config_dir() / "keybinds.json")
        if result.errors:
            extra = (f" (+{len(result.errors) - 1} lỗi khác, xem log)"
                     if len(result.errors) > 1 else "")
            self.set_status(f"keybinds.json: {result.errors[0]}{extra}",
                            error=True, ms=15000)

    def _undo(self) -> None:
        action = self.history.undo()
        self.set_status("Không có gì để hoàn tác" if action is None
                        else f"Đã hoàn tác: {action.label}")

    def _redo(self) -> None:
        action = self.history.redo()
        self.set_status("Không có gì để làm lại" if action is None
                        else f"Đã làm lại: {action.label}")

    def _show_shortcuts(self) -> None:
        parts = [f"{', '.join(self.registry.keys_for(c.id))}: {c.title}"
                 for c in self.registry.commands() if self.registry.keys_for(c.id)]
        self.set_status("   ·   ".join(parts), ms=12000)

    def _debug_error(self) -> None:
        raise RuntimeError("Lỗi thử nghiệm")

    def quit_app(self) -> None:
        if self._status_job is not None:
            self.after_cancel(self._status_job)
            self._status_job = None
        self.destroy()

    def _on_command_error(self, cmd: Command, exc: Exception) -> None:
        self.set_status(f"{cmd.title}: {exc}", error=True)

    # ---- phím -----------------------------------------------------------
    def _focused_widget(self) -> tk.Misc | None:
        try:
            return self.focus_get()
        except (KeyError, tk.TclError):
            return None

    def _on_key(self, event: tk.Event) -> str | None:
        spec = event_to_spec(event)
        if spec is None:
            return None
        if not should_dispatch(spec, is_text_input(self._focused_widget())):
            return None
        cmd = self.registry.find_by_key(spec)
        if cmd is None:
            return None
        self.registry.run(cmd.id)
        return "break"

    # ---- lỗi bất ngờ trong callback Tk ----------------------------------
    def report_callback_exception(self, exc, val, tb) -> None:
        log.error("Unhandled Tk callback error", exc_info=(exc, val, tb))
        traceback.print_exception(exc, val, tb, file=sys.stderr)
        self.set_status(f"Lỗi: {val}", error=True)


def run() -> None:
    ctk.set_appearance_mode("dark")
    db = Database(paths.db_path())
    try:
        app = App(db, CommandRegistry(), History())
        app.mainloop()
    finally:
        db.close()
