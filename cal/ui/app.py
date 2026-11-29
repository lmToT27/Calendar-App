"""Cửa sổ chính của CAL."""
from __future__ import annotations

import logging
import sys
import tkinter as tk
import traceback
from tkinter import messagebox

from cal.core import paths
from cal.core.commands import Command, CommandRegistry, History
from cal.core.database import Database
from cal.core.event_actions import (
    AddEventAction,
    DeleteEventAction,
    UpdateEventAction,
)
from cal.core.models import Event
from cal.core.timeutil import timestamp_to_local_datetime
from cal.ui.ctk import ctk
from cal.ui.event_form import EventForm, event_display_date
from cal.ui.keymap import event_to_spec, is_text_input, should_dispatch
from cal.ui.palette import CommandPalette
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
        self._event_form: EventForm | None = None
        self._palette: CommandPalette | None = None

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
        reg.register(Command(
            "app.palette", "Mở Command Palette", self._open_palette,
            ("Ctrl+Shift+P",)))
        reg.register(Command("nav.today", "Đi đến hôm nay", self._nav_today, ("T",)))
        reg.register(Command("nav.prev", "Ngày trước", self._nav_previous, ("Left",)))
        reg.register(Command("nav.next", "Ngày sau", self._nav_next, ("Right",)))
        reg.register(Command(
            "event.select_previous", "Chọn event trước", self._select_previous,
            ("Up",)))
        reg.register(Command(
            "event.select_next", "Chọn event sau", self._select_next,
            ("Down",)))
        reg.register(Command("event.new", "Thêm event", self._new_event, ("N",)))
        reg.register(Command("event.edit", "Sửa event", self._edit_event, ("E",)))
        reg.register(Command(
            "event.delete", "Xóa event", self._delete_event, ("Delete",)))
        reg.register(Command("edit.undo", "Hoàn tác", self._undo, ("Ctrl+Z",)))
        reg.register(Command("edit.redo", "Làm lại", self._redo,
                             ("Ctrl+Shift+Z", "Ctrl+Y")))
        reg.register(Command("help.shortcuts", "Xem phím tắt", self._show_shortcuts, ("F1",)))
        reg.register(Command("debug.error", "Gây lỗi thử (debug)", self._debug_error))

    def _nav_today(self) -> None:
        self.timeline.go_today()
        self.set_status(f"Hôm nay: {self.timeline.day:%d/%m/%Y}")

    def _nav_previous(self) -> None:
        self.timeline.move_day(-1)
        self.set_status(f"Ngày: {self.timeline.day:%d/%m/%Y}")

    def _nav_next(self) -> None:
        self.timeline.move_day(1)
        self.set_status(f"Ngày: {self.timeline.day:%d/%m/%Y}")

    def _select_previous(self) -> None:
        self._select_relative(-1)

    def _select_next(self) -> None:
        self._select_relative(1)

    def _select_relative(self, direction: int) -> None:
        event = self.timeline.select_relative(direction)
        if event is None:
            self.set_status("Ngày này không có event")
            return
        if event.all_day:
            when = "Cả ngày"
        else:
            start = timestamp_to_local_datetime(event.start_ts, self.timeline.tz)
            when = f"{start:%H:%M}"
        self.set_status(f"Đã chọn: {when} · {event.title}")

    def _new_event(self) -> None:
        self._open_event_form(None)

    def _edit_event(self) -> None:
        event = self.timeline.selected_event
        if event is None:
            self.set_status("Chọn một event trước khi sửa")
            return
        self._open_event_form(event)

    def _open_event_form(self, event: Event | None) -> None:
        if self._event_form is not None and self._event_form.winfo_exists():
            self._event_form.lift()
            self._event_form.focus_force()
            return
        callback = self._save_new_event if event is None else self._save_edited_event
        self._event_form = EventForm(
            self,
            day=self.timeline.day,
            event=event,
            tz=self.timeline.tz,
            on_save=callback,
            on_close=self._event_form_closed,
        )

    def _event_form_closed(self) -> None:
        self._event_form = None

    def _save_new_event(self, event: Event) -> None:
        action = AddEventAction(self.db, event)
        self.history.perform(action)
        self._show_changed_event(action.event)
        self.set_status(f"Đã thêm: {action.event.title}")

    def _save_edited_event(self, event: Event) -> None:
        action = UpdateEventAction(self.db, event)
        self.history.perform(action)
        self._show_changed_event(action.event)
        self.set_status(f"Đã sửa: {action.event.title}")

    def _show_changed_event(self, event: Event) -> None:
        target_day = event_display_date(event, self.timeline.tz)
        if target_day != self.timeline.day:
            self.timeline.set_day(target_day)
        else:
            self.timeline.refresh()
        if event.id is not None:
            self.timeline.select_event_by_id(event.id)

    def _delete_event(self) -> None:
        event = self.timeline.selected_event
        if event is None or event.id is None:
            self.set_status("Chọn một event trước khi xóa")
            return
        if not messagebox.askyesno(
            "Xóa event",
            f"Xóa “{event.title}”?",
            parent=self,
        ):
            return
        action = DeleteEventAction(self.db, event.id)
        self.history.perform(action)
        self.timeline.refresh()
        self.set_status(f"Đã xóa: {event.title}")

    def _load_keybinds(self) -> None:
        result = self.registry.load_keybinds_file(paths.config_dir() / "keybinds.json")
        if result.errors:
            extra = (f" (+{len(result.errors) - 1} lỗi khác, xem log)"
                     if len(result.errors) > 1 else "")
            self.set_status(f"keybinds.json: {result.errors[0]}{extra}",
                            error=True, ms=15000)

    def _undo(self) -> None:
        action = self.history.undo()
        if action is not None:
            self.timeline.refresh()
        self.set_status("Không có gì để hoàn tác" if action is None
                        else f"Đã hoàn tác: {action.label}")

    def _redo(self) -> None:
        action = self.history.redo()
        if action is not None:
            self.timeline.refresh()
        self.set_status("Không có gì để làm lại" if action is None
                        else f"Đã làm lại: {action.label}")

    def _show_shortcuts(self) -> None:
        parts = [f"{', '.join(self.registry.keys_for(c.id))}: {c.title}"
                 for c in self.registry.commands() if self.registry.keys_for(c.id)]
        self.set_status("   ·   ".join(parts), ms=12000)

    def _debug_error(self) -> None:
        raise RuntimeError("Lỗi thử nghiệm")

    def _open_palette(self) -> None:
        if self._palette is not None and self._palette.winfo_exists():
            self._palette.focus_search()
            return
        self._palette = CommandPalette(
            self,
            registry=self.registry,
            on_execute=self.registry.run,
            on_close=self._palette_closed,
        )

    def _palette_closed(self) -> None:
        self._palette = None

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
