from datetime import date, datetime, timedelta, timezone as dt_tz

from django.contrib.auth import get_user_model
from django.test import TestCase

from habits.models import Habit, HabitCompletion
from habits.services import activate_habit, deactivate_habit

from .models import HabitStreak
from .services import (GamificationError, complete_habit, effective_streak, todays_habits, undo_completion)

User = get_user_model()
PW = "Str0ng-pass-123"


def at(day, hour=12):
    """An aware UTC moment on 2026-11-<day>."""
    return datetime(2026, 11, day, hour, 0, tzinfo=dt_tz.utc)


def make_user(email="p@example.com", **kw):
    return User.objects.create_user(email=email, password=PW, display_name="P", **kw)


class EngineBase(TestCase):
    def setUp(self):
        self.user = make_user()
        self.habit = Habit.objects.create(user=self.user, title="Run", difficulty="MEDIUM")  # 20 XP

    def done(self, day, habit=None, hour=12):
        return complete_habit(self.user, (habit or self.habit).pk, now=at(day, hour))

    def streak(self, habit=None):
        return HabitStreak.objects.get(habit=habit or self.habit)

    def xp(self):
        return User.objects.get(pk=self.user.pk).total_xp


class CompletionTests(EngineBase):
    def test_awards_xp_by_difficulty_and_stores_snapshot_br16(self):
        for diff, xp in [("EASY", 10), ("MEDIUM", 20), ("HARD", 30)]:
            h = Habit.objects.create(user=self.user, title=f"h{diff}", difficulty=diff)
            r = self.done(1, h)
            self.assertEqual((r.xp_earned, r.completion.xp_earned), (xp, xp))
        self.assertEqual(self.xp(), 60)
        h.difficulty = "EASY"; h.save()  # later edits never change what was already earned
        self.assertEqual(HabitCompletion.objects.get(habit=h).xp_earned, 30)

    def test_br14_only_once_per_period(self):
        self.done(25)
        with self.assertRaisesMessage(GamificationError, "already completed"):
            self.done(25, hour=20)
        self.assertEqual(self.xp(), 20)
        self.assertEqual(HabitCompletion.objects.count(), 1)

    def test_weekly_habit_once_per_monday_to_sunday_week(self):
        w = Habit.objects.create(user=self.user, title="Review", frequency="WEEKLY", difficulty="EASY")
        self.done(23, w)       # Mon 23 Nov 2026
        with self.assertRaises(GamificationError):
            self.done(29, w)   # Sun 29 Nov: same week
        r = self.done(30, w)   # Mon 30 Nov: next week
        self.assertEqual(r.completion.period_start, date(2026, 11, 30))
        self.assertEqual(self.streak(w).current_streak, 2)

    def test_completion_period_uses_the_users_time_zone(self):
        manila = make_user("m@example.com", time_zone="Asia/Manila")  # UTC+8
        h = Habit.objects.create(user=manila, title="Stretch")
        a = complete_habit(manila, h.pk, now=datetime(2026, 11, 25, 15, 0, tzinfo=dt_tz.utc))  # 23:00 on the 25th in Manila
        b = complete_habit(manila, h.pk, now=datetime(2026, 11, 25, 17, 0, tzinfo=dt_tz.utc))  # 01:00 on the 26th in Manila
        self.assertEqual((a.completion.period_start, b.completion.period_start), (date(2026, 11, 25), date(2026, 11, 26)))

    def test_rejected_cases(self):
        deleted = Habit.objects.create(user=self.user, title="Gone")
        deleted.deleted_at = at(1); deleted.is_active = False; deleted.save()
        inactive = Habit.objects.create(user=self.user, title="Off", is_active=False)
        other = Habit.objects.create(user=make_user("o@example.com"), title="Theirs")
        for hid, msg in [(inactive.pk, "inactive"), (other.pk, "could not be found"), (deleted.pk, "could not be found"), (999999, "could not be found")]:
            with self.assertRaisesMessage(GamificationError, msg):
                complete_habit(self.user, hid, now=at(25))
        self.user.is_active = False; self.user.save()
        with self.assertRaisesMessage(GamificationError, "deactivated"):
            complete_habit(self.user, self.habit.pk, now=at(25))
        self.assertEqual(HabitCompletion.objects.count(), 0)

    def test_br20_level_up_reported_and_level_recalculated(self):
        self.user.total_xp = 90; self.user.save()
        r = self.done(25)  # 90 + 20 = 110 -> level 2 (needs 100)
        self.assertEqual([l.level_number for l in r.levels_gained], [2])
        self.assertEqual(User.objects.get(pk=self.user.pk).current_level_id, 2)
        r = self.done(26)
        self.assertEqual(r.levels_gained, [])

    def test_note_is_saved(self):
        r = complete_habit(self.user, self.habit.pk, note="  5 km  ", now=at(25))
        self.assertEqual(r.completion.note, "5 km")


class StreakTests(EngineBase):
    def test_br21_consecutive_days_increase_streak(self):
        for d in (23, 24, 25):
            self.done(d)
        s = self.streak()
        self.assertEqual((s.current_streak, s.longest_streak, s.last_completed_period), (3, 3, date(2026, 11, 25)))

    def test_br22_missed_period_resets_but_longest_is_kept_br23(self):
        for d in (20, 21, 22):
            self.done(d)
        self.done(25)  # missed 23 and 24
        s = self.streak()
        self.assertEqual((s.current_streak, s.longest_streak), (1, 3))

    def test_effective_streak_shows_zero_once_a_period_is_missed(self):
        self.done(23)
        self.done(24)
        h = Habit.objects.get(pk=self.habit.pk)
        s = self.streak()
        self.assertEqual(effective_streak(h, s, self.user, at(24, 23)), 2)  # still alive on the day
        self.assertEqual(effective_streak(h, s, self.user, at(25, 9)), 2)   # can still be saved today
        self.assertEqual(effective_streak(h, s, self.user, at(26, 9)), 0)   # a whole day was missed

    def test_weekly_streak_needs_consecutive_weeks(self):
        w = Habit.objects.create(user=self.user, title="Review", frequency="WEEKLY")
        self.done(2, w)
        self.done(9, w)
        self.assertEqual(self.streak(w).current_streak, 2)
        self.done(23, w)  # skipped the week of the 16th
        self.assertEqual((self.streak(w).current_streak, self.streak(w).longest_streak), (1, 2))


class UndoTests(EngineBase):
    def test_br17_undo_same_day_deducts_exactly_the_xp_and_allows_redo(self):
        r = self.done(25)
        undo_completion(self.user, r.completion.pk, now=at(25, 22))
        self.assertEqual(self.xp(), 0)
        self.assertFalse(HabitCompletion.objects.exists())
        self.done(25, hour=23)  # can log again after an undo
        self.assertEqual(self.xp(), 20)

    def test_br17_cannot_undo_on_a_later_day(self):
        r = self.done(25, hour=22)
        with self.assertRaisesMessage(GamificationError, "day it was logged"):
            undo_completion(self.user, r.completion.pk, now=at(26, 1))
        self.assertEqual(self.xp(), 20)

    def test_undo_day_boundary_follows_users_time_zone(self):
        manila = make_user("m@example.com", time_zone="Asia/Manila")
        h = Habit.objects.create(user=manila, title="Stretch")
        r = complete_habit(manila, h.pk, now=datetime(2026, 11, 25, 15, 0, tzinfo=dt_tz.utc))  # 23:00 Manila
        with self.assertRaises(GamificationError):  # 17:00 UTC is already the next day in Manila
            undo_completion(manila, r.completion.pk, now=datetime(2026, 11, 25, 17, 0, tzinfo=dt_tz.utc))
        undo_completion(manila, r.completion.pk, now=datetime(2026, 11, 25, 15, 30, tzinfo=dt_tz.utc))

    def test_undo_lowers_level_again(self):
        self.user.total_xp = 90; self.user.save()
        r = self.done(25)
        self.assertEqual(User.objects.get(pk=self.user.pk).current_level_id, 2)
        undo_completion(self.user, r.completion.pk, now=at(25, 20))
        u = User.objects.get(pk=self.user.pk)
        self.assertEqual((u.total_xp, u.current_level_id), (90, 1))

    def test_undo_steps_streak_back_but_never_lowers_longest(self):
        self.done(23); self.done(24)
        r = self.done(25)
        undo_completion(self.user, r.completion.pk, now=at(25, 20))
        s = self.streak()
        self.assertEqual((s.current_streak, s.longest_streak, s.last_completed_period), (2, 3, date(2026, 11, 24)))

    def test_undo_only_completion_resets_streak_to_zero(self):
        r = self.done(25)
        undo_completion(self.user, r.completion.pk, now=at(25, 20))
        s = self.streak()
        self.assertEqual((s.current_streak, s.last_completed_period), (0, None))

    def test_undo_after_a_reset_restores_zero_and_previous_history(self):
        self.done(20)
        r = self.done(25)  # reset to 1 after a gap
        undo_completion(self.user, r.completion.pk, now=at(25, 20))
        s = self.streak()
        self.assertEqual((s.current_streak, s.last_completed_period), (0, date(2026, 11, 20)))

    def test_br06_cannot_undo_someone_elses_completion(self):
        other = make_user("o@example.com")
        h = Habit.objects.create(user=other, title="Theirs")
        r = complete_habit(other, h.pk, now=at(25))
        with self.assertRaisesMessage(GamificationError, "could not be found"):
            undo_completion(self.user, r.completion.pk, now=at(25))
        self.assertEqual(User.objects.get(pk=other.pk).total_xp, 10)

    def test_br18_xp_never_goes_negative(self):
        r = self.done(25)
        User.objects.filter(pk=self.user.pk).update(total_xp=5)  # simulate drift
        undo_completion(self.user, r.completion.pk, now=at(25, 20))
        self.assertEqual(self.xp(), 0)


class FreezeResumeTests(EngineBase):
    def test_br12_streak_is_frozen_while_inactive_and_continues_after_reactivation(self):
        for d in (1, 2, 3):
            self.done(d)
        habit = Habit.objects.get(pk=self.habit.pk)
        deactivate_habit(habit, now=at(3, 20))
        self.assertEqual(effective_streak(Habit.objects.get(pk=habit.pk), self.streak(), self.user, at(20)), 3)  # still 3 weeks later
        activate_habit(Habit.all_objects.get(pk=habit.pk), now=at(10))
        self.done(10)
        s = self.streak()
        self.assertEqual((s.current_streak, s.longest_streak), (4, 4))

    def test_streak_that_had_already_lapsed_is_not_revived_by_the_freeze(self):
        for d in (1, 2, 3):
            self.done(d)
        deactivate_habit(Habit.objects.get(pk=self.habit.pk), now=at(6))  # missed the 4th and 5th first
        self.assertEqual(self.streak().current_streak, 0)
        activate_habit(Habit.all_objects.get(pk=self.habit.pk), now=at(10))
        self.done(10)
        s = self.streak()
        self.assertEqual((s.current_streak, s.longest_streak), (1, 3))

    def test_undo_after_reactivation_keeps_the_frozen_streak(self):
        for d in (1, 2, 3):
            self.done(d)
        deactivate_habit(Habit.objects.get(pk=self.habit.pk), now=at(3, 20))
        activate_habit(Habit.all_objects.get(pk=self.habit.pk), now=at(10))
        r = self.done(10)
        undo_completion(self.user, r.completion.pk, now=at(10, 20))
        self.done(10, hour=21)
        self.assertEqual(self.streak().current_streak, 4)


class TodaysListTests(EngineBase):
    def test_states_ordering_and_undo_flag(self):
        b = Habit.objects.create(user=self.user, title="Another", difficulty="EASY")
        Habit.objects.create(user=self.user, title="Hidden", is_active=False)
        self.done(25, self.habit)
        items = todays_habits(self.user, now=at(25, 18))
        self.assertEqual([i["habit"].title for i in items], ["Another", "Run"])  # to-do first, done last; inactive hidden
        self.assertEqual([(i["done"], i["can_undo"], i["streak"]) for i in items], [(False, False, 0), (True, True, 1)])
        later = todays_habits(self.user, now=at(26, 8))
        self.assertEqual([(i["done"], i["streak"]) for i in later], [(False, 0), (False, 1)])  # new day: due again, streak alive

    def test_weekly_habit_stays_done_for_the_whole_week(self):
        w = Habit.objects.create(user=self.user, title="Review", frequency="WEEKLY")
        self.done(23, w)
        item = [i for i in todays_habits(self.user, now=at(27)) if i["habit"].pk == w.pk][0]
        self.assertTrue(item["done"])
        self.assertFalse(item["can_undo"])  # logged on a different day
