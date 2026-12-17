# HackPilot

HackPilot runs a hackathon from the first promotional post to the final report.
At every step the system proposes an action and the organizer approves it.

| Module | What it does |
|---|---|
| **Promotion** | LLM-written posting timeline, per-channel captions, posters, UTM links, scheduled publishing |
| **Registration** | Reads a Google Form or CSV, cleans and dedupes sign-ups, forms teams, syncs team leaders, analytics |
| **Logistics** | Room allocation and station pickups (CP-SAT); re-plans when a leader is late |
| **Arrival** | An AI voice agent calls team leaders on arrival day and escalates to a human when needed |
| **Judging** | Judge panels and slots (CP-SAT), one-time scoring links, z-score leaderboard, awards |
| **Post-event** | PDF certificates, thank-you emails, feedback analysis, final report, purge of raw data |
| **Web portal** | React app for organizers, station coordinators and judges (`web\`) |
| **Dashboard** | Older Streamlit UI, kept as a fallback |

The full roadmap and rules are in [docs/SPEC.md](docs/SPEC.md).

## Contents

1. [Requirements](#requirements)
2. [Quick start (synthetic data, no accounts)](#quick-start-synthetic-data-no-accounts)
3. [Using the API](#using-the-api)
4. [How it works](#how-it-works)
5. [Going live](#going-live)
6. [Project layout](#project-layout)
7. [Development](#development)
8. [Secrets](#secrets)

> **Commands are for Windows `cmd`.** `set NAME=value` lasts until the window is closed;
> to keep a value, put it in `.env`. In cmd, `%NAME%` reads a variable and `^` continues
> a line. In PowerShell use `$env:MODE="live"` instead of `set MODE=live`.

---

## Requirements

- Python 3.11+ and [uv](https://docs.astral.sh/uv/)
- Node.js 20+ (for the web portal)
- `curl.exe` (ships with Windows 10/11), or just use the browser at http://localhost:8000/docs

```bat
uv sync
copy .env.example .env
```

---

## Quick start (synthetic data, no accounts)

`MODE=fake` needs no credentials:

- every Sheet tab lives in memory, and nothing is kept between restarts;
- AI calls are scripted;
- emails are written as `.eml` files to `artifacts\outbox`;
- Telegram messages are printed in the server window.

### Option A: the whole event in 30 seconds

```bat
uv run python -m hackpilot.seed --reset
uv run python -m hackpilot.demo
```

**`seed`** writes a synthetic event to `data\registrations_raw.csv` and `data\synthetic\`:
111 raw sign-ups (100 people and 25 teams after cleaning), plus rooms, vehicles,
coordinators, judges, arrival scenarios and feedback. The output is identical on every
run. `--reset` also deletes `artifacts\`.

**`demo`** runs the full lifecycle on a virtual clock with `AUTO_APPROVE` on:
promotion → registration → rooms and pickups → arrival calls (about 70% on time, 20% a
little late, 10% escalated) → pickup re-plans → judging → certificates and feedback →
final report → purge of raw sign-ups.

Results go to `artifacts\demo\` (change with `--out <folder>`):

| Path | Contents |
|---|---|
| `README.md`, `summary.json` | description and numbers for the run |
| `sheet\*.csv` | every Sheet tab |
| `outbox\*.eml` | every email |
| `notifications.log` | every Telegram or organizer alert |
| `audit_log.json` | every approved action |
| `promotion\`, `logistics\`, `judging\`, `postevent\` | posts and posters, room and pickup plans, schedule and leaderboard, certificates and `final_report.md`/`.pdf` |

### Option B: one click

Double-click **`run-fake.bat`**. It starts the API and the web portal and opens
http://localhost:5173. Close the two "keep open" windows to stop.

### Option C: step by step

Use a separate cmd window for each.

1. **API** on http://localhost:8000 (docs at `/docs`; another port: add `--port 8010`):

   ```bat
   set MODE=fake
   uv run python -m hackpilot
   ```

   By default every action waits for approval. Add `set AUTO_APPROVE=true` before
   starting to skip that. If the port is busy, the API stops with a message instead
   of starting.

2. **Web portal** on http://localhost:5173:

   ```bat
   cd web
   npm install
   npm run dev
   ```

   The portal calls the API through `/api`, which the dev server forwards to
   http://127.0.0.1:8000. If the API runs elsewhere, `set HACKPILOT_API=http://127.0.0.1:8010`
   before `npm run dev`.

3. **Streamlit dashboard** (optional fallback) on http://localhost:8501:

   ```bat
   uv run streamlit run src/hackpilot/dashboard/app.py
   ```

   The **Lifecycle** tab runs the event step by step; the other tabs show each module
   and the Proposals queue.

### Demo sign-ins

Fake mode only. The password is `hackpilot` for everyone.

| Who | Email | Sees |
|---|---|---|
| Organizer | `admin@example.org` | everything |
| Station coordinator | `coord1@example.org` … `coord6@example.org` | arrivals and pickups for their station |
| Judge | `judge01@example.org` … `judge12@example.org` | their teams and the scoring form |

Start with **Registrations → Pull new sign-ups**.

### What to expect from the fake data

- The fake Form holds 111 raw rows with planted mistakes. They clean to 100
  participants, 25 teams and 23 synced leaders. Teams T007 (no leader) and T013 (two
  leaders) become action items.
- The first ingest on a fresh server reports `"new": 111`; a second ingest reports
  `"new": 0`. To start over, restart the server.
- Fake calls follow scripted scenarios per row: reached, no answer twice, busy then 45
  min late, 15 min late, problem reported, provider error then reached.
- With the default `CALL_CHANNEL=telegram_link`, talk links are printed in the API
  window. `set CALL_CHANNEL=phone` before starting gives scripted phone calls instead.
- `uv run python scripts/fake_demo.py` runs just the arrival flow in about 10 s and
  prints the alerts.

---

## Using the API

The easiest way to explore is http://localhost:8000/docs. Click **Authorize** to enter
the organizer key or the Vapi secret.

### Authentication

| Endpoints | Needs |
|---|---|
| `/health` | nothing |
| Arrival (`/start-calls`, `/calls/...`, `/status`, `/vapi/webhook`) | `X-Vapi-Secret: <VAPI_WEBHOOK_SECRET>` or `Authorization: Bearer <...>` |
| `/talk/{token}/...`, `/judging/score/{token}` | the link token in the URL |
| everything else | `X-Organizer-Key: <ORGANIZER_API_KEY>` (or Bearer), or a portal sign-in |

Live mode refuses every protected request if its key is unset. Fake mode allows them
when the key is unset.

### Example session

```bat
curl.exe -X POST http://localhost:8000/registration/ingest-form
curl.exe http://localhost:8000/registration/report
curl.exe -X POST http://localhost:8000/logistics/rooms/plan
curl.exe http://localhost:8000/proposals
curl.exe -X POST -H "Content-Type: application/json" -d "{\"by\":\"me\"}" http://localhost:8000/proposals/<proposal_id>/approve
curl.exe -X POST http://localhost:8000/judging/panels/plan
curl.exe -X POST http://localhost:8000/judging/simulate
curl.exe http://localhost:8000/judging/leaderboard
curl.exe -X POST -H "Content-Type: text/csv" --data-binary @my.csv http://localhost:8000/registration/upload
curl.exe -X POST -H "X-Vapi-Secret: %VAPI_WEBHOOK_SECRET%" http://localhost:8000/start-calls
```

`%VAPI_WEBHOOK_SECRET%` works only after `set VAPI_WEBHOOK_SECRET=...` in the same
window; otherwise paste the secret. The header is needed only if the secret is set.

### Endpoints by module

**→ Proposal** means the call only creates a proposal; it runs once approved through
`/proposals/{id}/approve`.

| Module | Endpoints |
|---|---|
| Promotion | `POST /promotion/plan` (each post → Proposal), `GET /promotion/posts`, `POST /promotion/posts/{id}/publish-now`, `GET /promotion/posts/{id}/poster`, `GET /promotion/performance`, `POST /promotion/strategy-review` |
| Registration | `POST /registration/ingest-form`, `POST /registration/upload` (CSV), `GET /registration/report`, `/participants`, `/teams`, `/leaders/preview`, `POST /registration/leaders/sync`, `GET /analytics/*` |
| Logistics | `POST /logistics/rooms/plan` → Proposal, `GET /logistics/rooms`, `POST /logistics/pickups/plan` → Proposal, `GET /logistics/pickups`, `GET /logistics/arrivals` |
| Judging | `POST /judging/panels/plan` → Proposal (approving emails one-time scoring links), `GET /judging/panels`, `/progress`, `POST /judging/simulate` (fake only), `GET /judging/leaderboard?track=`, `POST /judging/results/publish` → Proposal |
| Judges (public) | `GET`/`POST /judging/score/{token}`: score form; works once, expires after 24 h |
| Post-event | `POST /postevent/certificates/render`, `POST /postevent/certificates/send` → Proposal, `GET /postevent/certificates/{participant_id}`, `GET /postevent/feedback`, `POST /postevent/feedback/reminders` → Proposal, `POST`/`GET /postevent/report`, `POST /postevent/purge` → Proposal |
| Control | `GET /proposals`, `GET /proposals/{id}`, `POST /proposals/{id}/approve` or `/reject` (body `{"by": "name"}`), `GET /audit-log` |

| Arrival | Method | Auth | Purpose |
|---|---|---|---|
| `/health` | GET | none | liveness |
| `/status` | GET | secret | all leaders and their status |
| `/start-calls` | POST | secret | call every `PENDING` leader; returns `started`, `failed`, `skipped`, `skip_reasons` |
| `/calls/{row_id}` | POST | secret | call one leader (live testing) |
| `/vapi/webhook` | POST | secret | Vapi server messages |
| `/talk/{token}` | GET | link token | talk page (does not spend the link) |
| `/talk/{token}/session` | POST | link token | web-call config for the page |
| `/talk/{token}/started` | POST | link token | call started: spends the link |
| `/bot-invites` | GET | organizer | leaders not registered with the Telegram bot |
| `/bot-invites` | POST | organizer | create a "send registration invite" Proposal |

---

## How it works

### Approvals

Anything that reaches people (emails, messages, published posts, plans) is a
**Proposal**. Approve or reject it in the portal or via `/proposals`, or set
`AUTO_APPROVE=true` to skip the wait. Every executed proposal is recorded in the
`AuditLog`.

### Registration

- Raw rows stay untouched in `RawRegistrations`; cleaned data goes to `Participants`
  and `Teams`.
- IDs don't depend on row order, so sorting the Form tab changes nothing:
  - raw IDs hash each row's content;
  - participant IDs are `P` + a hash of the Form timestamp and normalized email;
  - team IDs number teams by first submission.
- College, city and state are fuzzy-matched (`token_sort_ratio` ≥ 85,
  `FUZZY_MATCH_THRESHOLD`) after expanding `data/catalogs/abbreviations.csv`. Names
  that share only generic words ("… Engineering College") are not merged; they are kept
  and flagged.
- Edited Form answers arrive as a new row. The same person (by email or phone) keeps
  their ID, and the most complete, then latest, answer wins.
- Leader sync marks rows it creates with `managed_by = registration` and writes only
  registration-owned columns. It never touches other rows: a hand-typed row with the
  same team ID or phone is reported as a conflict, and arrival status, attempts and chat
  ID are never overwritten.
- Action items (teams that can't be called, rows rejected for missing consent) appear
  in the cleaning report, `GET /analytics/summary` and the portal. Contact details of
  rejected rows are masked.

### Planners

- **Rooms** (CP-SAT)
  - Men go to male or mixed (`any`) rooms, women to female or mixed rooms. People who
    chose "other" or didn't say get mixed rooms only.
  - No room holds more people than it has beds.
  - Teammates share a room first, then people from the same college.
  - Anyone left without a bed is listed with the reason.
- **Pickups**
  - Arrivals are grouped by station in 30-minute windows; a team is never split across
    vehicles.
  - A vehicle needs 90 minutes between two trips.
  - When a leader reports a delay, the new plan keeps every unaffected team on its old
    vehicle, and only coordinators of changed trips are messaged.
- **Judge panels** (CP-SAT)
  - No judge scores a team from their own college. Colleges are matched the same way as
    in registration, so a judge who typed "IIT-H" is kept away from "IIT Hyderabad"
    teams but not "IIIT Hyderabad".
  - Each judge's `max_teams` is respected and rooms stay balanced.
  - Judges are matched to each room's tracks by expertise.
  - Slots last 15 minutes with 5-minute buffers.
- **Leaderboard**
  - Each judge's average over the four criteria becomes a z-score, so harsh and lenient
    judges count equally. Scores keep full precision.
  - Ties are broken by, in order: the higher score on the main criterion
    (`JUDGING_MAIN_CRITERION`, default innovation); more agreement between judges
    (lower spread); the earlier submission.
  - Teams equal on all of these share a rank and its prize, and the leaderboard lists an
    action item for the organizers.

### Arrival calls

On arrival day an AI voice agent contacts each team leader, confirms whether they have
reached their railway or bus station, updates the Sheet, alerts the pickup coordinator
on Telegram, and escalates to a human organizer when calls go unanswered, a leader is
30+ minutes late, or reports a problem. Everything runs on free tiers (Vapi credits,
Twilio trial, Google Sheets API, Telegram Bot API, NVIDIA build.nvidia.com, Cloudflare
Tunnel).

```
POST /start-calls ─► CallCampaignService ─► CallProvider (Vapi | Fake)
                          ▲                          │ call ends
                          │ retry after 5 min        ▼
                     Scheduler ◄── RETRY ── POST /vapi/webhook (end-of-call-report)
                                                     │ VapiReportParser → CallResult
                                                     ▼
                     CallResultHandler: EscalationPolicy → Sheet update → Telegram
```

**Escalation rules** (`arrival/domain/policy.py`). `attempts` counts calls made,
including the one just finished. The first matching row wins:

| Situation | Action | Status |
|---|---|---|
| Unanswered (no answer, busy, voicemail, failed), attempts < max | RETRY | NO_ANSWER |
| Unanswered, attempts ≥ max (default 2) | ESCALATE | ESCALATED |
| Answered, problem reported | ESCALATE | ESCALATED |
| Answered, delay ≥ 30 min | ESCALATE | ESCALATED |
| Answered, 0 < delay < 30 min | ALERT | DELAYED |
| Answered, reached or on time | ALERT | CONFIRMED |

Details:

- Unanswered calls are redialled after `RETRY_DELAY_SECONDS`, up to `MAX_ATTEMPTS` (2).
- A call that ends normally but yields no travel details counts as `NO_ANSWER` and is
  retried, never treated as confirmed.
- If no end-of-call report arrives within `CALL_TIMEOUT_SECONDS` (e.g. tunnel down), the
  call counts as failed, so no leader gets stuck in `CALLING`.
- Duplicate or stale reports (same or old `call.id`) are ignored.
- Vapi has no call-level metadata, so `row_id` is sent in `assistantOverrides.metadata`
  and `variableValues`; the parser reads either, else maps by call ID.
- Travel details (`reached`, `eta`, `delay_minutes`, `problem_reported`, `notes`) come
  from the `travel_status` structured output (`artifact.structuredOutputs`); the legacy
  `analysis.structuredData` also works.

**Channels.** `CALL_CHANNEL=telegram_link` (default, zero cost) sends each leader a
Telegram message with a personal **Tap to talk** button. It opens `/talk/<token>`, a
mobile page that starts a Vapi **web** call (`@vapi-ai/web@3.1.1` via esm.sh) with the
same assistant. `CALL_CHANNEL=phone` places real Vapi phone calls instead.

How the Telegram link channel works:

1. **Registration with the bot.** Leaders open the bot, send `/start` and tap "Share my
   phone number". The server (long-polling `getUpdates`) matches the number to their
   Sheet row and stores `leader_chat_id`. Only the sender's own contact is accepted.
   Leaders without a chat ID are skipped by `/start-calls` (`not registered with bot`;
   status stays `PENDING`, no attempt used, nobody escalated). The portal's **Send
   registration invite** button (or `POST /bot-invites`) creates a Proposal that, once
   approved, asks each unregistered leader's coordinator (or the organizer) to forward
   `https://t.me/<TELEGRAM_BOT_USERNAME>`. In fake mode every synced leader gets a
   console chat ID (`console-<row_id>`).
2. **Links.** Random 32-character tokens, valid for `TALK_LINK_TTL_SECONDS` (30 min),
   one conversation each (spent when the call starts). URLs contain no phone number or
   row ID, and opening the page doesn't spend the link, so previews are safe. Tokens
   live in memory: after a restart, send new links.
3. **Correlation.** Each link carries a server-issued `attempt_id` in `variableValues`
   (the only override a restricted public key allows). The webhook maps it back to the
   row on the server; values from the browser are never trusted.
4. **No answer.** With no completed call `LINK_RESPONSE_TIMEOUT_SECONDS` (10 min) after
   a link, one reminder link is sent; after that, the organizer is alerted. If the
   leader is mid-call at the deadline, it waits `CALL_IN_PROGRESS_GRACE_SECONDS` once
   more. An answer on an older link still counts.

---

## Going live

### 1. Google Sheet

- Enable the **Google Sheets API** in the service account's Cloud project and save the
  key as `creds.json`.
- Share the Sheet (Editor) with the service account's `client_email`, and put its ID in
  `GOOGLE_SHEET_ID`.
- Set **File → Settings → Locale: India**, so Form timestamps are `dd/mm/yyyy`. With a
  US locale, 05/12 would be read as 12 May.
- Columns are found by header name, so you can reorder them or add your own (extra
  columns are kept). The app writes cells RAW: phones stay text and notes are never
  run as formulas.

### 2. Google Form

Use these question titles (case and a trailing `*` don't matter; order doesn't matter;
other questions are kept in the raw rows and otherwise ignored):

| Question title | Type | Needed |
|---|---|---|
| Full Name | Short answer | yes |
| Email Address | Short answer (or the Form's "Collect email addresses") | yes |
| Phone Number | Short answer, 10-digit Indian mobile or +91… | yes |
| Team Name | Short answer, same spelling for the whole team | yes |
| Role | Multiple choice: `Team Leader`, `Member` (one leader per team) | yes |
| Consent | Checkbox: `I agree to the data policy` | yes (rows without it are left out) |
| College | Short answer (matched to `data/catalogs/colleges.csv`) | |
| City, State | Short answer | |
| Gender | Multiple choice | |
| Track | Multiple choice: AI/ML, Web3, HealthTech, FinTech, Sustainability, Open Innovation | |
| Skills | Short answer, comma-separated | |
| Need accommodation? | Multiple choice: Yes, No | |
| Arrival Station | Dropdown: Secunderabad Junction, Hyderabad Deccan (Nampally), Kacheguda, Lingampalli, Charlapalli, MGBS Hyderabad, Jubilee Bus Station | for pickups and calls |
| Arrival Time | Date and time | for pickups and calls |
| How did you hear about us? | Multiple choice: Instagram, LinkedIn, Telegram, WhatsApp, Email, Campus, Referral | for promotion stats |

Other accepted titles are listed in `src/hackpilot/registration/domain/fields.py`.

Then **Responses → Link to Sheets → Select existing spreadsheet**. The tab is usually
`Form Responses 1`; if Google picks another name, set `FORM_RESPONSES_TAB`. HackPilot
never creates or changes this tab.

### 3. `.env`

Generate a session secret and an admin password hash:

```bat
uv run python -c "import secrets; print(secrets.token_urlsafe(48))"
uv run python scripts/hash_password.py
```

```
SESSION_SECRET=<output of the first command, 32+ characters>
ADMIN_EMAIL=<your sign-in email>
ADMIN_PASSWORD_HASH=<output of the second command>
ORGANIZER_API_KEY=<any long random string, for scripts and /docs>
EVENT_DATE=2026-12-20
FORM_SYNC_SECONDS=300
```

- `FORM_SYNC_SECONDS=300` pulls new answers every 5 minutes; `0` pulls only when you
  click **Pull new sign-ups**.
- `NVIDIA_API_KEY` is optional. Without it, posts and reports use built-in templates.
- `DASHBOARD_ARRIVAL_SECRET` is needed only for the Streamlit dashboard.
- See `.env.example` for every other setting (Telegram, Vapi, SMTP, timings).

### 4. Event data

| What | Template (committed) | Your copy (git-ignored) | Loaded into |
|---|---|---|---|
| Colleges, cities | `data/catalogs/event/colleges.csv`, `cities.csv` | edit in place, then `EVENT_CATALOG_DIR=data/catalogs/event` | read at startup |
| Rooms | `data/templates/rooms.csv` | `data/event/rooms.csv` | `Rooms` tab |
| Vehicles | `data/templates/vehicles.csv` | `data/event/vehicles.csv` | `Vehicles` tab |
| Coordinators | `data/templates/coordinators.csv` | `data/event/coordinators.csv` | `Coordinators` tab |
| Judges | `data/templates/judges.csv` | `data/event/judges.csv` | `Judges` tab |
| Portal users | `data/templates/users.csv` | `data/event/users.csv` | `Users` tab |

Rows starting with `#` are examples and are ignored.

- **Rooms:** `gender` is `male`, `female` or `any`.
- **Coordinators, users:** `station` must be a name from `data/catalogs/stations.csv`.
- **Coordinators:** `chat_id` is the number Telegram's @userinfobot shows that person.
- **Judges:** `expertise_tracks` separated by `;`; `max_teams` is a number.
- **Users:** columns `email, name, role, password_hash, station, judge_id`. Each hash
  comes from `scripts/hash_password.py`; a judge's `judge_id` matches the Judges tab.

```bat
mkdir data\event
copy data\templates\rooms.csv data\event\rooms.csv
rem fill it in (Excel: save as "CSV UTF-8"), then:
uv run python scripts/load_tab.py rooms --check
uv run python scripts/load_tab.py rooms
```

Repeat for `vehicles`, `coordinators`, `judges` and `users`. `--check` writes nothing.
Loading refuses a tab that already has rows unless you add `--replace`. Problems are
reported by row and column, never with the row's contents.

### 5. Telegram

- Every coordinator name in the Sheet must be a key in `TELEGRAM_COORDINATOR_CHAT_IDS`;
  unknown coordinators are routed to the organizer.
- Each recipient must have sent `/start` to the bot once.
- Smoke check (reads the Sheet, sends one organizer message, never writes; add
  `--no-send` to only read):

  ```bat
  uv run python scripts/smoke_phase3.py
  ```

### 6. Public URLs and Vapi

The API (talk links, Vapi webhooks) and the portal (judges on their phones) each need
an https URL:

```bat
tools\cloudflared.exe tunnel --url http://localhost:8000
tools\cloudflared.exe tunnel --url http://localhost:5173
```

1. Put the first URL in `PUBLIC_BASE_URL` and the second in `WEB_BASE_URL`.
2. Once: `uv run python scripts/add_sheet_columns.py --apply`.
3. `uv run python scripts/configure_vapi_assistant.py` (dry run), then add `--apply`.
4. In the Vapi dashboard, restrict the **public key** to this assistant and add the API
   URL to its Allowed Origins. Otherwise anyone with the key can spend your credits.

Quick-tunnel URLs change on every start, so repeat steps 1, 3 and 4 each time (a named
Cloudflare tunnel keeps them fixed).

Vapi notes:

- If the configure script's readback shows `server.headers` was not kept, or webhooks
  get 401, create a Custom Credential in Vapi (header `X-Vapi-Secret`, or Bearer)
  holding `VAPI_WEBHOOK_SECRET` and attach it to the assistant's Server URL.
- Live mode saves every raw webhook body to `artifacts/vapi-webhooks/` for debugging
  (git-ignored; contains phone numbers and transcripts).
- To repeat a test, set the row back to `status=PENDING`, `attempts=0`. A row left in
  `CALLING` after a restart is not redialled automatically.
- Twilio trial numbers play a notice and ask the callee to press a key first.

### 7. Check and start

Submit one test answer in the Form, then run the read-only check. It prints counts and
question titles only, never anyone's answers:

```bat
uv run python scripts/check_live.py
```

It ends with `ready for MODE=live` or lists what to fix (missing settings, Sheet
locale, Form tab, unmatched questions, why answers would be left out). Then **delete the
test answer** from the Form and its response tab: once the server pulls an answer,
`RawRegistrations` keeps it until the post-event purge.

**One click:** double-click **`run-live.bat`**. It opens both tunnels, runs
`check_live.py` (asking before continuing if there are problems), points the Vapi
assistant at the new API URL, starts the API and the production portal, and opens the
browser. URLs are passed for this run only, so `.env` is never edited. You still add the
API URL to Vapi's Allowed Origins by hand.

**Manually:**

| Window | Command |
|---|---|
| 1. API | `set MODE=live` then `uv run python -m hackpilot` |
| 2. Portal | `cd web` then `npm run serve` (production build on port 5173; `npm run dev` also works) |
| 3, 4. Tunnels | the two `cloudflared` commands above |

Open the `WEB_BASE_URL` address and sign in with `ADMIN_EMAIL`. The Registrations page
shows when the Form was last read, or why it couldn't be. Starting in live mode also
starts the Telegram bot; nobody is called until you start calls.

`hackpilot.seed`, `hackpilot.demo` and the data generators refuse to run while
`MODE=live`. Use a new window with `set MODE=fake`.

### 8. Safe first test (you are the only team)

1. In the Form, answer as a Team Leader with your own phone and email,
   `Need accommodation? = Yes`, a station from the list and an arrival time.
2. **Registrations → Pull new sign-ups.** You appear as 1 participant and 1 team
   ("team too small" is expected).
3. In Telegram, open your bot, send `/start` and share your phone number.
4. **Arrivals → Start calls.** You get a **Tap to talk** message; tap it and talk. Your
   row turns confirmed (or delayed).
5. **Logistics → Plan rooms**, then approve it in **Approvals**. You get one room email.

**Clean up afterwards.** Stop the API first, and keep row 1 (the header) in every tab.

- Form → Responses: delete your answer.
- In the Sheet, delete your data rows from `Form Responses 1`, `RawRegistrations`,
  `Participants`, `Teams`, `RoomAssignments`, `LogisticsPlans`, `Proposals`,
  `AuditLog`, and from `Leaders` only your row (marked `managed_by = registration`).
- Start the API again. Talk links live in memory, so old ones stop working.

---

## Project layout

```
src/hackpilot/
  __main__.py      python -m hackpilot: runs the API
  app.py           composition root: builds every feature on one spreadsheet and
                   event bus, mounts all routers (the only file importing every feature)
  core/            shared code; never imports a feature
    config.py        CoreSettings (pydantic-settings, secrets as SecretStr)
    events.py        in-memory domain event bus + shared events (LeaderStatusChanged)
    sheets/          Spreadsheet port (in-memory + gspread), SheetTable, shared tab
                     contracts (Leaders, Participants, Teams, Leaderboard)
    proposals/       Proposal, ProposalService, AuditLog, /proposals API
    llm.py           NimLLM (NVIDIA NIM) + deterministic FakeLLM
    mail.py          SmtpMailer (live), OutboxMailer (.eml files, fake)
    catalog.py, matching.py   college/city/station catalogs + fuzzy matching
    telegram/        Bot API client, console stand-in, TelegramNotifier
    api_auth.py      organizer key check
    privacy.py, phone.py      masking, E.164 normalisation
    logging_setup.py JSON logs with secret redaction
    manual_scheduler.py, threading_scheduler.py, wiring.py, paths.py, ports/
  arrival/         calling agent: config, domain (TeamLeader, CallResult,
                   EscalationPolicy), ports, adapters (Sheet, Vapi, Telegram links),
                   services, api, data_gen, container.py
  registration/    cleaning, dedupe, teams, leader sync, analytics (same layering)
  promotion/       timeline + captions (LLM), posters (Pillow), UTM links, publishers
  logistics/       rooms.py, pickups.py (CP-SAT); re-plans on LeaderStatusChanged
  judging/         panels.py (CP-SAT), scoring.py (z-scores, ranks), awards, score links
  postevent/       certificates + report PDFs (fpdf2 + HarfBuzz, Noto fonts), feedback
                   analysis (NPS, themes), thank-you emails, 48 h reminders, purge
  synthetic/       deterministic synthetic event
  seed.py, demo.py fake data and full-lifecycle demo
  dashboard/       Streamlit UI (outside the coverage gate)
web/               React organizer portal
data/catalogs/     colleges, cities, states, stations, tracks, skills, abbreviations
data/templates/    event data templates (rooms, vehicles, coordinators, judges, users)
data/fonts/        Noto Sans, Noto Sans Telugu, Noto Sans Devanagari (SIL OFL)
scripts/           live checks, tab loader, Vapi setup, password hashing, OpenAPI export
docs/SPEC.md       specification and milestone plan
```

### Module rules

- `core` imports no feature, and features never import each other (enforced by
  [tests/core/test_import_rules.py](tests/core/test_import_rules.py)).
- Features talk through `core.events`: a publisher emits a shared event type (plain-value
  fields) defined in `core/events.py`, and others subscribe. Subscriber errors are
  logged and never reach the publisher.
- New code imports shared pieces from `hackpilot.core` directly. Arrival's re-exports of
  core ports exist only for its existing code.
- Each feature has its own `<Feature>Settings(CoreSettings)` in `<feature>/config.py`.
- Tests go in `tests/<module>/`.

---

## Development

### Python

```bat
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests scripts
```

`pytest` also enforces coverage floors: core ≥ 90%, and each feature's domain + services
≥ 95% (see `tests/coverage_gate.py`).

### Web portal (from `web\`)

```bat
npm test
npm run typecheck
npm run build
npm run gen:api
```

`npm run gen:api` regenerates the typed API client. Export the schema first with
`uv run python scripts\export_openapi.py` from the project folder; a test fails if
`web\openapi.json` falls behind the API.

### Test leader data (NVIDIA Data Designer)

Generates `data/leaders.csv` for the arrival Sheet from `data/group_numbers.csv`
(`phone,group_name`, one row per real team-leader number, 10 digits or E.164):

```bat
uv sync --group datagen
uv run --group datagen python -m hackpilot.arrival.data_gen.generate
```

- Uses sampler columns only, so no LLM or API key is needed. The seed is read in
  order, so each number is used exactly once.
- The Sheet layout is defined in
  [sheet_schema.py](src/hackpilot/arrival/adapters/sheet_schema.py);
  `expected_arrival` is `YYYY-MM-DD HH:MM` IST.
- Verify on its own with `uv run python -m hackpilot.arrival.data_gen.verify`.
- Import the CSV with "Convert text to numbers, dates and formulas" **off**.
- Data Designer 1.2.0 can't read a seed path containing an apostrophe; the config
  copies the seed to the temp folder in that case.

---

## Secrets

Secrets are read only from `.env` (see `.env.example`) and held as `SecretStr`, so they
never appear in reprs or logs. `.env` and `creds.json` are git-ignored; never commit
them.
