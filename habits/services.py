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

    freeze_streak(habit, now)
    habit.is_active = False
    habit.reminder_time = None
    habit.save(update_fields=["is_active", "reminder_time", "updated_at"])


def activate_habit(habit, now=None):
    check_can_add_active_habit(habit.user)  # BR-08
    habit.is_active = True
    habit.save(update_fields=["is_active", "updated_at"])
    from gamification.services import resume_streak

    resume_streak(habit, now)


def soft_delete_habit(habit, now=None):
    """BR-11: soft delete. History, earned XP and badges are kept; the habit just disappears from the app."""
    from django.utils import timezone

    habit.deleted_at = now or timezone.now()
    habit.is_active = False
    habit.reminder_time = None
    habit.save(update_fields=["deleted_at", "is_active", "reminder_time", "updated_at"])
