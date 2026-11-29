"""Cửa sổ chính của CAL."""
from __future__ import annotations

import logging
import sys
import tkinter as tk
import traceback
from pathlib import Path
from tkinter import messagebox
from tkinter import filedialog

from cal.core import paths
from cal.core.commands import CallableAction, Command, CommandRegistry, History
from cal.core.database import Database
from cal.core.event_actions import (
    AddEventAction,
    DeleteEventAction,
    UpdateEventAction,
)
from cal.core.models import Event
from cal.core.ics import read_ics, write_ics
from cal.core.reminder import DueReminder, ReminderService, notify_desktop
from cal.core.settings import Settings, load_settings, save_settings
from cal.core.single_instance import SingleInstance
from cal.core.timeutil import timestamp_to_local_datetime
from cal.ui.ctk import ctk
from cal.ui.event_form import EventForm, event_display_date
from cal.ui.keymap import event_to_spec, is_text_input, should_dispatch
from cal.ui.palette import CommandPalette
from cal.ui.quickadd import QuickAdd
from cal.ui.views.timeline import Timeline
from cal.ui.views.grid import MonthView, WeekView
from cal.ui.reminder_popup import ReminderPopup
from cal.ui.settings import SettingsDialog

log = logging.getLogger(__name__)

STATUS_MS = 5000
ERROR_COLOR = "#e5534b"


class App(ctk.CTk):
    def __init__(
        self, db: Database, registry: CommandRegistry, history: History,
        *, settings: Settings | None = None, settings_path: Path | None = None,
        instance: SingleInstance | None = None,
    ):
        super().__init__()
        self.db = db
        self.registry = registry
        self.history = history
        self.settings = settings or Settings()
        self.settings_path = settings_path or paths.config_dir() / "settings.json"
        self.instance = instance
        self._status_job: str | None = None
        self._event_form: EventForm | None = None
        self._palette: CommandPalette | None = None
        self._quick_add: QuickAdd | None = None
        self._view_mode = "day"
        self._settings_dialog: SettingsDialog | None = None
        self._reminder_popups: list[ReminderPopup] = []
        self._service_job: str | None = None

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
        self.protocol("WM_DELETE_WINDOW", self._window_close)
        self.reminders = ReminderService(
            db, self._on_reminder,
            lookback_days=self.settings.reminder_lookback_days)
        if self.settings.start_view != "day":
            self._switch_view(self.settings.start_view)
        self.after(250, self._poll_services)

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
        reg.register(Command("app.settings", "Mở cài đặt", self._open_settings, ("F2",)))
        reg.register(Command("app.show", "Hiện cửa sổ CAL", self.show_window))
        reg.register(Command("file.import_ics", "Nhập lịch từ file ICS", self._import_ics))
        reg.register(Command("file.export_ics", "Xuất lịch ra file ICS", self._export_ics))
        reg.register(Command("nav.today", "Đi đến hôm nay", self._nav_today, ("T",)))
        reg.register(Command("nav.prev", "Ngày trước", self._nav_previous, ("Left",)))
        reg.register(Command("nav.next", "Ngày sau", self._nav_next, ("Right",)))
        reg.register(Command("view.day", "Xem theo ngày", lambda: self._switch_view("day"), ("1",)))
        reg.register(Command("view.week", "Xem theo tuần", lambda: self._switch_view("week"), ("2",)))
        reg.register(Command("view.month", "Xem theo tháng", lambda: self._switch_view("month"), ("3",)))
        reg.register(Command(
            "event.select_previous", "Chọn event trước", self._select_previous,
            ("Up",)))
        reg.register(Command(
            "event.select_next", "Chọn event sau", self._select_next,
            ("Down",)))
        reg.register(Command("event.new", "Thêm nhanh event", self._new_event, ("N",)))
        reg.register(Command(
            "event.new_form", "Thêm event bằng biểu mẫu", self._new_event_form,
            ("Shift+N",)))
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
        self.timeline.move_period(-1)
        self.set_status(f"Ngày: {self.timeline.day:%d/%m/%Y}")

    def _nav_next(self) -> None:
        self.timeline.move_period(1)
        self.set_status(f"Ngày: {self.timeline.day:%d/%m/%Y}")

    def _switch_view(self, mode: str) -> None:
        if mode == self._view_mode:
            return
        day = self.timeline.day
        self.timeline.destroy()
        view_class = {"day": Timeline, "week": WeekView, "month": MonthView}[mode]
        self.timeline = view_class(self.main, self.db, day=day)
        self.timeline.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
        self._view_mode = mode
        labels = {"day": "ngày", "week": "tuần", "month": "tháng"}
        self.set_status(f"Chế độ xem theo {labels[mode]}")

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
        if self._quick_add is not None and self._quick_add.winfo_exists():
            self._quick_add.lift()
            return
        self._quick_add = QuickAdd(
            self,
            tz=self.timeline.tz,
            on_save=self._save_new_event,
            on_close=self._quick_add_closed,
        )

    def _quick_add_closed(self) -> None:
        self._quick_add = None

    def _new_event_form(self) -> None:
        self._open_event_form(None)

    def _edit_event(self) -> None:
        event = self.timeline.selected_event
        if event is None:
            self.set_status("Chọn một event trước khi sửa")
            return
        if event.series_id is not None and event.occurrence_ts is not None:
            this_only = messagebox.askyesnocancel(
                "Sửa event lặp",
                "Chọn Có để chỉ sửa lần này.\nChọn Không để sửa toàn bộ chuỗi.",
                parent=self,
            )
            if this_only is None:
                return
            if this_only:
                editable = Event(
                    event.title, event.start_ts, event.end_ts, event.all_day,
                    event.notes)
                self._open_event_form(
                    editable,
                    on_save=lambda changed: self._save_occurrence_override(
                        event.series_id, event.occurrence_ts, changed),
                )
                return
            source = self.db.get_event(event.series_id)
            if source is None:
                self.set_status("Chuỗi event không còn tồn tại", error=True)
                return
            event = source
        self._open_event_form(event)

    def _open_event_form(self, event: Event | None, *, on_save=None) -> None:
        if self._event_form is not None and self._event_form.winfo_exists():
            self._event_form.lift()
            self._event_form.focus_force()
            return
        callback = on_save or (
            self._save_new_event if event is None else self._save_edited_event)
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
        offsets = (() if self.settings.default_reminder_min is None
                   else (self.settings.default_reminder_min,))
        action = AddEventAction(self.db, event, offsets)
        self.history.perform(action)
        self._show_changed_event(action.event)
        self.set_status(f"Đã thêm: {action.event.title}")

    def _save_edited_event(self, event: Event) -> None:
        action = UpdateEventAction(self.db, event)
        self.history.perform(action)
        self._show_changed_event(action.event)
        self.set_status(f"Đã sửa: {action.event.title}")

    def _save_occurrence_override(
        self, series_id: int, occurrence_ts: int, event: Event,
    ) -> None:
        previous = next(
            (item for item in self.db.exceptions_for_event(series_id)
             if item.occurrence_ts == occurrence_ts), None)

        def apply() -> None:
            self.db.set_exception(series_id, occurrence_ts, "override", event)

        def revert() -> None:
            if previous is None:
                self.db.delete_exception(series_id, occurrence_ts)
            else:
                self.db.set_exception(
                    previous.event_id, previous.occurrence_ts,
                    previous.kind, previous.override_event)

        self.history.perform(CallableAction(
            f"Sửa một lần: {event.title}", apply, revert))
        self.timeline.refresh()
        self.set_status(f"Đã sửa lần này: {event.title}")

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
        if event.series_id is not None and event.occurrence_ts is not None:
            this_only = messagebox.askyesnocancel(
                "Xóa event lặp",
                "Chọn Có để chỉ xóa lần này.\nChọn Không để xóa toàn bộ chuỗi.",
                parent=self,
            )
            if this_only is None:
                return
            if this_only:
                series_id, occurrence_ts = event.series_id, event.occurrence_ts
                previous = next(
                    (item for item in self.db.exceptions_for_event(series_id)
                     if item.occurrence_ts == occurrence_ts), None)

                def apply() -> None:
                    self.db.set_exception(series_id, occurrence_ts, "skip")

                def revert() -> None:
                    if previous is None:
                        self.db.delete_exception(series_id, occurrence_ts)
                    else:
                        self.db.set_exception(
                            previous.event_id, previous.occurrence_ts,
                            previous.kind, previous.override_event)

                self.history.perform(CallableAction(
                    f"Xóa một lần: {event.title}", apply, revert))
                self.timeline.refresh()
                self.set_status(f"Đã xóa lần này: {event.title}")
                return
            event = self.db.get_event(event.series_id)
            if event is None:
                self.set_status("Chuỗi event không còn tồn tại", error=True)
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

    def _import_ics(self) -> None:
        filename = filedialog.askopenfilename(
            parent=self, title="Nhập file iCalendar",
            filetypes=[("iCalendar", "*.ics"), ("Tất cả file", "*")])
        if not filename:
            return
        events = read_ics(Path(filename), self.timeline.tz)
        offsets = (() if self.settings.default_reminder_min is None
                   else (self.settings.default_reminder_min,))
        for event in events:
            self.history.perform(AddEventAction(self.db, event, offsets))
        self.timeline.refresh()
        self.set_status(f"Đã nhập {len(events)} event")

    def _export_ics(self) -> None:
        filename = filedialog.asksaveasfilename(
            parent=self, title="Xuất file iCalendar", defaultextension=".ics",
            filetypes=[("iCalendar", "*.ics")])
        if not filename:
            return
        events = self.db.all_events()
        write_ics(Path(filename), events)
        self.set_status(f"Đã xuất {len(events)} event")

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

    def _open_settings(self) -> None:
        if self._settings_dialog is not None and self._settings_dialog.winfo_exists():
            self._settings_dialog.lift()
            return
        self._settings_dialog = SettingsDialog(
            self, settings=self.settings, on_save=self._save_settings,
            on_close=lambda: setattr(self, "_settings_dialog", None))

    def _save_settings(self, value: Settings) -> None:
        save_settings(self.settings_path, value)
        self.settings = value
        self.reminders.lookback_days = value.reminder_lookback_days
        ctk.set_appearance_mode(value.appearance)
        self.set_status("Đã lưu cài đặt")

    def _on_reminder(self, item: DueReminder) -> None:
        notify_desktop(item)
        self.show_window()
        popup: ReminderPopup
        popup = ReminderPopup(
            self, item=item,
            on_snooze=lambda due: self.reminders.snooze(due, 10),
            on_close=lambda: self._remove_popup(popup),
        )
        self._reminder_popups.append(popup)

    def _remove_popup(self, popup: ReminderPopup) -> None:
        if popup in self._reminder_popups:
            self._reminder_popups.remove(popup)

    def _poll_services(self) -> None:
        self._service_job = None
        try:
            if self.instance is not None and self.instance.poll():
                self.show_window()
            self.reminders.poll()
            self.db.backup_if_due(self.settings.backup_interval_hours)
        except Exception:
            log.exception("Background service poll failed")
        self._service_job = self.after(
            self.settings.reminder_poll_seconds * 1000, self._poll_services)

    def show_window(self) -> None:
        self.deiconify()
        self.lift()
        self.focus_force()

    def _window_close(self) -> None:
        if self.settings.close_to_background:
            self.withdraw()
        else:
            self.quit_app()

    def quit_app(self) -> None:
        if self._service_job is not None:
            self.after_cancel(self._service_job)
            self._service_job = None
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
    settings_path = paths.config_dir() / "settings.json"
    settings, errors = load_settings(settings_path)
    ctk.set_appearance_mode(settings.appearance)
    instance = SingleInstance(paths.state_dir())
    if not instance.acquire():
        instance.activate_existing()
        return
    db = Database(paths.db_path())
    try:
        db.backup_if_due(settings.backup_interval_hours)
        app = App(
            db, CommandRegistry(), History(), settings=settings,
            settings_path=settings_path, instance=instance)
        if errors:
            app.set_status(errors[0], error=True, ms=15000)
        app.mainloop()
    finally:
        db.close()
        instance.close()
