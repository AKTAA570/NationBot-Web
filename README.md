# National Management — Web Edition

The same nation-simulation game as the original Discord bot (economy,
government, military, and magical Septarch/Warden protectors) — rebuilt as
a website. Runs on [Render](https://render.com) with [Neon](https://neon.tech)
Postgres as the external database instead of Discord + a local JSON file.

Every slash command from the bot has a 1:1 equivalent here:

| Bot cog | Web page |
|---|---|
| `cogs/government.py` | `/government`, `/help` |
| `cogs/septarchs.py` | `/septarchs` (info, threats, battle, rest, challenge, protector, mp_budget, constituency) |
| `cogs/economy.py` | `/economy` (treasury, budgets, loans) |
| `cogs/economy_governance.py` | `/economy` (proposals/votes, audits, scandals, crises, reports, `/graph/<type>`, leaderboard, awards) |
| `cogs/projects.py` | `/projects` |
| `cogs/military.py` | `/military` (status, inventory, units, trade, deploy, upgrade, bases, nations) |
| `cogs/admin.py` | `/admin` (save, CSV export) + user/role management |

Background loops that used to `tasks.loop(hours=24)` and post to a Discord
channel (threat escalation, economic update, military maintenance, magical
evolution) now run the same way via APScheduler and post to an in-app
"Recent Announcements" feed on the dashboard instead.

## Why Discord roles became "account roles"

There's no Discord server to source role membership from anymore, so an
Admin account assigns the exact same role strings the bot checked
(`Admin`, `Finance Minister`, `Secretary of Defense`, `OC Leader`, `MP`,
`MP-<State>-<Number>`, `President`, `Prime Minister`, `Defense Secretary`,
`Healthcare Secretary`, etc) to user accounts from `/admin`. The
Septarch/political-office conflict rule (`utils.can_hold_office` /
`on_member_update` in the bot) is enforced when a role is *assigned*,
since there's no live "role changed" event on the web to react to
afterwards.

The very first account ever registered on a fresh deployment automatically
becomes Admin, so there's always a way to bootstrap role assignment.

## Local development

```bash
cd nationbot_web
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in DATABASE_URL (see "Set up Neon" below) and SECRET_KEY
python app.py           # http://localhost:5000
```

## Set up Neon (the external database)

1. Create a free project at [neon.tech](https://neon.tech).
2. On the project dashboard, open **Connection Details**, choose the
   **Pooled connection** string (works better with gunicorn than the
   direct one), and copy it. It looks like:
   ```
   postgresql://USER:PASSWORD@ep-xxxx-pooler.REGION.aws.neon.tech/neondb?sslmode=require
   ```
3. Put that in `DATABASE_URL`. That's it — `db.init_db()` creates the
   `users`, `user_roles`, and `game_state` tables automatically the first
   time the app boots, so there's no separate migration step.

## Deploy to Render

**Option A — Blueprint (recommended):** push this folder to a GitHub repo,
then in Render click **New → Blueprint** and point it at the repo.
`render.yaml` is already set up — Render will ask for `DATABASE_URL` (paste
your Neon connection string) and auto-generate `SECRET_KEY`.

**Option B — Manual web service:**
1. New → Web Service → connect your repo.
2. Runtime: Python 3.
3. Build command: `pip install -r requirements.txt`
4. Start command: `gunicorn -w 1 --threads 4 --timeout 120 -b 0.0.0.0:$PORT app:app`
5. Add environment variables `DATABASE_URL` (your Neon string) and
   `SECRET_KEY` (any random string).

### Why `-w 1` (one worker)

Just like the original bot kept its entire `game_state` as one in-memory
Python dict, this app does the same — it's loaded from Postgres on boot,
mutated in memory on every request for speed, and written back to Postgres
every 5 minutes plus after every mutating action and on shutdown. Running
more than one gunicorn worker would give each worker its own separate copy
of that dict, which would silently diverge. Postgres is the durable copy
across restarts/deploys; the single in-memory dict is what every request
actually reads and writes, exactly like the original single-process bot.
If you outgrow a single worker, the fix is the same one the original
README hints at for the bot itself: move `game_state` into the database
as the source of truth per-request instead of an in-memory cache.

## What's different from the bot, and why

- **Auth**: normal username/password accounts (Flask-Login) instead of
  Discord identity. Roles are assigned by an Admin instead of by a server
  owner dragging Discord roles onto members.
- **Announcements**: the bot posted background-loop events to a Discord
  channel; the web app appends them to `state["announcements"]`, shown as
  a feed on the dashboard.
- **Graphs**: `/show_graph` rendered PNGs with matplotlib server-side. The
  web version renders the same three graphs (departments, threats,
  military readiness) client-side with Chart.js at `/graph/<type>` —
  lighter to run on a small Render instance, same data.
- **Setting government offices**: the bot had no command for this because
  Discord role assignment handled it implicitly (whoever had the
  "President" role was President). The web app adds one small Admin-only
  form for this on `/government` since there's no equivalent implicit
  signal.
- Every actual game rule — battle effectiveness math, threat escalation,
  loan interest/repayment accounting, project delay costs, military
  maintenance shortfalls, audit finding thresholds, scandal/crisis
  templates, MP budget/constituency development — is unchanged from the
  original cogs.

## New since the first version

- **Elections** (`/elections`, Admin-only to open/close): President, Prime Minister, and MP seats can now be filled by election instead of only Admin appointment. Any logged-in user casts one real vote per election; before closing it, an Admin sets an NPC vote split (e.g. "Alice 70% / Bob 30%"). The NPC bloc is sized to exactly match real turnout, so the final result is a genuine 50% real / 50% NPC blend — closing the election applies the winner to that office automatically.
- **Septarch duels require both operators online** (`/septarchs`): each of the 8 Septarchs/Wardens can be assigned to an operating account (Admin → Territory Operators). Battling threats and resting stay open to anyone at any time. Challenging *for the Protector title* — which forces a duel against whoever currently holds it — is blocked unless both the challenger's and defender's operators are online (active within the last 5 minutes), so one player can't be ambushed offline. Unowned territories skip this check.
- **Admin password reset** (`/admin`): nobody, including Admin, can ever see a user's actual password — it's a one-way hash. Admin can instead overwrite it with a new one and relay it to the user directly. There's no self-service email-based reset (that would need an SMTP provider wired in separately).
- **Nation Profile & live events** (`/profile`): a full national dashboard seeded from the reference country profile — now rebuilt with the newer, more detailed 2026 dataset (Healthcare, Major Diseases, Public Services, Energy, Transportation, Public Transport, Digital Development, Social Indices), plus **Interest Groups & Unions** (14 real bodies with membership, approval, and a government relationship rating) and **Diplomatic Status** (org memberships, treaties, embassies, and a set of influence indicators — Pacifica starts as a newly established state with almost none of it). GDP/treasury/military figures are still pulled live from the actual game state. Military Coup, Declare War / Resolve War, and Natural Disaster remain as the dramatic Admin/national-level events.
- **The Actions Catalog** (`/actions`) — the real answer to "give every role more to do": **264 distinct, data-driven actions**, at least 30 per department/role group (Healthcare 47, Education 31, Infrastructure 30, Energy 31, Agriculture 31, Defense Secretary 31, National/President/PM/Finance Minister/Admin 63). Every action spends a real resource (department budget or treasury) and moves a real, specific stat — a doctor ratio, a disease rate, a union's approval rating, an organization's membership status, a diplomatic indicator, an economic lever. Built as one generic, table-driven engine rather than 264 hand-written functions, so it's consistent and easy to extend. Verified by running every single action in the catalog end-to-end with no failures, plus targeted checks on each distinct effect type (profile stats, union approval, diplomacy org membership progression, diplomacy indicators/counters, threat levels, economy levers) and on the department-budget overspend guard.
- **Judiciary** (`/judiciary`) — up to 7 Supreme Court justices (Admin/President appoints, one Chief Justice), a real case docket anyone can file into (Civil / Criminal / Constitutional Review), justices vote to uphold / strike down / dismiss, and — the interesting part — a "Constitutional Review" case that references a Bill # and gets struck down actually reverses that law's effects and flips its status to "Struck Down".
- **Legislature** (`/legislature`) — real lawmaking beyond budget proposals: MPs/President/PM introduce one of 16 curated bills (or a custom no-effect one) spanning Economic, Healthcare, Education, Environment, Criminal Justice, Constitutional, Defense, and Social categories; MPs vote by simple majority; the President signs into law (running the bill's effects through the same engine as the Actions Catalog) or vetoes; a vetoed bill can be overridden by a 2/3 MP vote. Impeachment is also here — any MP can file against a sitting President or PM, and a 2/3 guilty vote actually vacates the office.
- **Terms of Office** — President and PM now have real fixed terms (120 days by default, Admin-configurable) and term limits (2 for President, 3 for PM), tracked automatically whenever someone wins an election or is Admin-appointed. Terms expiring is checked as part of the existing 24-hour background tick and vacates the office with an announcement. Election creation and direct Admin appointment both reject candidates who've hit their term limit.
- **Civics** (`/civics`) — political parties anyone can found/join/leave (with a visible member/leader roster), a press system where Journalist-role accounts publish articles that lightly move Government Trust or Press Freedom Index depending on tone, and a petition system where signatures accumulate toward a threshold and the petition flips to "Notable" the moment it's reached (including instantly, if the creator's own threshold is already met).

## Project layout

```
app.py           Flask app: routes for every command, scheduler, auth wiring
game_logic.py    Game logic ported 1:1 from cogs/*.py (pure functions, no discord.py)
game_data.py     Static reference data + default state factory (unchanged from the bot)
db.py            Neon/Postgres layer: schema, game_state load/save, users/roles
action_catalog.py  Data-driven table of 264 role-gated actions (30+ per department/role group)
auth.py          Flask-Login User model + role-check decorator
templates/       Jinja2 HTML (Bootstrap 5 + Chart.js via CDN) — includes judiciary.html,
                 legislature.html, civics.html for the three new civic branches
templates/       Jinja2 HTML (Bootstrap 5 + Chart.js via CDN)
static/style.css
requirements.txt
Procfile         Local/Heroku-style start command
render.yaml       Render Blueprint
.env.example
```
