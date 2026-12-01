"""Day / week boundaries in the user's own time zone (BR-14, SDD 5.3)."""
import zoneinfo
from datetime import timedelta

from django.utils import timezone

from habits.models import Frequency


def user_zone(user):
    try:
        return zoneinfo.ZoneInfo(user.time_zone)
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        return zoneinfo.ZoneInfo("UTC")


def local_date(user, moment=None):
    """The calendar date it is for this user at `moment` (default: now)."""
    return (moment or timezone.now()).astimezone(user_zone(user)).date()


def period_start(frequency, day):
    """DAILY: the day itself. WEEKLY: the Monday of that week (weeks run Monday to Sunday)."""
    return day - timedelta(days=day.weekday()) if frequency == Frequency.WEEKLY else day


def previous_period(frequency, period):
    return period - timedelta(days=7 if frequency == Frequency.WEEKLY else 1)
