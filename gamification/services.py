from django.utils import timezone

from .models import Level


def level_progress(user):
    """Everything the UI needs to draw a user's level and XP bar."""
    current = user.current_level
    nxt = Level.objects.filter(level_number=current.level_number + 1).first()
    if nxt is None:  # highest seeded level
        return {"level": current, "next": None, "xp_into": user.total_xp - current.xp_required,
                "xp_span": 0, "xp_remaining": 0, "percent": 100}
    span = nxt.xp_required - current.xp_required
    into = user.total_xp - current.xp_required
    return {"level": current, "next": nxt, "xp_into": into, "xp_span": span,
            "xp_remaining": nxt.xp_required - user.total_xp, "percent": into * 100 // span}


# --------------------------------------------------------------------------
# Completion, XP, level and streak engine (F-04 / F-05, BR-14 to BR-23).
# Everything runs in one transaction and locks the user and streak rows with
# select_for_update(), so two simultaneous requests cannot double-award XP.
# --------------------------------------------------------------------------
from dataclasses import dataclass, field  # noqa: E402

from django.contrib.auth import get_user_model  # noqa: E402
from django.db import IntegrityError, transaction  # noqa: E402
from django.db.models import Max  # noqa: E402

from habits.models import Habit, HabitCompletion  # noqa: E402

from .models import HabitStreak, LevelUpNotification  # noqa: E402
from .periods import local_date, period_start, previous_period  # noqa: E402


MAX_PG_BIGINT = 9223372036854775807


def _is_valid_pk(value):
    return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= MAX_PG_BIGINT


class GamificationError(Exception):
    """A completion rule was broken; the message is safe to show to the user."""


@dataclass
class CompletionResult:
    completion: HabitCompletion
    streak: HabitStreak
    xp_earned: int
    levels_gained: list = field(default_factory=list)


def complete_habit(user, habit_id, note="", now=None):
    """Log a completion for the current period, award XP, update streak and level."""
    now = now or timezone.now()
    note = (note or "").strip()
    if len(note) > 255:
        raise GamificationError("A note can be at most 255 characters.")
    if not _is_valid_pk(habit_id):
        raise GamificationError("That habit could not be found.")
    User = get_user_model()
    with transaction.atomic():
        locked_user = User.objects.select_for_update().get(pk=user.pk)
        if not locked_user.is_active:  # BR-05
            raise GamificationError("Your account is deactivated.")
        try:
            habit = Habit.objects.select_for_update().get(pk=habit_id, user=locked_user)  # BR-06
        except Habit.DoesNotExist:
            raise GamificationError("That habit could not be found.")
        if not habit.is_active:  # BR-12
            raise GamificationError("This habit is inactive. Activate it before logging a completion.")

        period = period_start(habit.frequency, local_date(locked_user, now))  # BR-14 / BR-15: current period only
        already = f"You already completed “{habit.title}” this {habit.period_label}."
        if HabitCompletion.objects.filter(habit=habit, period_start=period).exists():
            raise GamificationError(already)
        try:
            with transaction.atomic():
                completion = HabitCompletion.objects.create(
                    habit=habit, user=locked_user, period_start=period, completed_at=now,
                    xp_earned=habit.xp_reward, note=note or None,  # BR-16: XP snapshot
                )
        except IntegrityError:
            raise GamificationError(already)

        streak, _ = HabitStreak.objects.select_for_update().get_or_create(habit=habit)
        if streak.last_completed_period == previous_period(habit.frequency, period):
            streak.current_streak += 1  # BR-21: the period right after the last completed one
        else:
            streak.current_streak = 1  # BR-22: a missed period resets the streak, this completion starts a new one
        streak.last_completed_period = period
        streak.longest_streak = max(streak.longest_streak, streak.current_streak)  # BR-23
        streak.save()

        old_level = locked_user.current_level_id
        locked_user.total_xp += habit.xp_reward
        locked_user.save(update_fields=["total_xp"])  # User.save() recalculates the level (BR-19/20)
        gained = list(Level.objects.filter(level_number__gt=old_level, level_number__lte=locked_user.current_level_id).order_by("level_number"))
        for level in gained:  # ISS-01: persistent notification, one per level reached
            LevelUpNotification.objects.get_or_create(user=locked_user, level=level)
    return CompletionResult(completion, streak, habit.xp_reward, gained)


def undo_completion(user, completion_id, now=None):
    """BR-17: only on the same calendar day. Removes the completion and deducts exactly the XP it awarded."""
    if not _is_valid_pk(completion_id):
        raise GamificationError("That completion could not be found.")
    now = now or timezone.now()
    User = get_user_model()
    with transaction.atomic():
        locked_user = User.objects.select_for_update().get(pk=user.pk)
        try:
            completion = HabitCompletion.objects.select_for_update().get(pk=completion_id, user=locked_user)  # BR-06
        except HabitCompletion.DoesNotExist:
            raise GamificationError("That completion could not be found.")
        if local_date(locked_user, completion.completed_at) != local_date(locked_user, now):
            raise GamificationError("A completion can only be undone on the day it was logged.")

        habit = Habit.all_objects.get(pk=completion.habit_id)
        streak = HabitStreak.objects.select_for_update().filter(habit=habit).first()
        if streak and streak.last_completed_period == completion.period_start:
            if streak.current_streak > 1:  # step back to the previous period of the run
                streak.current_streak -= 1
                streak.last_completed_period = previous_period(habit.frequency, completion.period_start)
            else:
                streak.current_streak = 0
                streak.last_completed_period = (
                    HabitCompletion.objects.filter(habit=habit).exclude(pk=completion.pk).aggregate(m=Max("period_start"))["m"]
                )
            streak.save()  # longest_streak is never reduced (BR-23)

        locked_user.total_xp = max(0, locked_user.total_xp - completion.xp_earned)  # BR-18
        locked_user.save(update_fields=["total_xp"])  # level is recalculated here too
        completion.delete()
    return habit


def effective_streak(habit, streak, user, now=None):
    """The streak to show right now. An active habit whose last completed period is older than the
    previous one has lapsed (BR-22); an inactive habit keeps its streak frozen (BR-12)."""
    if streak is None:
        return 0
    if not habit.is_active:
        return streak.current_streak
    prev = previous_period(habit.frequency, period_start(habit.frequency, local_date(user, now)))
    if streak.last_completed_period is None or streak.last_completed_period < prev:
        return 0
    return streak.current_streak


def freeze_streak(habit, now=None):
    """Called when a habit is deactivated: record any streak that had already lapsed, then freeze the rest."""
    streak = HabitStreak.objects.select_for_update().filter(habit=habit).first()
    if streak and streak.current_streak and effective_streak(habit, streak, habit.user, now) == 0:
        streak.current_streak = 0
        streak.save()


def resume_streak(habit, now=None):
    """Called when a habit is reactivated: the frozen streak carries on if it is completed in the first period."""
    streak = HabitStreak.objects.select_for_update().filter(habit=habit).first()
    if streak and streak.current_streak and streak.last_completed_period:
        prev = previous_period(habit.frequency, period_start(habit.frequency, local_date(habit.user, now)))
        if streak.last_completed_period < prev:
            streak.last_completed_period = prev
            streak.save()


def habit_states(user, habits, now=None):
    """Completion state of each given habit for its current period: whether it is done, whether it can still be
    undone (same day, BR-17) and its streak. Used by the dashboard to-do list and by the My habits page."""
    today = local_date(user, now)
    habits = list(habits)
    periods = {h.id: period_start(h.frequency, today) for h in habits}
    streaks = {s.habit_id: s for s in HabitStreak.objects.filter(habit__in=habits)}
    done = {(c.habit_id, c.period_start): c for c in HabitCompletion.objects.filter(
        user=user, habit__in=habits, period_start__in=set(periods.values()))}
    items = []
    for h in habits:
        completion = done.get((h.id, periods[h.id]))
        items.append({
            "habit": h,
            "completion": completion,
            "done": completion is not None,
            "can_undo": completion is not None and local_date(user, completion.completed_at) == today,  # BR-17
            "streak": effective_streak(h, streaks.get(h.id), user, now),
            "longest": streaks[h.id].longest_streak if h.id in streaks else 0,
        })
    return items


def todays_habits(user, now=None):
    """The daily to-do list: every active habit with its completion state for the current period (F-04 / F-06)."""
    habits = Habit.objects.filter(user=user, is_active=True).prefetch_related("tags")
    items = habit_states(user, habits, now)
    items.sort(key=lambda i: (i["done"], i["habit"].title.lower()))
    return items
