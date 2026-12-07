from django.contrib import messages
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from gamification.models import HabitStreak
from gamification.periods import local_date
from gamification.services import (MAX_PG_BIGINT, GamificationError, complete_habit, effective_streak,
                                   habit_states, undo_completion)

from accounts.decorators import member_required

from .forms import HabitForm
from .models import Frequency, Habit, HabitCompletion, Tag
from .services import HabitError, activate_habit, deactivate_habit, soft_delete_habit


def get_own_habit(request, pk):
    """BR-06: users can only reach their own habits; anything else is a 404."""
    if pk < 1 or pk > MAX_PG_BIGINT:
        raise Http404
    return get_object_or_404(Habit.objects.prefetch_related("tags"), pk=pk, user=request.user)


@member_required
def habit_list(request):
    """Read: the signed-in user's own habits, with search and filters (F-07)."""
    habits = Habit.objects.filter(user=request.user).prefetch_related("tags")
    q = request.GET.get("q", "").strip()[:100]
    frequency = request.GET.get("frequency", "")
    status = request.GET.get("status", "")
    tag = request.GET.get("tag", "")
    if q:
        habits = habits.filter(title__icontains=q)
    if frequency in Frequency.values:
        habits = habits.filter(frequency=frequency)
    if status == "active":
        habits = habits.filter(is_active=True)
    elif status == "inactive":
        habits = habits.filter(is_active=False)
    if tag.isdigit() and 1 <= int(tag) <= MAX_PG_BIGINT:
        habits = habits.filter(tags__id=int(tag), tags__user=request.user).distinct()
    habits = list(habits.order_by("-is_active", "title"))
    context = {
        "habits": habits,
        "items": habit_states(request.user, habits),  # same order; adds done / undo / streak for the Complete and Undo buttons
        "user_tags": Tag.objects.filter(user=request.user),
        "frequencies": Frequency.choices,
        "filters": {"q": q, "frequency": frequency, "status": status, "tag": tag},
        "is_filtered": any([q, frequency, status, tag]),
    }
    return render(request, "habits/list.html", context)


@member_required
def habit_create(request):
    form = HabitForm(request.POST if request.method == "POST" else None, user=request.user)
    if request.method == "POST":
        if form.is_valid():
            try:
                habit = form.save()
            except HabitError as exc:
                form.add_error(None, str(exc))
            except IntegrityError:
                form.add_error("title", "You already have a habit with this title.")
            else:
                messages.success(request, f"Habit “{habit.title}” created. Each completion earns {habit.xp_reward} XP.")
                return redirect("habit_list")
        messages.error(request, "Please fix the errors below.")
    return render(request, "habits/form.html", {"form": form, "heading": "New habit", "submit_label": "Create habit"})


def redirect_back(request, fallback):
    """Return to the page the button was on (only to this site) after a POST."""
    target = request.POST.get("next", "")
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return redirect(target)
    return redirect(fallback)


@member_required
def habit_detail(request, pk):
    habit = get_own_habit(request, pk)
    streak = HabitStreak.objects.filter(habit=habit).first()
    completions_qs = HabitCompletion.objects.filter(habit=habit, user=request.user)
    paginator = Paginator(completions_qs, 30)
    history = paginator.get_page(request.GET.get("page"))
    today = local_date(request.user)
    today_done = next(
        (c for c in completions_qs.order_by("-completed_at")[:5] if local_date(request.user, c.completed_at) == today),
        None,
    )
    context = {
        "habit": habit,
        "history": history,
        "undo_id": today_done.id if today_done else None,
        "completion_count": paginator.count,
        "current_streak": effective_streak(habit, streak, request.user),
        "longest_streak": streak.longest_streak if streak else 0,
    }
    return render(request, "habits/detail.html", context)


@member_required
def habit_edit(request, pk):
    habit = get_own_habit(request, pk)
    form = HabitForm(request.POST if request.method == "POST" else None, instance=habit, user=request.user)
    if request.method == "POST":
        if form.is_valid():
            try:
                form.save()
            except HabitError as exc:
                form.add_error(None, str(exc))
            except IntegrityError:
                form.add_error("title", "You already have a habit with this title.")
            else:
                messages.success(request, f"Habit “{habit.title}” updated.")
                return redirect("habit_detail", pk=habit.pk)
        messages.error(request, "Please fix the errors below.")
    return render(request, "habits/form.html", {"form": form, "heading": f"Edit “{habit.title}”", "submit_label": "Save changes"})


@member_required
def habit_delete(request, pk):
    habit = get_own_habit(request, pk)
    if request.method == "POST":
        soft_delete_habit(habit)
        messages.success(request, f"Habit “{habit.title}” deleted. Your completion history and XP are kept.")
        return redirect("habit_list")
    return render(request, "habits/confirm_delete.html", {"habit": habit})


@member_required
@require_POST
def habit_toggle(request, pk):
    habit = get_own_habit(request, pk)
    try:
        if habit.is_active:
            deactivate_habit(habit)
            messages.success(request, f"“{habit.title}” is now inactive. It won\u2019t appear in your daily list.")
        else:
            activate_habit(habit)
            messages.success(request, f"“{habit.title}” is active again.")
    except HabitError as exc:
        messages.error(request, str(exc))
    return redirect("habit_detail", pk=habit.pk)


@member_required
@require_POST
def habit_complete(request, pk):
    """F-04: log the completion for the current day/week and show what it earned."""
    habit = get_own_habit(request, pk)
    try:
        result = complete_habit(request.user, habit.pk, note=request.POST.get("note", ""))
    except GamificationError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, f"+{result.xp_earned} XP for “{habit.title}”. Streak: {result.streak.current_streak}.")
        for level in result.levels_gained:
            messages.success(request, f"Level up! You reached level {level.level_number}: {level.title}.")
    return redirect_back(request, "dashboard")


@member_required
@require_POST
def completion_undo(request, pk):
    """Undo a completion logged earlier today. The XP it gave is taken back."""
    try:
        habit = undo_completion(request.user, pk)
    except GamificationError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, f"Completion for “{habit.title}” undone and its XP removed.")
    return redirect_back(request, "dashboard")
