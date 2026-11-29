"""Small settings editor for daily-use preferences."""
from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from typing import Callable

from cal.core.settings import Settings
from cal.ui.ctk import ctk


class SettingsDialog(ctk.CTkToplevel):
    def __init__(
        self, master, *, settings: Settings,
        on_save: Callable[[Settings], None], on_close: Callable[[], None],
    ):
        super().__init__(master)
        self._settings = settings
        self._on_save = on_save
        self._on_close = on_close
        self._closed = False
        self.title("Cài đặt CAL")
        self.geometry("480x380")
        self.resizable(False, False)
        self.transient(master)
        self.grid_columnconfigure(1, weight=1)

        self.appearance = tk.StringVar(value=settings.appearance)
        self.start_view = tk.StringVar(value=settings.start_view)
        self.close_background = tk.BooleanVar(value=settings.close_to_background)
        self.reminder = tk.StringVar(value=(
            "" if settings.default_reminder_min is None
            else str(settings.default_reminder_min)))
        self.backup_hours = tk.StringVar(value=str(settings.backup_interval_hours))

        ctk.CTkLabel(
            self, text="Cài đặt", font=ctk.CTkFont(size=20, weight="bold"),
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=20, pady=(18, 14))
        self._option(1, "Giao diện", self.appearance, ["dark", "light", "system"])
        self._option(2, "Màn hình mở đầu", self.start_view, ["day", "week", "month"])
        self._entry(3, "Nhắc trước (phút)", self.reminder)
        self._entry(4, "Backup mỗi (giờ)", self.backup_hours)
        ctk.CTkCheckBox(
            self, text="Đóng cửa sổ nhưng tiếp tục chạy nền",
            variable=self.close_background,
        ).grid(row=5, column=0, columnspan=2, sticky="w", padx=20, pady=12)
        self.error = ctk.CTkLabel(self, text="", text_color="#e5534b", anchor="w")
        self.error.grid(row=6, column=0, columnspan=2, sticky="ew", padx=20)
        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.grid(row=7, column=0, columnspan=2, sticky="e", padx=20, pady=18)
        ctk.CTkButton(buttons, text="Hủy", width=90, fg_color="transparent",
                      border_width=1, command=self.close).grid(row=0, column=0, padx=6)
        ctk.CTkButton(buttons, text="Lưu", width=90,
                      command=self._submit).grid(row=0, column=1)
        self.bind("<Escape>", lambda _event: self.close())
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(0, self._activate)

    def _option(self, row, label, variable, values):
        ctk.CTkLabel(self, text=label, anchor="w").grid(
            row=row, column=0, sticky="w", padx=20, pady=8)
        ctk.CTkOptionMenu(self, variable=variable, values=values).grid(
            row=row, column=1, sticky="ew", padx=20, pady=8)

    def _entry(self, row, label, variable):
        ctk.CTkLabel(self, text=label, anchor="w").grid(
            row=row, column=0, sticky="w", padx=20, pady=8)
        ctk.CTkEntry(self, textvariable=variable).grid(
            row=row, column=1, sticky="ew", padx=20, pady=8)

    def _activate(self):
        if self.winfo_exists():
            self.grab_set()

    def _submit(self):
        try:
            reminder = self.reminder.get().strip()
            value = replace(
                self._settings,
                appearance=self.appearance.get(),
                start_view=self.start_view.get(),
                close_to_background=self.close_background.get(),
                default_reminder_min=int(reminder) if reminder else None,
                backup_interval_hours=int(self.backup_hours.get()),
            )
        except (ValueError, TypeError) as exc:
            self.error.configure(text=f"Giá trị không hợp lệ: {exc}")
            return
        self._on_save(value)
        self.close()

    def close(self):
        if self._closed:
            return
        self._closed = True
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()
        self._on_close()
