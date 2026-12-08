# LevelUp Life: A Gamified Habit and Goal Tracking System

Student: Yuipco, Benedict E. · CSIT327 Information Management 2 · Section G07
Design reference: *LevelUp Life SRS/SDD (final, in `docs/`)*

| | |
|---|---|
| **Deployment link** | https://levelup-life-tkak.onrender.com |
| **GitHub repository** | https://github.com/Yubennt/LevelUpLife-Yuipco-Benedict-G07 |
| **Final SRS/SDD** | `docs/LevelUpLife-Yuipco-Benedict-G07-SRS.pdf` |

### Test accounts on the deployed site (test passwords only)
| Role | Email | Password |
|---|---|---|
| Admin | admin@levelup.test | Admin-pass-123 |
| User | demo@levelup.test | Demo-pass-123 |
| User | friend@levelup.test | Friend-pass-123 |

On the login page choose **Player** or **Admin** to match the account. `demo@levelup.test` has sample habits, completions and streaks for trying the core feature. The first visit after a quiet period can take about a minute because Render's free plan puts the service to sleep.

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
Badges (F-10 and badge unlocking), reminder delivery (F-09; a reminder time can be saved but nothing is sent yet), and history/analytics reports (F-08). Every level reached is stored as a level-up notification (PD3, ISS-01), shown in the small bell in the top bar and read-only in Django Admin. There is no separate notifications page.

## Local Setup Steps

You need **Python 3.12 or newer** and a **PostgreSQL database** (a free Supabase project, or PostgreSQL installed on your computer). The system is built for PostgreSQL (SDD 1.2), so there is no SQLite option.

1. **Clone the repository:**

   ```bash
   git clone https://github.com/Yubennt/LevelUpLife-Yuipco-Benedict-G07.git
   cd LevelUpLife-Yuipco-Benedict-G07
   ```

2. **Create and activate a virtual environment:**

   ```bash
   python -m venv venv
   # Windows PowerShell:
   .\venv\Scripts\Activate.ps1
   # Windows Command Prompt:
   venv\Scripts\activate.bat
   # macOS / Linux:
   source venv/bin/activate
   ```

   If PowerShell blocks the activation script, use Command Prompt instead. Your prompt should now start with `(venv)`.

3. **Install dependencies:**

   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment variables.** Copy `.env.example` to `.env` and set your values:

   ```bash
   copy .env.example .env      # Windows   (macOS/Linux: cp .env.example .env)
   ```

   ```dotenv
   SECRET_KEY=replace-with-a-secure-secret-key
   DEBUG=True
   ALLOWED_HOSTS=localhost,127.0.0.1
   CSRF_TRUSTED_ORIGINS=

   # PostgreSQL / Supabase (Session pooler) settings
   DB_NAME=postgres
   DB_USER=postgres.your-project-ref
   DB_PASSWORD=your-database-password
   DB_HOST=aws-0-your-region.pooler.supabase.com
   DB_PORT=5432
   DB_SSLMODE=require
   ```

   Generate a secret key with `python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"`. The `.env` file is listed in `.gitignore`: **never commit it**, and never paste your database password into a chat, screenshot or issue.

5. **Set up the database.** Choose one:

   - **Supabase (free):** create a project at [supabase.com](https://supabase.com), then open **Connect → Session pooler** and copy the values into `.env`: the user is `postgres.<project-ref>`, the host ends in `pooler.supabase.com`, the port is `5432`. Keep `DB_SSLMODE=require`. Use the Session pooler, not the "Direct connection" (it needs IPv6, which many home and school networks do not have).
   - **Local PostgreSQL:** create an empty database, then use `DB_HOST=localhost`, `DB_USER=postgres`, `DB_NAME=levelup_life`, your own `DB_PASSWORD` and `DB_SSLMODE=prefer`:

     ```bash
     psql -U postgres -c "CREATE DATABASE levelup_life;"
     ```

   Use **one empty database per project**. Pointing two different Django projects at the same database mixes their tables and breaks migrations. An older `.env` that uses a single `DATABASE_URL=postgresql://user:password@host:5432/dbname` line still works when `DB_HOST` is empty.

6. **Run database migrations and the optional demo data:**

   ```bash
   python manage.py migrate
   python manage.py seed_demo
   ```

   `migrate` creates all tables and seeds the 100 levels. `seed_demo` creates the test accounts below with sample habits.

7. **Run the development server:**

   ```bash
   python manage.py runserver
   ```

   Open http://127.0.0.1:8000/. To create your own administrator, run `python manage.py createsuperuser` (Django Admin is at `/django-admin/`).

8. **Run the tests** (see [Tests](#tests)):

   ```bash
   python manage.py test
   ```

### Test accounts (created by `python manage.py seed_demo`)
| Role | Email | Password |
|---|---|---|
| Admin | admin@levelup.test | Admin-pass-123 |
| User | demo@levelup.test | Demo-pass-123 |
| User | friend@levelup.test | Friend-pass-123 |

### Configuration (`.env`, never committed)
| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Required. The app refuses to start without it. |
| `DEBUG` | `False` by default. Use `True` only for local development. With `False` the custom 400/403/404/500 pages are shown. |
| `ALLOWED_HOSTS` | Comma-separated host names, for example `localhost,127.0.0.1` locally or `.onrender.com` on Render. |
| `CSRF_TRUSTED_ORIGINS` | Comma-separated origins with `https://`, needed behind HTTPS (the Render address is added automatically). |
| `HTTPS` | `True` turns on secure cookies, the HTTPS redirect and HSTS. Render turns it on automatically; keep it `False` locally. |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_SSLMODE` | PostgreSQL / Supabase connection. `DB_PORT` defaults to `5432` and `DB_SSLMODE` to `require`. |
| `DATABASE_URL` | Older single-string alternative to the `DB_*` values (used only when `DB_HOST` is empty). |

The earlier names `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS` and `DJANGO_HTTPS` still work, so an existing `.env` keeps running.

To preview the custom 404 and 500 pages locally, set `DEBUG=False` in `.env` and run `python manage.py runserver`. The CSS and JavaScript still load because the app serves its own static files (WhiteNoise).

## Deploy to Render with Supabase

Render runs the Django app, and Supabase hosts the PostgreSQL database. The repository includes `render.yaml` (Blueprint), `build.sh` (build step) and a `/healthz/` health check, so most of the setup is automatic.

1. **Create the database.** In Supabase create a project (note the database password), then open **Connect → Session pooler** and keep the host, user and port handy.
2. **Push the code** to GitHub (`main`). The repository must not contain `.env`.
3. **Create the service on Render.** Choose **New → Blueprint**, select this repository, and Render reads `render.yaml`. Fill in the values it asks for:

   | Variable | Value |
   |---|---|
   | `DB_USER` | `postgres.<project-ref>` from the Supabase Session pooler |
   | `DB_PASSWORD` | your Supabase database password |
   | `DB_HOST` | `aws-0-<region>.pooler.supabase.com` |
   | `DJANGO_SUPERUSER_EMAIL` and `DJANGO_SUPERUSER_PASSWORD` | optional: the first administrator, created on deploy |

   `SECRET_KEY` is generated by Render, and `DEBUG=False`, `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` (set to the Render address, `levelup-life-tkak.onrender.com`), `DB_NAME=postgres`, `DB_PORT=5432` and `DB_SSLMODE=require` are already set in the file. Nothing secret is stored in the repository: `SECRET_KEY`, `DB_USER`, `DB_PASSWORD` and `DB_HOST` live only in the Render dashboard (**Environment**).

   *Without a Blueprint:* create a **Web Service** (Python) with **Build Command** `bash build.sh`, **Start Command** `gunicorn levelup_life.wsgi:application --bind 0.0.0.0:$PORT --workers 2`, **Health Check Path** `/healthz/`, and the same environment variables.
4. **Wait for the first deploy.** `build.sh` installs the packages, collects the static files and runs the migrations on Supabase. The site opens at `https://<service-name>.onrender.com`.
5. **Add the test accounts and sample data.** From your computer, with your `.env` pointing at the same Supabase project, run `python manage.py seed_demo` (safe to repeat; existing accounts are skipped).
6. **Check the live site.** Open it over HTTPS, log in with each test account, complete a habit, open the admin dashboard, and visit a wrong address such as `/nope/` to see the custom 404 page (not a Django debug page).

Notes: on Render's free plan the service sleeps after about 15 minutes without visitors, so the first request afterwards is slow, and free Supabase projects pause after a week without activity (resume them in the dashboard). Keep all secrets in the Render dashboard, never in the repository. If you add a custom domain, add it to `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`.

## Appearance and interface

The theme button (sun or moon icon) in the top bar opens the appearance panel: **Light or Dark**, and **10 solid colors** (Blue, Indigo, Sky, Teal, Emerald, Violet, Pink, Rose, Amber, Slate). The choice is saved in your browser (`localStorage`), applied before the page paints, and the first visit follows your system's light/dark setting.

- **Frosted-glass panes:** cards, the top bar and the dropdowns are translucent glass that blurs a soft glow of your accent color behind them. The glass has separate light and dark values, and falls back to solid surfaces in browsers without `backdrop-filter` or when the device asks for reduced transparency.
- **Home page** (for visitors) scrolls through *Start* (a clickable quest board), *The game* (the three rules: XP by difficulty, streaks, the level curve), *Plan your climb* (how many days each level takes) and *What's inside*. The matching item in the top bar highlights as you scroll, and when you click it.
- **Notifications bell:** players get a small bell to the left of *Log out*. A badge shows unread level-ups, and the dropdown lists the latest ones with a *Mark all as read* button (SDD F-09, BR-20). There is no separate notifications page, and players only ever see their own.
- **My habits** shows a Complete or Undo button on every habit row, like the dashboard, and returns you to the same filtered list afterwards. Inactive habits cannot be completed, so they have no button.
- **Motion:** buttons, cards and rows lift on hover, lists rise in, and pages cross-fade when you move between them (Chrome and Safari; other browsers simply load the page). Everything is switched off for people who ask their device for reduced motion.

**If a page looks unstyled** (boxes touching, plain lists, a missing scroll highlight), the browser is showing an old copy of the CSS or JavaScript. Stop the server and start it again, then press `Ctrl+F5` in the browser. The app now adds `?v=<file modified time>` to its CSS and JavaScript addresses, so after a restart a changed file is always fetched again.

## Tests
The tests need the same PostgreSQL connection as the app (`.env`); Django creates and removes a temporary `test_<name>` database, so your real data is never touched. The database user must be allowed to create databases (the default `postgres` user is; on Supabase use a local PostgreSQL for testing).
```bash
# 1. activate the virtual environment and make sure .env exists (see Local Setup Steps)
# 2. run the full test suite (accounts, habits, gamification, dashboard, deployment): all tests must pass
python manage.py test

# run one app, one file, or with verbose output
python manage.py test habits -v 2
python manage.py test gamification.test_levelup_notifications
python manage.py test accounts.test_pd3_security
python manage.py test dashboard.test_ui levelup_life
```
Currently **203 tests, all passing**. The suite covers accounts (registration, login lockout, role dashboards, profile), habit CRUD and validation, the XP/level/streak engine (including time zones, weekly periods, undo and frozen streaks), access control, CSRF enforcement, atomic transactions, XSS escaping, pagination, custom error pages, level-up records and the notifications bell, the landing page, scroll highlight, theme picker, glass styles and animations, the Complete/Undo buttons on My habits, the database settings read from `.env`, the health check and the Render files. Tests run against a temporary database, so they take a few minutes when the database is remote.

## Branching
`main` (stable, no direct commits) ← `develop` (integration) ← work branches (`feature/<name>`, `fix/<issue>`, `hardening/<area>`, `test/<area>`), merged only through Pull Requests; merged branches are kept.

| Branch | Pull Requests | Contents |
|---|---|---|
| `feature/habit-management` | #1 and #3 (first version), then a new PR | Habit management rebuilt to the SDD: models, constraints, CRUD, tags, search and filters |
| `feature/habit-logging-gamification` | #2 (first version), then a new PR | Completion logging, XP, levels, streaks, undo, dashboards, integrity check, demo data |
| `docs/pd2-completion-report` | merged into `develop` | PD2 implementation and completion report (PDF) |
| `fix/iss-01-levelup-notifications` | PD3 | Persistent level-up notifications (ISS-01), honest reminder help text (ISS-02) |
| `hardening/security-settings` | PD3 | the unsafe-HTML template filter removed, HTTPS/cookie settings from `.env`, friendly CSRF-failure page |
| `test/core-feature-tests` | PD3 | Notification, security and standard-feature regression tests |
| `hardening/core-feature-fixes` | PD3 | Custom 400/403/404/500 pages, paginated completion history, hardening tests |
| `docs/pd3-hardening-report` | PD3 | PD3 hardening report (PDF in `docs/`) |
| `feature/ui-round3-login-role` | PD4 (PR #31) | Redesigned interface (themes, frosted glass, fading grid backdrop, scroll highlight, versioned CSS/JS), Complete/Undo on every habit row, level-up bell, Player/Admin login choice with a Django Admin link, and the Render/Supabase deployment files (`render.yaml`, `build.sh`, WhiteNoise, gunicorn, `/healthz/`) |
| `deploy/production-domain` | PD4 | Deployment domain written into `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` in `render.yaml` |
| `docs/final-srs-readme` | PD4 | Final SRS/SDD (PDF in `docs/`), deployment link and test accounts in this README |

When each increment was finished, `develop` was merged into `main` by Pull Request (PD4: #32).

## Layout
```
levelup_life/   settings, database settings from .env (dbconfig.py), root urls, health check
accounts/       User model, auth forms/validators, timezone middleware, profile, Django Admin setup
habits/         Habit, Tag, HabitTag, HabitCompletion models; forms, views, templates; seed_demo command
gamification/   Level, HabitStreak models; XP/level/streak services; period (day/week) helpers
dashboard/      landing page, role router, user and admin dashboards
templates/      Django templates      static/       css/style.css, js/theme.js, js/landing.js
render.yaml     Render Blueprint      build.sh      Render build step (install, collectstatic, migrate)
```