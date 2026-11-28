"""Single-day timeline view."""
from __future__ import annotations

import tkinter as tk
from datetime import date, datetime, timedelta, tzinfo
from typing import Iterable

import customtkinter as ctk

from cal.core.database import Database
from cal.core.models import Event
from cal.core.timeutil import (
    all_day_date_range,
    all_day_timestamp_to_date,
    local_day_range,
    timestamp_to_local_datetime,
)

AXIS_WIDTH = 68
DAY_TOP = 18
HOUR_HEIGHT = 72
DAY_HEIGHT = 24 * HOUR_HEIGHT
MIN_EVENT_HEIGHT = 22

CANVAS_BG = "#1d1e1e"
GRID_COLOR = "#3a3a3a"
MINOR_GRID_COLOR = "#292929"
MUTED_TEXT_COLOR = "#929292"
EVENT_COLOR = "#1f6aa5"
EVENT_OUTLINE = "#4c91c7"
NOW_COLOR = "#e5534b"

_WEEKDAYS = (
    "Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm",
    "Thứ Sáu", "Thứ Bảy", "Chủ Nhật",
)


def query_range_for_day(day: date, tz: tzinfo | None = None) -> tuple[int, int]:
    """Return one query range covering timed and UTC-encoded all-day events."""
    local_start, local_end = local_day_range(day, tz)
    all_day_start, all_day_end = all_day_date_range(day, day + timedelta(days=1))
    return min(local_start, all_day_start), max(local_end, all_day_end)


def partition_events(
    events: Iterable[Event],
    day: date,
    tz: tzinfo | None = None,
) -> tuple[list[Event], list[Event]]:
    """Filter events for ``day`` and split them into (all-day, timed)."""
    day_start, day_end = local_day_range(day, tz)
    all_day: list[Event] = []
    timed: list[Event] = []

    for event in events:
        if event.all_day:
            start_date = all_day_timestamp_to_date(event.start_ts)
            end_date = all_day_timestamp_to_date(event.end_ts)
            if start_date <= day < end_date:
                all_day.append(event)
        elif (event.start_ts < day_end
              and (event.end_ts > day_start or event.start_ts >= day_start)):
            timed.append(event)

    def event_id(event: Event) -> int:
        return event.id if event.id is not None else -1

    all_day.sort(key=lambda event: (
        all_day_timestamp_to_date(event.start_ts), event_id(event)))
    timed.sort(key=lambda event: (
        event.start_ts, event.end_ts, event_id(event)))
    return all_day, timed


def event_vertical_bounds(
    event: Event,
    day: date,
    tz: tzinfo | None = None,
    *,
    hour_height: int = HOUR_HEIGHT,
    min_height: int = MIN_EVENT_HEIGHT,
) -> tuple[float, float] | None:
    """Return clipped canvas y coordinates for a timed event."""
    if event.all_day:
        return None

    day_start, day_end = local_day_range(day, tz)
    if not (event.start_ts < day_end
            and (event.end_ts > day_start or event.start_ts >= day_start)):
        return None

    def y_for(timestamp: int, *, end: bool = False) -> float:
        if timestamp <= day_start:
            return float(DAY_TOP)
        if timestamp >= day_end:
            return float(DAY_TOP + 24 * hour_height)
        local = timestamp_to_local_datetime(timestamp, tz)
        minute = local.hour * 60 + local.minute + local.second / 60
        if end and local.date() > day:
            minute = 24 * 60
        return DAY_TOP + minute * hour_height / 60

    top = y_for(event.start_ts)
    bottom_limit = float(DAY_TOP + 24 * hour_height)
    bottom = min(bottom_limit, max(y_for(event.end_ts, end=True), top + min_height))
    top = max(float(DAY_TOP), min(top, bottom - min_height))
    return top, bottom


class Timeline(ctk.CTkFrame):
    """Scrollable Canvas rendering one local calendar day."""

    def __init__(
        self,
        master,
        db: Database,
        *,
        day: date | None = None,
        tz: tzinfo | None = None,
    ):
        super().__init__(master, fg_color="transparent")
        self.db = db
        self.day = day or datetime.now(tz).date()
        self.tz = tz
        self._all_day_events: list[Event] = []
        self._timed_events: list[Event] = []
        self._clock_job: str | None = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self.heading = ctk.CTkLabel(
            self, text="", anchor="w", font=ctk.CTkFont(size=20, weight="bold"))
        self.heading.grid(row=0, column=0, sticky="ew", padx=(12, 0), pady=(4, 8))

        self.all_day_canvas = tk.Canvas(
            self, height=36, background=CANVAS_BG, highlightthickness=0)
        self.all_day_canvas.grid(row=1, column=0, sticky="ew", pady=(0, 1))

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.grid(row=2, column=0, sticky="nsew")
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1)

        self.canvas = tk.Canvas(
            body,
            background=CANVAS_BG,
            highlightthickness=0,
            scrollregion=(0, 0, 1, DAY_TOP * 2 + DAY_HEIGHT),
        )
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.scrollbar = ctk.CTkScrollbar(
            body, orientation="vertical", command=self.canvas.yview)
        self.scrollbar.grid(row=0, column=1, sticky="ns")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.all_day_canvas.bind("<Configure>", self._on_all_day_configure)
        self.canvas.bind("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind("<Button-4>", self._on_mousewheel)
        self.canvas.bind("<Button-5>", self._on_mousewheel)

        self.refresh()
        self.after_idle(self._scroll_to_initial_hour)
        self._schedule_clock_redraw()

    def set_day(self, day: date) -> None:
        if day == self.day:
            return
        self.day = day
        self.refresh()
        self.after_idle(self._scroll_to_initial_hour)

    def refresh(self) -> None:
        start, end = query_range_for_day(self.day, self.tz)
        events = self.db.events_in_range(start, end)
        self._all_day_events, self._timed_events = partition_events(
            events, self.day, self.tz)
        self.heading.configure(
            text=f"{_WEEKDAYS[self.day.weekday()]}, {self.day:%d/%m/%Y}")
        self._draw_all_day()
        self._draw_timeline()

    def _draw_all_day(self) -> None:
        canvas = self.all_day_canvas
        canvas.delete("all")
        width = max(canvas.winfo_width(), 240)
        row_height = 26
        height = max(36, 8 + row_height * len(self._all_day_events))
        canvas.configure(height=height)
        canvas.create_text(
            10, height / 2, text="Cả ngày", anchor="w",
            fill=MUTED_TEXT_COLOR, font=("TkDefaultFont", 10))
        canvas.create_line(AXIS_WIDTH, 0, AXIS_WIDTH, height, fill=GRID_COLOR)

        for index, event in enumerate(self._all_day_events):
            top = 5 + index * row_height
            canvas.create_rectangle(
                AXIS_WIDTH + 10, top, width - 10, top + row_height - 4,
                fill=EVENT_COLOR, outline=EVENT_OUTLINE)
            canvas.create_text(
                AXIS_WIDTH + 18, top + (row_height - 4) / 2,
                text=event.title, anchor="w", fill="white",
                font=("TkDefaultFont", 10, "bold"))

    def _draw_timeline(self) -> None:
        canvas = self.canvas
        canvas.delete("all")
        width = max(canvas.winfo_width(), 320)
        bottom = DAY_TOP + DAY_HEIGHT
        canvas.configure(scrollregion=(0, 0, width, bottom + DAY_TOP))

        canvas.create_line(AXIS_WIDTH, 0, AXIS_WIDTH, bottom, fill=GRID_COLOR)
        for hour in range(25):
            y = DAY_TOP + hour * HOUR_HEIGHT
            canvas.create_line(
                AXIS_WIDTH, y, width, y, fill=GRID_COLOR)
            if hour < 24:
                canvas.create_text(
                    AXIS_WIDTH - 9, y, text=f"{hour:02d}:00",
                    anchor="ne", fill=MUTED_TEXT_COLOR,
                    font=("TkDefaultFont", 9))
                canvas.create_line(
                    AXIS_WIDTH, y + HOUR_HEIGHT / 2, width,
                    y + HOUR_HEIGHT / 2, fill=MINOR_GRID_COLOR)

        for event in self._timed_events:
            bounds = event_vertical_bounds(event, self.day, self.tz)
            if bounds is None:
                continue
            top, event_bottom = bounds
            canvas.create_rectangle(
                AXIS_WIDTH + 10, top + 1, width - 12, event_bottom - 1,
                fill=EVENT_COLOR, outline=EVENT_OUTLINE, width=1)
            start = timestamp_to_local_datetime(event.start_ts, self.tz)
            end = timestamp_to_local_datetime(event.end_ts, self.tz)
            label = f"{start:%H:%M}–{end:%H:%M}  {event.title}"
            canvas.create_text(
                AXIS_WIDTH + 18, top + 5, text=label, anchor="nw",
                fill="white", font=("TkDefaultFont", 10, "bold"),
                width=max(40, width - AXIS_WIDTH - 38))

        self._draw_now_line(width)

    def _draw_now_line(self, width: int) -> None:
        now = datetime.now(self.tz)
        if now.date() != self.day:
            return
        minute = now.hour * 60 + now.minute + now.second / 60
        y = DAY_TOP + minute * HOUR_HEIGHT / 60
        self.canvas.create_oval(
            AXIS_WIDTH + 5, y - 4, AXIS_WIDTH + 13, y + 4,
            fill=NOW_COLOR, outline=NOW_COLOR, tags=("now",))
        self.canvas.create_line(
            AXIS_WIDTH + 9, y, width, y, fill=NOW_COLOR,
            width=2, tags=("now",))

    def _schedule_clock_redraw(self) -> None:
        if self._clock_job is not None:
            self.after_cancel(self._clock_job)
        self._clock_job = self.after(60_000, self._redraw_clock)

    def _redraw_clock(self) -> None:
        self._clock_job = None
        self._draw_timeline()
        self._schedule_clock_redraw()

    def _scroll_to_initial_hour(self) -> None:
        now = datetime.now(self.tz)
        hour = max(0, now.hour - 1) if now.date() == self.day else 7
        total = DAY_TOP * 2 + DAY_HEIGHT
        self.canvas.yview_moveto((DAY_TOP + hour * HOUR_HEIGHT) / total)

    def _on_canvas_configure(self, _event) -> None:
        self._draw_timeline()

    def _on_all_day_configure(self, _event) -> None:
        self._draw_all_day()

    def _on_mousewheel(self, event) -> str:
        if event.num == 4:
            units = -3
        elif event.num == 5:
            units = 3
        else:
            units = -int(event.delta / 120) * 3
        self.canvas.yview_scroll(units, "units")
        return "break"

    def destroy(self) -> None:
        if self._clock_job is not None:
            self.after_cancel(self._clock_job)
            self._clock_job = None
        super().destroy()
