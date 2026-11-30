"""Week and month calendar grids."""
from __future__ import annotations

import calendar
import tkinter as tk
from collections import defaultdict
from datetime import date, datetime, timedelta, tzinfo

from cal.core.database import Database
from cal.core.models import Event
from cal.core.recurrence import expand_events
from cal.core.timeutil import timestamp_to_local_datetime
from cal.ui.ctk import ctk
from cal.ui.views.timeline import (
    CANVAS_BG,
    EVENT_COLOR,
    GRID_COLOR,
    MUTED_TEXT_COLOR,
    SELECTED_EVENT_COLOR,
    adjacent_event,
    partition_events,
    query_range_for_day,
)

WEEKDAY_SHORT = ("T2", "T3", "T4", "T5", "T6", "T7", "CN")


def week_range(day: date) -> tuple[date, date]:
    start = day - timedelta(days=day.weekday())
    return start, start + timedelta(days=7)


def month_range(day: date) -> tuple[date, date]:
    first = day.replace(day=1)
    grid_start = first - timedelta(days=first.weekday())
    last = date(day.year, day.month, calendar.monthrange(day.year, day.month)[1])
    grid_end = last + timedelta(days=6 - last.weekday() + 1)
    return grid_start, grid_end


def events_by_day(
    events: list[Event], start: date, end: date, tz: tzinfo | None = None,
) -> dict[date, list[Event]]:
    result: dict[date, list[Event]] = defaultdict(list)
    current = start
    while current < end:
        all_day, timed = partition_events(events, current, tz)
        result[current] = [*all_day, *timed]
        current += timedelta(days=1)
    return dict(result)


class CalendarGrid(ctk.CTkFrame):
    """Shared Canvas implementation with Timeline-compatible navigation API."""

    mode = "week"

    def __init__(
        self, master, db: Database, *, day: date | None = None,
        tz: tzinfo | None = None,
    ):
        super().__init__(master, fg_color="transparent")
        self.db = db
        self.day = day or datetime.now(tz).date()
        self.tz = tz
        self._selected_event: Event | None = None
        self._events: list[Event] = []
        self._by_day: dict[date, list[Event]] = {}

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self.heading = ctk.CTkLabel(
            self, text="", anchor="w", font=ctk.CTkFont(size=20, weight="bold"))
        self.heading.grid(row=0, column=0, sticky="ew", padx=12, pady=(4, 8))
        self.canvas = tk.Canvas(
            self, background=CANVAS_BG, highlightthickness=0, cursor="hand2")
        self.canvas.grid(row=1, column=0, sticky="nsew")
        self.canvas.bind("<Configure>", lambda _event: self._draw_calendar())
        self.refresh()

    def _range(self) -> tuple[date, date]:
        return week_range(self.day) if self.mode == "week" else month_range(self.day)

    @property
    def selected_event(self) -> Event | None:
        return self._selected_event

    def set_day(self, day: date) -> None:
        self.day = day
        self._selected_event = None
        self.refresh()

    def move_day(self, days: int) -> None:
        self.set_day(self.day + timedelta(days=days))

    def move_period(self, direction: int) -> None:
        if self.mode == "week":
            self.move_day(direction * 7)
            return
        month = self.day.month - 1 + direction
        year = self.day.year + month // 12
        month = month % 12 + 1
        final_day = min(self.day.day, calendar.monthrange(year, month)[1])
        self.set_day(date(year, month, final_day))

    def go_today(self) -> None:
        self.set_day(datetime.now(self.tz).date())

    def select_event_by_id(self, event_id: int) -> Event | None:
        self._selected_event = next(
            (event for event in self._events if event.id == event_id), None)
        self._draw_calendar()
        return self._selected_event

    def select_relative(self, direction: int) -> Event | None:
        self._selected_event = adjacent_event(
            self._events, self._selected_event, direction)
        self._draw_calendar()
        return self._selected_event

    def refresh(self) -> None:
        start_day, end_day = self._range()
        query_start, _ = query_range_for_day(start_day, self.tz)
        _, query_end = query_range_for_day(end_day - timedelta(days=1), self.tz)
        source = self.db.events_in_range(query_start, query_end)
        ids = [event.id for event in source if event.rrule and event.id is not None]
        exceptions = self.db.exceptions_for_events(ids, query_start, query_end)
        expanded = expand_events(source, start_day, end_day, self.tz, exceptions)
        self._by_day = events_by_day(expanded, start_day, end_day, self.tz)
        self._events = []
        seen: set[tuple[int | None, int, int | None]] = set()
        for current in sorted(self._by_day):
            for event in self._by_day[current]:
                key = (event.id, event.start_ts, event.occurrence_ts)
                if key not in seen:
                    seen.add(key)
                    self._events.append(event)
        if self.mode == "week":
            self.heading.configure(text=f"Tuần {start_day:%d/%m} – {(end_day - timedelta(days=1)):%d/%m/%Y}")
        else:
            self.heading.configure(text=f"Tháng {self.day:%m/%Y}")
        self._draw_calendar()

    def _draw_calendar(self) -> None:
        canvas = self.canvas
        canvas.delete("all")
        width = max(560, canvas.winfo_width())
        height = max(320, canvas.winfo_height())
        start, end = self._range()
        rows = 1 if self.mode == "week" else max(1, (end - start).days // 7)
        header = 34
        cell_width = width / 7
        cell_height = (height - header) / rows

        for column, label in enumerate(WEEKDAY_SHORT):
            canvas.create_text(
                column * cell_width + 8, 17, text=label, anchor="w",
                fill=MUTED_TEXT_COLOR, font=("TkDefaultFont", 10, "bold"))
        for column in range(8):
            x = column * cell_width
            canvas.create_line(x, 0, x, height, fill=GRID_COLOR)
        canvas.create_line(0, header, width, header, fill=GRID_COLOR)
        for row in range(1, rows + 1):
            canvas.create_line(0, header + row * cell_height, width,
                               header + row * cell_height, fill=GRID_COLOR)

        current = start
        while current < end:
            index = (current - start).days
            row, column = divmod(index, 7)
            left = column * cell_width
            top = header + row * cell_height
            in_month = current.month == self.day.month or self.mode == "week"
            number_color = "#ffffff" if in_month else MUTED_TEXT_COLOR
            if current == datetime.now(self.tz).date():
                canvas.create_oval(left + 6, top + 5, left + 32, top + 31,
                                   fill="#e5534b", outline="")
                number_color = "white"
            canvas.create_text(left + 19, top + 18, text=str(current.day),
                               fill=number_color, font=("TkDefaultFont", 10, "bold"))

            max_items = max(1, int((cell_height - 38) // 24))
            daily = self._by_day.get(current, [])
            for event_index, event in enumerate(daily[:max_items]):
                event_top = top + 36 + event_index * 24
                selected = self._same_event(event, self._selected_event)
                item = canvas.create_rectangle(
                    left + 5, event_top, left + cell_width - 5, event_top + 20,
                    fill=SELECTED_EVENT_COLOR if selected else EVENT_COLOR,
                    outline="")
                if event.all_day:
                    prefix = ""
                else:
                    prefix = timestamp_to_local_datetime(event.start_ts, self.tz).strftime("%H:%M ")
                text = canvas.create_text(
                    left + 9, event_top + 10, text=prefix + event.title,
                    anchor="w", fill="white", width=max(30, cell_width - 20),
                    font=("TkDefaultFont", 9))
                for canvas_item in (item, text):
                    canvas.tag_bind(canvas_item, "<Button-1>",
                                    lambda _e, selected=event: self._select(selected))
            if len(daily) > max_items:
                canvas.create_text(
                    left + 8, top + cell_height - 10,
                    text=f"+{len(daily) - max_items} event", anchor="w",
                    fill=MUTED_TEXT_COLOR, font=("TkDefaultFont", 8))
            current += timedelta(days=1)

    @staticmethod
    def _same_event(left: Event | None, right: Event | None) -> bool:
        if left is None or right is None:
            return False
        return (left.id, left.occurrence_ts, left.start_ts) == (
            right.id, right.occurrence_ts, right.start_ts)

    def _select(self, event: Event) -> None:
        self._selected_event = event
        self._draw_calendar()


class WeekView(CalendarGrid):
    mode = "week"


class MonthView(CalendarGrid):
    mode = "month"
