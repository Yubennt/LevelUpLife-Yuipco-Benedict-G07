# LevelUp Life: A Gamified Habit and Goal Tracking System

Student: Yuipco, Benedict E. · CSIT327 Information Management 2 · Section G07
Design reference: *LevelUp Life SDD v2*

**Stack:** Django (server-rendered templates) · PostgreSQL, with Supabase used only as hosted PostgreSQL ·
Django's built-in authentication with a custom user model (Supabase Auth is **not** used) · Django Admin for administrators.

## Core feature: Habit Quests (habit tracking with XP, levels and streaks)

LevelUp Life exists to make everyday habits feel like progress. The core feature is the full loop a user goes through every day:

1. **Create habits** (daily or weekly, with a difficulty and optional tags and reminder time).
2. **Complete them** from the *Today's habits* list on the dashboard or from the habit's page.
3. **Earn XP**: Easy = 10, Medium = 20, Hard = 30 per completion. XP raises the user's **level** (level *n* needs 50 × n × (n − 1) XP).
4. **Build streaks** by completing a habit in consecutive days (or weeks). Missing a full period resets the current streak; the longest streak is always kept.
5. **Undo** a completion on the same day if it was a mistake; the XP is taken back.

| SDD feature | In this increment |
|---|---|
| F-03 Habit Management | Create, view, edit, soft-delete, activate/deactivate habits; tags (many-to-many) |
| F-04 Habit Completion Logging | Complete for the current period, optional note, same-day undo |
| F-05 Gamification Engine | XP, level recalculation, current and longest streaks, level-up messages |
| F-06 Dashboard | Level and XP bar, today's habits, best streak; admin overview |
| F-07 Search and Filtering (habits) | Search by title; filter by frequency, status and tag |
| F-12 Data Integrity Monitoring | Admin dashboard compares each user's total XP with the sum of their completions |

**Roles.** *Users* manage and complete only their own habits (`/habits/`, user dashboard). *Admins* (`is_staff`) do not use the habit pages; they see system-wide habit statistics and the integrity checks on the admin dashboard and can view (read-only) every habit, completion and streak in Django Admin.

**Tables (SDD 4.3):** `habits`, `tags`, `habit_tags` (many-to-many), `habit_completions`, `habit_streaks` (one-to-one with habits), on top of `users` and `levels` from the Account feature.

**Business rules enforced** (in the database where possible, otherwise in forms/services): BR-06 own records only · BR-07 title/frequency/difficulty · BR-08 max 20 active habits · BR-09 unique title per user (case-insensitive, ignoring deleted) · BR-10 tag rules · BR-11 soft delete keeps history · BR-12 inactive habits take no completions and keep their streak frozen · BR-13 reminder only on active habits · BR-14/15 one completion per day/week, current period only, in the user's time zone · BR-16 XP by difficulty, stored on the completion · BR-17 same-day undo · BR-18 XP never negative · BR-19/20 level from XP · BR-21 to 23 streaks.
All XP, level and streak updates run in one `transaction.atomic()` with `select_for_update()` so two simultaneous requests cannot double-award XP.

### Standard features (Project Development 1)
Registration, login/logout with lockout (5 failed attempts → 15 minutes), role-based dashboards, and profile view/edit are unchanged and covered by tests.

### Not built yet
Badges (F-10 and badge unlocking), reminder delivery and notifications (F-09), history/analytics reports (F-08), and the *Level-up* notification record (level-ups are currently shown as on-screen messages).

## Setup
```bash
git clone https://github.com/Yubennt/LevelUpLife-Yuipco-Benedict-G07.git
cd LevelUpLife-Yuipco-Benedict-G07
python -m venv venv
venv\Scripts\activate            # Windows   (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt

copy .env.example .env           # macOS/Linux: cp .env.example .env
# edit .env: set DJANGO_SECRET_KEY and DATABASE_URL (local PostgreSQL or Supabase)

python manage.py migrate         # creates all tables and seeds the levels table
python manage.py seed_demo       # optional: creates the test accounts below with sample habits
python manage.py runserver
```
Open http://127.0.0.1:8000/. Create your own administrator with `python manage.py createsuperuser`.

### Database
Set `DATABASE_URL` in `.env`. SQLite is intentionally rejected.
- **Local PostgreSQL:** create a database named `levelup_life`, then `postgresql://postgres:<password>@localhost:5432/levelup_life`
- **Supabase:** Project Settings > Database > Connection string (URI), keep `?sslmode=require`. Use it only as PostgreSQL.

### Test accounts (created by `python manage.py seed_demo`)
| Role | Email | Password |
|---|---|---|
| Admin | admin@levelup.test | Admin-pass-123 |
| User | demo@levelup.test | Demo-pass-123 |
| User | friend@levelup.test | Friend-pass-123 |

### Tests
```bash
python manage.py test
```
The suite covers accounts, habit CRUD and validation, the XP/level/streak engine (including time zones, weekly periods, undo and frozen streaks), dashboards and role access.

## Branching
`main` (stable, no direct commits) ← `develop` (integration) ← `feature/<name>`, merged only through Pull Requests; merged feature branches are kept.

| Branch | Pull Requests | Contents |
|---|---|---|
| `feature/habit-management` | #1 and #3 (first version), then a new PR | Habit management rebuilt to the SDD: models, constraints, CRUD, tags, search and filters |
| `feature/habit-logging-gamification` | #2 (first version), then a new PR | Completion logging, XP, levels, streaks, undo, dashboards, integrity check, demo data |
| `docs/pd2-completion-report` | merged into `develop` | PD2 implementation and completion report (PDF) |

When the increment was finished, `develop` was merged into `main` by Pull Request.

## Layout
```
levelup_life/   settings and root urls
accounts/       User model, auth forms/validators, timezone middleware, profile, Django Admin setup
habits/         Habit, Tag, HabitTag, HabitCompletion models; forms, views, templates; seed_demo command
gamification/   Level, HabitStreak models; XP/level/streak services; period (day/week) helpers
dashboard/      landing page, role router, user and admin dashboards
templates/      Django templates      static/css/   stylesheet
```
