"""Validated JSON settings with atomic persistence."""
from __future__ import annotations

import json
import logging
import os
import tempfile
from dataclasses import asdict, dataclass, fields
from pathlib import Path

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Settings:
    appearance: str = "dark"
    start_view: str = "day"
    close_to_background: bool = True
    default_reminder_min: int | None = 10
    reminder_poll_seconds: int = 30
    reminder_lookback_days: int = 7
    backup_interval_hours: int = 24

    def __post_init__(self) -> None:
        if self.appearance not in {"dark", "light", "system"}:
            raise ValueError("appearance must be dark, light, or system")
        if self.start_view not in {"day", "week", "month"}:
            raise ValueError("start_view must be day, week, or month")
        if not isinstance(self.close_to_background, bool):
            raise ValueError("close_to_background must be boolean")
        if (self.default_reminder_min is not None
                and not isinstance(self.default_reminder_min, int)):
            raise ValueError("default_reminder_min must be an integer or null")
        if self.default_reminder_min is not None and self.default_reminder_min < 0:
            raise ValueError("default_reminder_min must not be negative")
        if (not isinstance(self.reminder_poll_seconds, int)
                or not 5 <= self.reminder_poll_seconds <= 3600):
            raise ValueError("reminder_poll_seconds must be between 5 and 3600")
        if (not isinstance(self.reminder_lookback_days, int)
                or not 1 <= self.reminder_lookback_days <= 365):
            raise ValueError("reminder_lookback_days must be between 1 and 365")
        if (not isinstance(self.backup_interval_hours, int)
                or not 1 <= self.backup_interval_hours <= 24 * 365):
            raise ValueError("backup_interval_hours must be positive")


def load_settings(path: Path) -> tuple[Settings, list[str]]:
    if not path.exists():
        return Settings(), []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        message = f"Không đọc được settings.json: {exc}"
        log.warning(message)
        return Settings(), [message]
    if not isinstance(raw, dict):
        return Settings(), ["settings.json phải là một JSON object"]
    allowed = {field.name for field in fields(Settings)}
    errors = [f"Bỏ qua cài đặt không biết: {key}" for key in raw if key not in allowed]
    values = {key: value for key, value in raw.items() if key in allowed}
    try:
        return Settings(**values), errors
    except (TypeError, ValueError) as exc:
        errors.append(f"settings.json không hợp lệ: {exc}")
        return Settings(), errors


def save_settings(path: Path, settings: Settings) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(
        prefix=f".{path.name}.", dir=path.parent, text=True)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(asdict(settings), handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise
