"""Non-blocking reminder popup with durable snooze support."""
from __future__ import annotations

from datetime import datetime
from typing import Callable

from cal.core.reminder import DueReminder
from cal.ui.ctk import ctk


class ReminderPopup(ctk.CTkToplevel):
    def __init__(
        self, master, *, item: DueReminder,
        on_snooze: Callable[[DueReminder], None], on_close: Callable[[], None],
    ):
        super().__init__(master)
        self._item = item
        self._on_snooze = on_snooze
        self._on_close = on_close
        self._closed = False
        self.title("Nhắc việc · CAL")
        self.geometry("420x220")
        self.resizable(False, False)
        self.attributes("-topmost", True)
        self.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            self, text=item.event.title, anchor="w", wraplength=370,
            font=ctk.CTkFont(size=20, weight="bold"),
        ).grid(row=0, column=0, sticky="ew", padx=22, pady=(22, 8))
        when = datetime.fromtimestamp(item.event.start_ts).strftime("%H:%M · %d/%m/%Y")
        ctk.CTkLabel(self, text=when, anchor="w").grid(
            row=1, column=0, sticky="ew", padx=22)
        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.grid(row=2, column=0, sticky="e", padx=22, pady=28)
        ctk.CTkButton(
            buttons, text="Nhắc lại 10 phút", width=150,
            command=self._snooze,
        ).grid(row=0, column=0, padx=(0, 8))
        ctk.CTkButton(buttons, text="Bỏ qua", width=90,
                      command=self.close).grid(row=0, column=1)
        self.protocol("WM_DELETE_WINDOW", self.close)

    def _snooze(self):
        self._on_snooze(self._item)
        self.close()

    def close(self):
        if self._closed:
            return
        self._closed = True
        self.destroy()
        self._on_close()
