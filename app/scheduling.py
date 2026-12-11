"""Slot rules, kept separate from HTTP code so they are easy to test."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.config import get_settings
from app.models import Doctor


def slot_times(doctor: Doctor) -> list[time]:
    current = datetime.combine(date.min, doctor.day_start)
    end = datetime.combine(date.min, doctor.day_end)
    step = timedelta(minutes=doctor.slot_minutes)
    times = []
    while current + step <= end:
        times.append(current.time())
        current += step
    return times


def clinic_now() -> datetime:
    """Wall-clock time at the clinic, wherever the server is running."""
    return datetime.now(ZoneInfo(get_settings().clinic_timezone)).replace(tzinfo=None)


def is_past(day: date, start: time) -> bool:
    return datetime.combine(day, start) <= clinic_now()
