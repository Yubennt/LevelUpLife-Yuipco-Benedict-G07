from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from .models import MAX_ACTIVE_HABITS, Habit


class HabitError(Exception):
    """A habit rule was broken; the message is safe to show to the user."""


def active_habit_count(user):
    return Habit.objects.filter(user=user, is_active=True).count()


def check_can_add_active_habit(user):
    """BR-08: a user may have at most 20 active habits at a time."""
    if active_habit_count(user) >= MAX_ACTIVE_HABITS:
        raise HabitError(f"You already have {MAX_ACTIVE_HABITS} active habits. Deactivate or delete one first.")


def deactivate_habit(habit, now=None):
    """BR-12 / BR-13: an inactive habit has no reminder and takes no completions; its streak is frozen."""
    from gamification.services import freeze_streak

    with transaction.atomic():
        locked = Habit.objects.select_for_update().get(pk=habit.pk)
        freeze_streak(locked, now)
        locked.is_active = False
        locked.reminder_time = None
        locked.save(update_fields=["is_active", "reminder_time", "updated_at"])
    habit.is_active = locked.is_active
    habit.reminder_time = locked.reminder_time


def activate_habit(habit, now=None):
    from gamification.services import resume_streak

    User = get_user_model()
    with transaction.atomic():
        User.objects.select_for_update().get(pk=habit.user_id)
        locked = Habit.objects.select_for_update().get(pk=habit.pk)
        if not locked.is_active:
            check_can_add_active_habit(locked.user)  # BR-08
            locked.is_active = True
            locked.save(update_fields=["is_active", "updated_at"])
        resume_streak(locked, now)
    habit.is_active = locked.is_active


def soft_delete_habit(habit, now=None):
    """BR-11: soft delete. History, earned XP and badges are kept; the habit just disappears from the app."""
    with transaction.atomic():
        locked = Habit.objects.select_for_update().get(pk=habit.pk)
        locked.deleted_at = now or timezone.now()
        locked.is_active = False
        locked.reminder_time = None
        locked.save(update_fields=["deleted_at", "is_active", "reminder_time", "updated_at"])
    habit.deleted_at = locked.deleted_at
    habit.is_active = locked.is_active
    habit.reminder_time = locked.reminder_time
