"""Temporary event editor used until Quick Add replaces the new-event flow."""
from __future__ import annotations

import re
import tkinter as tk
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta, tzinfo
from typing import Callable

from cal.core.models import Event
from cal.core.timeutil import (
    all_day_date_range,
    all_day_timestamp_to_date,
    local_datetime_to_timestamp,
    timestamp_to_local_datetime,
)
from cal.ui.ctk import ctk

_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}$")
_TIME_RE = re.compile(r"\d{2}:\d{2}$")


class FormValidationError(ValueError):
    pass


@dataclass(frozen=True)
class EventFormData:
    title: str
    start_date: str
    start_time: str
    end_date: str
    end_time: str
    all_day: bool = False
    notes: str = ""


def new_event_form_data(day: date) -> EventFormData:
    return EventFormData(
        title="",
        start_date=day.isoformat(),
        start_time="09:00",
        end_date=day.isoformat(),
        end_time="10:00",
    )


def _parse_date(value: str, field: str) -> date:
    text = value.strip()
    if not _DATE_RE.fullmatch(text):
        raise FormValidationError(f"{field} phải có dạng YYYY-MM-DD")
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise FormValidationError(f"{field} không hợp lệ") from exc


def _parse_time(value: str, field: str) -> time:
    text = value.strip()
    if not _TIME_RE.fullmatch(text):
        raise FormValidationError(f"{field} phải có dạng HH:MM")
    try:
        return time.fromisoformat(text)
    except ValueError as exc:
        raise FormValidationError(f"{field} không hợp lệ") from exc


def form_data_to_event(
    data: EventFormData,
    existing: Event | None = None,
    tz: tzinfo | None = None,
) -> Event:
    """Validate form data and create a new Event value."""
    title = data.title.strip()
    if not title:
        raise FormValidationError("Tiêu đề không được để trống")

    start_date = _parse_date(data.start_date, "Ngày bắt đầu")
    end_date = _parse_date(data.end_date, "Ngày kết thúc")
    if end_date < start_date:
        raise FormValidationError("Ngày kết thúc không được trước ngày bắt đầu")

    if data.all_day:
        start_ts, end_ts = all_day_date_range(
            start_date, end_date + timedelta(days=1))
    else:
        start_time = _parse_time(data.start_time, "Giờ bắt đầu")
        end_time = _parse_time(data.end_time, "Giờ kết thúc")
        start = datetime.combine(start_date, start_time)
        end = datetime.combine(end_date, end_time)
        if end < start:
            raise FormValidationError(
                "Thời gian kết thúc không được trước thời gian bắt đầu")
        start_ts = local_datetime_to_timestamp(start, tz)
        end_ts = local_datetime_to_timestamp(end, tz)

    metadata = existing or Event("", 0, 0)
    return Event(
        title=title,
        start_ts=start_ts,
        end_ts=end_ts,
        all_day=data.all_day,
        notes=data.notes.strip(),
        rrule=metadata.rrule,
        id=metadata.id,
        created_at=metadata.created_at,
        updated_at=metadata.updated_at,
    )


def event_to_form_data(
    event: Event,
    tz: tzinfo | None = None,
) -> EventFormData:
    if event.all_day:
        start_date = all_day_timestamp_to_date(event.start_ts)
        end_exclusive = all_day_timestamp_to_date(event.end_ts)
        end_date = max(start_date, end_exclusive - timedelta(days=1))
        start_time = "09:00"
        end_time = "10:00"
    else:
        start = timestamp_to_local_datetime(event.start_ts, tz)
        end = timestamp_to_local_datetime(event.end_ts, tz)
        start_date, end_date = start.date(), end.date()
        start_time, end_time = start.strftime("%H:%M"), end.strftime("%H:%M")
    return EventFormData(
        title=event.title,
        start_date=start_date.isoformat(),
        start_time=start_time,
        end_date=end_date.isoformat(),
        end_time=end_time,
        all_day=event.all_day,
        notes=event.notes,
    )


def event_display_date(event: Event, tz: tzinfo | None = None) -> date:
    if event.all_day:
        return all_day_timestamp_to_date(event.start_ts)
    return timestamp_to_local_datetime(event.start_ts, tz).date()


class EventForm(ctk.CTkToplevel):
    def __init__(
        self,
        master,
        *,
        day: date,
        event: Event | None,
        tz: tzinfo | None,
        on_save: Callable[[Event], None],
        on_close: Callable[[], None],
    ):
        super().__init__(master)
        self._event = replace(event) if event is not None else None
        self._tz = tz
        self._on_save_callback = on_save
        self._on_close_callback = on_close
        self._closed = False

        data = (event_to_form_data(event, tz) if event is not None
                else new_event_form_data(day))
        self.title("Sửa event" if event is not None else "Thêm event")
        self.geometry("500x430")
        self.resizable(False, False)
        self.transient(master)
        self.grid_columnconfigure(1, weight=1)

        self.title_var = tk.StringVar(value=data.title)
        self.start_date_var = tk.StringVar(value=data.start_date)
        self.start_time_var = tk.StringVar(value=data.start_time)
        self.end_date_var = tk.StringVar(value=data.end_date)
        self.end_time_var = tk.StringVar(value=data.end_time)
        self.all_day_var = tk.BooleanVar(value=data.all_day)
        self.notes_var = tk.StringVar(value=data.notes)

        heading = "Sửa event" if event is not None else "Thêm event mới"
        ctk.CTkLabel(
            self, text=heading, font=ctk.CTkFont(size=20, weight="bold"),
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=20, pady=(18, 12))

        self.title_entry = self._entry_row(1, "Tiêu đề", self.title_var)
        self._entry_row(2, "Ngày bắt đầu", self.start_date_var, "YYYY-MM-DD")
        self.start_time_entry = self._entry_row(
            3, "Giờ bắt đầu", self.start_time_var, "HH:MM")
        self._entry_row(4, "Ngày kết thúc", self.end_date_var, "YYYY-MM-DD (ngày cuối)")
        self.end_time_entry = self._entry_row(
            5, "Giờ kết thúc", self.end_time_var, "HH:MM")
        self._entry_row(6, "Ghi chú", self.notes_var)

        self.all_day_check = ctk.CTkCheckBox(
            self, text="Cả ngày", variable=self.all_day_var,
            command=self._toggle_time_entries)
        self.all_day_check.grid(
            row=7, column=1, sticky="w", padx=12, pady=(8, 4))

        self.error_label = ctk.CTkLabel(
            self, text="", text_color="#e5534b", anchor="w")
        self.error_label.grid(
            row=8, column=0, columnspan=2, sticky="ew", padx=20, pady=(4, 0))

        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.grid(row=9, column=0, columnspan=2, sticky="e", padx=20, pady=16)
        ctk.CTkButton(
            buttons, text="Hủy", width=90, fg_color="transparent", border_width=1,
            command=self._close,
        ).grid(row=0, column=0, padx=(0, 8))
        ctk.CTkButton(
            buttons, text="Lưu", width=90, command=self._submit,
        ).grid(row=0, column=1)

        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Escape>", lambda _event: self._close())
        self.bind("<Return>", lambda _event: self._submit())
        self._toggle_time_entries()
        self.after(0, self._activate)

    def _entry_row(
        self,
        row: int,
        label: str,
        variable: tk.StringVar,
        placeholder: str = "",
    ):
        ctk.CTkLabel(self, text=label, anchor="w").grid(
            row=row, column=0, sticky="w", padx=(20, 8), pady=6)
        entry = ctk.CTkEntry(
            self, textvariable=variable, placeholder_text=placeholder)
        entry.grid(row=row, column=1, sticky="ew", padx=(8, 20), pady=6)
        return entry

    def _activate(self) -> None:
        if not self.winfo_exists():
            return
        self.grab_set()
        self.title_entry.focus_set()
        self.title_entry.select_range(0, "end")

    def _toggle_time_entries(self) -> None:
        state = "disabled" if self.all_day_var.get() else "normal"
        self.start_time_entry.configure(state=state)
        self.end_time_entry.configure(state=state)

    def _submit(self) -> None:
        data = EventFormData(
            title=self.title_var.get(),
            start_date=self.start_date_var.get(),
            start_time=self.start_time_var.get(),
            end_date=self.end_date_var.get(),
            end_time=self.end_time_var.get(),
            all_day=self.all_day_var.get(),
            notes=self.notes_var.get(),
        )
        try:
            event = form_data_to_event(data, self._event, self._tz)
        except FormValidationError as exc:
            self.error_label.configure(text=str(exc))
            return
        self._on_save_callback(event)
        self._close()

    def _close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()
        self._on_close_callback()
