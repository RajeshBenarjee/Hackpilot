# HackPilot

HackPilot runs a hackathon from first post to final report. The system proposes each
action and the organizer approves it.

| Module | What it does |
|---|---|
| **Promotion** (`promotion`) | LLM-written posting timeline, per-channel captions, posters, UTM links, scheduled publishing |
| **Registration** (`registration`) | Ingests a Google Form or CSV, cleans and dedupes rows, forms teams, syncs leaders, analytics |
| **Logistics** (`logistics`) | CP-SAT room allocation and station pickups; re-plans when a leader is late |
| **Arrival** (`arrival`) | AI calls team leaders on arrival day and escalates to a human when needed |
| **Judging** (`judging`) | CP-SAT judge panels and slots, one-time scoring links, z-score leaderboards, awards |
| **Post-event** (`postevent`) | PDF certificates, thank-you emails, feedback analysis, final report, raw-data purge |
| **Dashboard** | Streamlit UI over the API, with one tab per module and a step-by-step Lifecycle tab |

The full roadmap and rules are in [docs/SPEC.md](docs/SPEC.md).

> **Commands in this README are for Windows `cmd`.** `set NAME=value` lasts until the
> cmd window is closed; to keep a value, put it in `.env` instead. `curl.exe` ships with
> Windows 10/11. In cmd, `^` continues a line and `%NAME%` reads a variable.
> The easiest way to try the API is the browser: http://localhost:8000/docs
> (click **Authorize** to enter the organizer key or Vapi secret, if you set them).

## Quick start: the whole event on synthetic data (no accounts)

`MODE=fake` needs no credentials:
- Every Sheet tab lives in memory.
- The AI calls are scripted.
- Email is written as `.eml` files to `artifacts\outbox`.
- Telegram messages are printed in the server window.

```bat
uv sync
uv run python -m hackpilot.seed --reset
uv run python -m hackpilot.demo
```

1. `seed` writes the synthetic event to `data\registrations_raw.csv` and `data\synthetic\`.
   That is 111 raw sign-ups (100 people and 25 teams after cleaning), plus rooms,
   vehicles, coordinators, judges, arrival scenarios and feedback answers. The same
   data is written on every run. `--reset` also deletes `artifacts\`.
2. `demo` runs the whole event in about 30 s with `AUTO_APPROVE` on and a virtual
   clock, then writes everything to `artifacts\demo\`:
   - `README.md` describes the run.
   - `summary.json` holds the numbers.
   - `sheet\*.csv` holds every tab.
   - `outbox\*.eml` holds every email.
   - `notifications.log` holds every Telegram or organizer alert.
   - `audit_log.json` lists every approved action.
   - `promotion\` holds the post texts and posters.
   - `logistics\` holds the room and pickup plans.
   - `judging\` holds the schedule and the leaderboard.
   - `postevent\` holds the certificates and `final_report.md`/`.pdf`.

   The demo covers promotion → registration → rooms and pickups → arrival calls
   (about 70% on time, 20% a little late, 10% escalated) → pickup re-plans → judging → certificates
   and feedback → final report → purge of the raw sign-ups. Use `--out <folder>` to
   write it somewhere else.

**Interactive run (server + dashboard).** Use one cmd window for each step below.

1. Start the API:

   ```bat
   set MODE=fake
   uv run python -m hackpilot
   ```

   It serves http://localhost:8000 (API docs at http://localhost:8000/docs). To use
   another port, add `--port 8010`.

2. Start the dashboard, then open http://localhost:8501:

   ```bat
   uv run streamlit run src/hackpilot/dashboard/app.py
   ```

   - The **Lifecycle** tab runs the event step by step against this server.
   - The other tabs show each module, plus the Proposals queue (approve or reject).
   - By default every action waits in that queue. To skip the wait, run
     `set AUTO_APPROVE=true` in the first window before starting the API.

3. From a third window, use `curl.exe` (or `/docs`):

   ```bat
   curl.exe -X POST http://localhost:8000/registration/ingest-form
   curl.exe -X POST http://localhost:8000/logistics/rooms/plan
   curl.exe http://localhost:8000/proposals
   curl.exe -X POST -H "Content-Type: application/json" -d "{\"by\":\"me\"}" http://localhost:8000/proposals/<proposal_id>/approve
   curl.exe -X POST http://localhost:8000/judging/panels/plan
   curl.exe -X POST http://localhost:8000/judging/simulate
   curl.exe http://localhost:8000/judging/leaderboard
   ```

In fake mode the server keeps nothing between restarts. Restart it to start over.

### Web portal (React)

The organizer portal in `web\` replaces the Streamlit dashboard for day-to-day use; the
dashboard stays as a fallback. It needs Node.js 20 or later.

1. Start the API as in step 1 above (`set MODE=fake`, then `uv run python -m hackpilot`).
2. In a second window, install once and start the portal, then open http://localhost:5173:

   ```bat
   cd web
   npm install
   npm run dev
   ```

   The portal calls the API through `/api`, which the dev server forwards to
   http://127.0.0.1:8000. If the API runs elsewhere, run `set HACKPILOT_API=http://127.0.0.1:8010`
   before `npm run dev`.

Demo sign-ins (fake mode only; the password is `hackpilot` for all of them):

| Who | Email | Sees |
|---|---|---|
| Organizer | `admin@example.org` | everything |
| Station coordinator | `coord1@example.org` … `coord6@example.org` | arrivals and logistics for their station |
| Judge | `judge01@example.org` … `judge12@example.org` | their teams and the scoring form |

Live mode: set `SESSION_SECRET` (32+ characters), `ADMIN_EMAIL` and `ADMIN_PASSWORD_HASH`
(make one with `uv run python scripts\hash_password.py`), and list other users in the
Sheet's `Users` tab (`email, name, role, password_hash, station, judge_id`). Scripts can
still use `X-Organizer-Key`.

Useful commands, all from `web\`:

```bat
npm test
npm run typecheck
npm run build
npm run gen:api
```

`npm run gen:api` regenerates the typed API client. Export the schema first with
`uv run python scripts\export_openapi.py` from the project folder. A test fails if
`web\openapi.json` falls behind the API.

### API by module

Arrival endpoints take the Vapi secret, and `/talk/...` and `/judging/score/...` take
their link token (see the arrival section). `/health` needs nothing. Every other
endpoint needs the organizer key, except in fake mode with no `ORGANIZER_API_KEY` set. "→ Proposal" means the call
only creates a proposal. It runs once the proposal is approved (`/proposals/{id}/approve`).

| Module | Endpoints |
|---|---|
| Promotion | `POST /promotion/plan` (event details → posts, each → Proposal), `GET /promotion/posts`, `POST /promotion/posts/{id}/publish-now`, `GET /promotion/posts/{id}/poster`, `GET /promotion/performance`, `POST /promotion/strategy-review` |
| Registration | `POST /registration/ingest-form`, `POST /registration/upload` (CSV), `GET /registration/report`, `/participants`, `/teams`, `/leaders/preview`, `POST /registration/leaders/sync`, `GET /analytics/*` |
| Logistics | `POST /logistics/rooms/plan` → Proposal, `GET /logistics/rooms`, `POST /logistics/pickups/plan` → Proposal, `GET /logistics/pickups`, `GET /logistics/arrivals` |
| Arrival | `POST /start-calls`, `POST /calls/{row_id}`, `GET /status`, `/bot-invites` (see below) |
| Judging | `POST /judging/panels/plan` → Proposal (approving it emails one-time scoring links), `GET /judging/panels`, `/progress`, `POST /judging/simulate` (fake mode only), `GET /judging/leaderboard?track=`, `POST /judging/results/publish` → Proposal |
| Judges (public) | `GET`/`POST /judging/score/{token}`: score form; the link works once and expires after 24 h |
| Post-event | `POST /postevent/certificates/render`, `POST /postevent/certificates/send` → Proposal, `GET /postevent/certificates/{participant_id}`, `GET /postevent/feedback`, `POST /postevent/feedback/reminders` → Proposal, `POST`/`GET /postevent/report`, `POST /postevent/purge` → Proposal |
| Control | `GET /proposals`, `GET /proposals/{id}`, `POST /proposals/{id}/approve` / `reject` (body `{"by": "name"}`), `GET /audit-log` |

How the planners decide:

- **Rooms** (CP-SAT):
  - Men go to male or mixed ("any") rooms and women to female or mixed rooms.
    People who chose "other" or did not say get mixed rooms only.
  - No room holds more people than it has beds.
  - Teammates share a room first, then people from the same college.
  - Everyone left without a bed is listed with the reason.
- **Pickups:**
  - Arrivals are grouped by station in 30-minute windows, and a team is never split
    across vehicles.
  - A vehicle needs 90 minutes between two trips.
  - When a leader reports a delay, the new plan keeps every unaffected team on its
    old vehicle. Only the coordinators of changed trips are messaged.
- **Judge panels** (CP-SAT):
  - No judge scores a team from their own college. Colleges are matched like
    registration does (catalog aliases, abbreviations, fuzzy match), so a judge who
    typed "IIT-H" is kept away from "IIT Hyderabad" teams but not "IIIT Hyderabad".
  - Each judge's `max_teams` is respected, and rooms stay balanced.
  - Judges are matched to each room's tracks by expertise.
  - Slots last 15 minutes with 5-minute buffers.
- **Leaderboard:**
  - Each judge's average over the four criteria is converted to a z-score, so harsh
    and lenient judges count equally. Scores keep full precision.
  - Equal scores are separated by, in order:
    1. the higher score on the main criterion (`JUDGING_MAIN_CRITERION`, default
       innovation);
    2. more agreement between the judges (lower spread);
    3. the earlier submission.
  - Only teams equal on all of these share a rank and its prize. The leaderboard
    then lists an action item for the organizers to decide.

## Arrival: AI Travel-Confirmation Calling Agent

An AI voice agent that calls event team leaders, confirms whether they have reached
their railway/bus station, updates live status in a Google Sheet, alerts the pickup
coordinator on Telegram, and escalates to a human organizer when calls go unanswered
or a leader is delayed (≥ 30 min) or reports a problem.

Runs entirely on free tiers (Vapi free credits, Twilio trial, Google Sheets API,
Telegram Bot API, NVIDIA build.nvidia.com, Cloudflare Tunnel).

> **Status:** built and verified in fake mode. The live setup (Vapi, Telegram, Sheets)
> is described below.

## Architecture

```
src/hackpilot/
  __main__.py      `python -m hackpilot` — runs the API
  app.py           composition root: AppSettings, builds every feature on one
                   spreadsheet + event bus, mounts all routers (only file that
                   imports every feature)
  core/            shared by every feature; never imports a feature
    config.py        CoreSettings (pydantic-settings, secrets as SecretStr)
    events.py        domain event bus (sync, in-memory) + shared events
                     such as LeaderStatusChanged
    logging_setup.py JSON logs with secret redaction
    paths.py         PROJECT_ROOT, derived from the file location
    ports/           Notifier, Scheduler + base port exceptions
    sheets/          Spreadsheet port (in-memory + gspread), SheetTable,
                     leaders_tab.py (shared Leaders tab contract)
    proposals/       Proposal + ProposalService (approve/reject, AUTO_APPROVE),
                     AuditLog, Sheet + in-memory adapters, /proposals API
    llm.py           LLMPort: NimLLM (NVIDIA NIM) + deterministic FakeLLM
    mail.py          Mailer port: SmtpMailer (live), OutboxMailer (.eml files, fake)
    catalog.py, matching.py  college/city/station catalogs + fuzzy matching (rapidfuzz),
                     shared by registration cleaning and judging conflict of interest
    manual_scheduler.py  virtual clock used by the demo
    sheets/*_tab.py  shared tab contracts (Leaders, Participants, Teams, Leaderboard)
    api_auth.py      organizer key check (X-Organizer-Key / Bearer)
    privacy.py, phone.py  masking of phones/emails, E.164 normalisation (used by
                     registration and arrival alike)
    telegram/        Bot API client, console stand-in, TelegramNotifier
    console_notifier.py, threading_scheduler.py
    wiring.py        fake/live builders: Telegram bot, notifier, worksheet
  arrival/         arrival-confirmation feature
    config.py    ArrivalSettings(CoreSettings): calling, Vapi, speech knobs
    domain/      pure entities + rules (TeamLeader, CallResult, EscalationPolicy) — no I/O
    ports/       feature interfaces (StatusRepository, CallProvider, SpeechToText,
                 TextToSpeech, LinkTokenStore) + re-exported core ports
    adapters/    Sheet mapping, CSV/in-memory stores, Vapi, Telegram link calls
    services/    use cases; depend only on ports; publish LeaderStatusChanged
    api/         thin FastAPI routers
    data_gen/    NVIDIA Data Designer config for fake Sheet data
    container.py composition root — the only place that knows concrete classes
  registration/    registration & data intelligence (same layering)
    domain/      normalisers, cleaning + dedupe + team
                 rules -> CleaningReport, leader rows, CSV upload parsing
    adapters/    Sheet stores (RawRegistrations, Participants, Teams, Leaders), catalogs
    services/    ingestion, leader sync (idempotent), analytics
    api/         /registration/* and /analytics/* (organizer only, masked output)
    data_gen/    deterministic fake registrations (with dirty rows)
  promotion/       timeline + captions (LLM), posters (Pillow), UTM links, publishers
                   (Telegram channel, SMTP, export files), scheduled posts as Proposals
  logistics/       rooms.py / pickups.py (CP-SAT), re-plan on LeaderStatusChanged
  judging/         panels.py (CP-SAT), scoring.py (z-scores, ranks), awards, one-time
                   score links (hashed tokens), fake-mode judge simulation
  postevent/       certificates + report PDFs (fpdf2 + HarfBuzz shaping, Noto fonts),
                   feedback analysis (NPS, themes),
                   thank-you emails and 48 h reminders, raw-data purge Proposal
  synthetic/       deterministic synthetic event (rooms, judges, arrivals, feedback ...)
  seed.py          `python -m hackpilot.seed`: writes data/registrations_raw.csv + data/synthetic/
  demo.py          `python -m hackpilot.demo`: full lifecycle -> artifacts/demo/
  dashboard/       Streamlit UI over the HTTP API (UI only, outside the coverage gate)
data/catalogs/    colleges, cities, states, stations, tracks, skills (name, aliases)
                  + abbreviations.csv (univ -> university, engg -> engineering ...)
data/synthetic/   synthetic event data written by the seed command
data/fonts/       Noto Sans, Noto Sans Telugu, Noto Sans Devanagari (SIL OFL, see OFL.txt)
docs/SPEC.md      specification and milestone plan
```

### Module rules

- `core` imports no feature, and features never import each other. This is enforced by
  [tests/core/test_import_rules.py](tests/core/test_import_rules.py).
- New code imports shared pieces from `hackpilot.core` directly. Arrival's re-exports of
  core ports and builders exist only for its existing code.
- Features talk through `core.events`: a publisher emits a shared event type defined in
  `core/events.py`, with plain-value fields, and other features subscribe. Subscriber errors
  are logged and never reach the publisher.
- Each feature adds its own `<Feature>Settings(CoreSettings)` in `<feature>/config.py`.
- Tests for new code go in `tests/<module>/` (for example `tests/core/` or `tests/arrival/`).

### Escalation rules (`domain/policy.py`)

`attempts` counts calls made, including the one just finished. First match wins:

| Situation                                   | Action   | Status    |
|---------------------------------------------|----------|-----------|
| Unanswered (no answer/busy/voicemail/failed), attempts < max | RETRY    | NO_ANSWER |
| Unanswered, attempts ≥ max (default 2)      | ESCALATE | ESCALATED |
| Answered, problem reported                  | ESCALATE | ESCALATED |
| Answered, delay ≥ 30 min                    | ESCALATE | ESCALATED |
| Answered, 0 < delay < 30 min                | ALERT    | DELAYED   |
| Answered, reached / on time                 | ALERT    | CONFIRMED |

`problem_reported` is an explicit boolean set by the call layer. In Phase 4 the
Vapi assistant's structured-data schema gets a `problem_reported` field in addition
to `reached`, `eta`, `delay_minutes` and `notes`.

## Fake Sheet data (NVIDIA Data Designer)

`data/group_numbers.csv` is the seed (`phone,group_name`). Put one row per real
team-leader number. Write phones as 10 digits (`9989609980`) or E.164 (`+919989609980`).

```bat
uv sync --group datagen
uv run --group datagen python -m hackpilot.arrival.data_gen.generate
```

This runs `data-designer create` on
[team_leaders.py](src/hackpilot/arrival/data_gen/team_leaders.py) with `--num-records`
equal to the seed row count, exports `data/leaders.csv` in the Sheet's column order,
and verifies it. Run the verifier on its own with
`uv run python -m hackpilot.arrival.data_gen.verify`.

- Sampler columns only, so no LLM or API key is needed. `leader_name` is a Jinja
  expression over a dropped `person_from_faker` (en_IN) helper column.
- The seed is read in ORDERED mode, so each number is used exactly once, in order.
- Sheet layout is defined once in
  [sheet_schema.py](src/hackpilot/arrival/adapters/sheet_schema.py).
  `expected_arrival` is `YYYY-MM-DD HH:MM` in IST.
- The datagen group is not needed for the app or the tests.

> Data Designer 1.2.0 can't read a seed whose path contains an apostrophe (it builds
> an unescaped DuckDB query). The config detects this and stages a byte-identical copy
> of the seed in the system temp folder.

## Google Sheet + Telegram (Phase 3)

- Import `data/leaders.csv` into the worksheet tab named by `GOOGLE_WORKSHEET_NAME`
  with "Convert text to numbers, dates and formulas" **off**. Columns are found by
  header name, so you can reorder them or add your own (extra columns are kept).
- Enable the **Google Sheets API** in the service account's Cloud project and share
  the Sheet with the service account email as Editor.
- The app writes cells RAW (phones stay text; notes are never run as formulas).
- Telegram: every coordinator name in the Sheet must be a key in
  `TELEGRAM_COORDINATOR_CHAT_IDS`; unknown coordinators are routed to the organizer.
  Each recipient must have sent `/start` to the bot once.

Live smoke check (reads the Sheet, sends one organizer message, never writes):

```bat
uv run python scripts/smoke_phase3.py
```

Add `--no-send` to only read.

## Calling flow (Phase 4)

```
POST /start-calls ─► CallCampaignService ─► CallProvider (Vapi | Fake)
                          ▲                          │ call ends
                          │ retry after 5 min        ▼
                     Scheduler ◄── RETRY ── POST /vapi/webhook (end-of-call-report)
                                                     │ VapiReportParser → CallResult
                                                     ▼
                     CallResultHandler: EscalationPolicy → Sheet update → Telegram
```

- No answer / busy / voicemail / failed to connect → `NO_ANSWER`, redial after
  `RETRY_DELAY_SECONDS`; after `MAX_ATTEMPTS` (2) → organizer escalation.
- A call that ends normally but yields no travel details is treated as `NO_ANSWER`
  (retried), never as confirmed.
- If no end-of-call report arrives within `CALL_TIMEOUT_SECONDS` (tunnel down, etc.)
  the call counts as FAILED, so a leader can't get stuck in `CALLING`.
- Duplicate or stale reports (same/old `call.id`) are ignored.
- Vapi has no call-level metadata: `row_id` is sent in `assistantOverrides.metadata`
  and `variableValues`; the parser reads either, else maps by call id.
- Travel details come from the `travel_status` structured output
  (`artifact.structuredOutputs`); legacy `analysis.structuredData` also works.

### Endpoints

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/health` | none | liveness |
| GET | `/status` | secret | all leaders and their status |
| POST | `/start-calls` | secret | call every `PENDING` leader |
| POST | `/calls/{row_id}` | secret | call one leader (live testing) |
| POST | `/vapi/webhook` | secret | Vapi server messages |
| GET | `/talk/{token}` | link token | talk page (does not spend the link) |
| POST | `/talk/{token}/session` | link token | web-call config for the page |
| POST | `/talk/{token}/started` | link token | call started: spends the link |
| GET | `/bot-invites` | organizer | leaders not registered with the Telegram bot |
| POST | `/bot-invites` | organizer | create a "send registration invite" Proposal |

"secret" = `X-Vapi-Secret: <VAPI_WEBHOOK_SECRET>` or `Authorization: Bearer <...>`.
"organizer" = `X-Organizer-Key: <ORGANIZER_API_KEY>` (or Bearer). Live mode refuses every
protected request if its key is unset; fake mode allows requests when the key is unset.
Both appear as **Authorize** schemes in http://localhost:8000/docs.

`/start-calls` returns `started`, `failed`, `skipped` and `skip_reasons` (row id -> why,
e.g. `"not registered with bot"`).

### Fake mode (no accounts)

```bat
uv run python scripts/fake_demo.py
set MODE=fake
uv run python -m hackpilot
```

The first command runs the whole flow in about 10 s and prints the alerts. The last
one starts the API on http://127.0.0.1:8000 (another port: `--port 8010`). If the
port is taken, it stops with a message instead of starting.

Fake calls follow scripted scenarios per row (reached / no answer twice /
busy then 45 min late / 15 min late / problem / provider error then reached).

### Live mode

1. `cloudflared tunnel --url http://localhost:8000` → put the `https://…trycloudflare.com`
   URL in `PUBLIC_BASE_URL`.
2. `uv run python scripts/configure_vapi_assistant.py` (dry run), then add `--apply`.
   Re-run after every tunnel URL change.
3. Start the API:
   ```bat
   set MODE=live
   uv run python -m hackpilot
   ```
4. Call one leader (or use **Authorize** + `POST /calls/{row_id}` in `/docs`):
   ```bat
   curl.exe -X POST -H "X-Vapi-Secret: %VAPI_WEBHOOK_SECRET%" http://localhost:8000/calls/L001
   ```
   `%VAPI_WEBHOOK_SECRET%` works only after `set VAPI_WEBHOOK_SECRET=...` in the same
   window; otherwise paste the secret.

Notes:
- If the configure script's readback shows `server.headers` was not kept, or webhooks
  get 401: in the Vapi dashboard create a Custom Credential (header `X-Vapi-Secret`, or
  Bearer) holding `VAPI_WEBHOOK_SECRET` and attach it to the assistant's Server URL.
- Live mode saves every raw webhook body to `artifacts/vapi-webhooks/` (git-ignored;
  contains phone numbers and transcripts) for debugging.
- To repeat a test, set the row back to `status=PENDING`, `attempts=0` in the Sheet.
  A row left in `CALLING` after a server restart is not redialled automatically.
- Twilio trial numbers play a notice and ask the callee to press a key first.

## Telegram link channel (default, zero cost)

`CALL_CHANNEL=telegram_link`: "calling" a leader sends them a Telegram message with a
personal **Tap to talk** button. It opens `/talk/<token>`, a mobile page that starts a
Vapi **web** call (Web SDK `@vapi-ai/web@3.1.1` via esm.sh) with the same assistant.
`CALL_CHANNEL=phone` keeps the original Vapi phone-call path.

1. **Registration:** leaders open the bot and send `/start`, then tap
   "Share my phone number". The server (long-polling `getUpdates`) matches the number
   to their Sheet row and stores `leader_chat_id`. Only the sender's *own* contact is
   accepted. Leaders without a chat id cannot get links: `/start-calls` **skips** them
   with the reason `not registered with bot` (status stays `PENDING`, no attempt used,
   nobody escalated). `/status` and the dashboard show `registered with bot: yes/no`;
   the dashboard's **Send registration invite** button (or `POST /bot-invites`) creates
   a Proposal. Once approved, each unregistered leader's coordinator (the organizer
   if none is set) gets a message to forward, linking to `https://t.me/<TELEGRAM_BOT_USERNAME>`.
   In `MODE=fake` the console bot cannot receive `/start`, so every synced leader gets a
   console chat id (`console-<row_id>`). Talk links are then printed in the server window.
2. **Links:** random 32-char tokens, valid `TALK_LINK_TTL_SECONDS` (30 min), one
   conversation each (spent when the call starts). URLs contain no phone or row id.
   Opening the page never spends the link (previews are safe). Tokens live in memory:
   restart the server = send new links.
3. **Correlation:** each link has a server-issued `attempt_id` passed to Vapi in
   `variableValues` (the only override a restricted public key allows). The webhook maps
   it back to the row on the server; browser-supplied values are never trusted.
4. **No answer:** no completed call `LINK_RESPONSE_TIMEOUT_SECONDS` (10 min) after a link
   → one reminder link; still nothing after that → organizer escalation (same
   `EscalationPolicy`). If the leader is mid-call at the deadline (the page reports
   call start), it waits `CALL_IN_PROGRESS_GRACE_SECONDS` once more. An answer on an
   older link still counts.
5. **Security:** in the Vapi dashboard restrict the **public key** to this assistant
   and to your tunnel origin (Allowed Origins), otherwise anyone with the key can spend
   your credits. Quick-tunnel URLs change on every run: update the origin each time.

Live run order: `cloudflared tunnel --url http://localhost:8000` → set `PUBLIC_BASE_URL`
→ `uv run python scripts/add_sheet_columns.py --apply` (once) →
`uv run python scripts/configure_vapi_assistant.py --apply` → `set MODE=live` then
`uv run python -m hackpilot` → leader sends `/start` to the bot → `POST /calls/<row_id>`.

(PowerShell instead of cmd: `$env:MODE="live"; uv run python -m hackpilot`.)

## Registration & analytics in fake mode

No credentials needed. The fake Form tab is seeded from `data/registrations_raw.csv`:
111 raw rows with planted dirt, which clean to 100 participants, 25 teams and 23
leaders synced. Teams T007 (no leader) and T013 (two leaders) become action items.

**Nothing is saved in `MODE=fake`.** Every tab lives in memory and starts fresh each
time the server starts, so there is nothing to reset: restart the server. The first
ingest of a fresh server always reports `"new": 111`; ingesting again in the same run
reports `"new": 0` (the rows are already stored). If a "fresh" server answers
`"new": 0`, the request reached an older server still running on that port: the
API now refuses to start on a busy port.

Terminal 1 (API):

```bat
set MODE=fake
uv run python -m hackpilot
```

Terminal 2 (dashboard), then open http://localhost:8501:

```bat
uv run streamlit run src/hackpilot/dashboard/app.py
```

Terminal 3 (or use http://localhost:8000/docs instead):

```bat
curl.exe -X POST http://localhost:8000/registration/ingest-form
curl.exe http://localhost:8000/registration/report
curl.exe http://localhost:8000/analytics/summary
curl.exe -X POST -H "Content-Type: text/csv" --data-binary @my.csv http://localhost:8000/registration/upload
curl.exe -X POST -H "X-Vapi-Secret: %VAPI_WEBHOOK_SECRET%" http://localhost:8000/start-calls
```

- `/start-calls` needs the `X-Vapi-Secret` header only if `VAPI_WEBHOOK_SECRET` is set
  in `.env`. With the default `CALL_CHANNEL=telegram_link`, talk links are printed in
  terminal 1. `set CALL_CHANNEL=phone` before starting the API gives scripted fake
  phone calls instead.
- Regenerate the fake data files with `uv run python -m hackpilot.seed`.

How the data is handled:

- Raw rows are kept untouched in `RawRegistrations`; cleaned data goes to
  `Participants` and `Teams`.
- Ids do not depend on row order (sorting the form tab changes nothing):
  - raw ids hash each row's content;
  - participant ids are `P` + a hash of the form timestamp and the normalized email;
  - team ids number teams by first submission.
- Fuzzy matching of college, city and state uses `token_sort_ratio` ≥ 85
  (`FUZZY_MATCH_THRESHOLD`), after expanding `data/catalogs/abbreviations.csv`. Names
  that share only generic words ("... Engineering College") are not merged; such
  values are kept and flagged.
- Leader sync marks the rows it creates with `managed_by = registration`. It never
  updates, overwrites or deletes any other row: a typed-in row with the same team id
  or leader phone is reported as a conflict.
  - It writes only the registration-owned columns, so arrival status, attempts and
    chat id are never overwritten.
- Action items (teams that cannot be called, rows rejected for missing consent) appear
  in the cleaning report, `GET /analytics/summary` and the dashboard. Contact details
  of rejected rows are masked.
- Actions that reach people go through `/proposals`: approve or reject, or set
  `AUTO_APPROVE=true` to skip the wait. Every executed proposal lands in `AuditLog`.
- In live mode set `ORGANIZER_API_KEY`; the dashboard also needs
  `DASHBOARD_ARRIVAL_SECRET`.

## Real registrations: Google Form in live mode

Sign-ups come from a Google Form linked to the Sheet in `GOOGLE_SHEET_ID`. HackPilot
reads the Form's response tab, cleans the answers into `Participants` and `Teams`, and
adds team leaders to `Leaders`. It never changes the response tab, and it never creates
it: Google names the tab when you link the Form.

### 1. The Sheet

- Share it (Editor) with the service account's `client_email` in `creds.json`.
- **File > Settings > Locale: India.** Form timestamps are then `dd/mm/yyyy`, which is
  how the cleaner reads dates. With a US locale, 05/12 would be read as 12 May.

### 2. The Form

Use these question titles (case and a trailing `*` don't matter). The cleaner matches
titles, not order; other questions are kept in the raw rows and otherwise ignored.

| Question title | Type | Needed |
|---|---|---|
| Full Name | Short answer | yes |
| Email Address | Short answer (or the Form's "Collect email addresses") | yes |
| Phone Number | Short answer, 10-digit Indian mobile or +91… | yes |
| Team Name | Short answer, the same spelling for the whole team | yes |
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
Then **Responses > Link to Sheets > Select existing spreadsheet** and pick the Sheet.
The tab is usually `Form Responses 1`; if Google picks another name, set
`FORM_RESPONSES_TAB` to it.

### 3. Settings in `.env`

```bat
uv run python -c "import secrets; print(secrets.token_urlsafe(48))"
uv run python scripts/hash_password.py
```

Put the first output in `SESSION_SECRET` and the second in `ADMIN_PASSWORD_HASH`:

```
SESSION_SECRET=<48 random characters from the first command>
ADMIN_EMAIL=<your sign-in email>
ADMIN_PASSWORD_HASH=<hash from the second command>
ORGANIZER_API_KEY=<any long random string, for scripts and /docs>
EVENT_DATE=2026-12-20
FORM_SYNC_SECONDS=300
```

- `FORM_SYNC_SECONDS=300` pulls new answers every 5 minutes. Leave it at `0` to pull
  only with **Pull new sign-ups** on the Registrations page.
- `NVIDIA_API_KEY` is optional: without it, post text and reports use the built-in
  templates.
- More users (coordinators, judges): add rows to the `Users` tab with columns `email`,
  `name`, `role`, `password_hash`, `station`, `judge_id`.

### 4. Check, then start

Submit one test answer in the Form, then run the read-only check. It prints counts and
question titles only, never anyone's answers:

```bat
uv run python scripts/check_live.py
```

It ends with `ready for MODE=live` or lists what to fix: missing settings, the Sheet
locale, the Form tab, questions it could not match, and why answers would be left
out. The check stores nothing, so now **delete the test answer** (Form > Responses, and
its row in the response tab). Once the server has pulled an answer, `RawRegistrations`
keeps it until the post-event purge. Then:

```bat
set MODE=live
uv run python -m hackpilot
```

In a second window:

```bat
cd web
npm run dev
```

Open http://localhost:5173 and sign in with `ADMIN_EMAIL`. The Registrations page
shows when the Form was last read, or why it could not be. Starting in live mode also
starts the Telegram bot; no leader is called until you start calls.

- Edited Form answers come in as a new row; the same person (by email or phone)
  keeps their id, and the most complete, then latest, answer wins.

## Go-live: event data, tunnels and a safe first test

### Your event's data

| What | Template (committed) | Your filled copy (git-ignored) | Loaded into |
|---|---|---|---|
| Colleges, cities | `data/catalogs/event/colleges.csv`, `cities.csv` | edit in place, then `EVENT_CATALOG_DIR=data/catalogs/event` in `.env` | read at startup |
| Rooms | `data/templates/rooms.csv` | `data/event/rooms.csv` | `Rooms` tab |
| Vehicles | `data/templates/vehicles.csv` | `data/event/vehicles.csv` | `Vehicles` tab |
| Coordinators | `data/templates/coordinators.csv` | `data/event/coordinators.csv` | `Coordinators` tab |
| Judges | `data/templates/judges.csv` | `data/event/judges.csv` | `Judges` tab |
| Portal users | `data/templates/users.csv` | `data/event/users.csv` | `Users` tab |

Rows starting with `#` are examples and are ignored. Values:
- **Rooms:** `gender` is `male`, `female` or `any`.
- **Coordinators and users:** `station` must be a name from `data/catalogs/stations.csv`.
- **Coordinators:** `chat_id` is the number Telegram's @userinfobot shows that person.
- **Judges:** `expertise_tracks` are separated by `;`, and `max_teams` is a number.
- **Users:** each `password_hash` comes from `uv run python scripts/hash_password.py`.
  A judge's `judge_id` matches the Judges tab.

```bat
mkdir data\event
copy data\templates\rooms.csv data\event\rooms.csv
rem ... fill it in (Excel: save as CSV UTF-8), then:
uv run python scripts/load_tab.py rooms --check
uv run python scripts/load_tab.py rooms
```

Do the same for `vehicles`, `coordinators`, `judges` and `users`. `--check` writes
nothing. Loading refuses a tab that already has rows unless you add `--replace`. Problems
are reported as row and column, never with the row's contents.

### Public URLs (two tunnels)

Talk links and Vapi webhooks go to the API. Judges open the portal from their phones.
Each needs its own https URL:

```bat
tools\cloudflared.exe tunnel --url http://localhost:8000
tools\cloudflared.exe tunnel --url http://localhost:5173
```

Put the first URL in `PUBLIC_BASE_URL` and the second in `WEB_BASE_URL`, then run
`uv run python scripts/configure_vapi_assistant.py --apply`. In the Vapi dashboard, add
the first URL to the public key's Allowed Origins. Quick-tunnel URLs change on every
start, so redo this step each time; a named Cloudflare tunnel keeps them fixed.

### One-click start

- **`run-live.bat`** (real event) runs these steps in order:
  1. Opens both tunnels and reads their new addresses.
  2. Runs `check_live.py`. If it reports problems, it asks before going on.
  3. Points the Vapi assistant at the new API address.
  4. Starts the API (`MODE=live`) and the production portal.
  5. Opens the portal in your browser.

  The addresses are passed to the API for this run only, so `.env` is never edited.
  It cannot set Vapi's Allowed Origins: add the printed API address there by hand.
- **`run-fake.bat`** starts the API and portal on synthetic data. Nobody is contacted
  and nothing is saved. Sign in with the demo users (password `hackpilot`).

Double-click either file, or run it from cmd. To stop, close the windows it opened.

### Checklist

1. `uv run python scripts/check_live.py` ends with `ready for MODE=live`.
2. Window 1, the API: `set MODE=live` then `uv run python -m hackpilot`.
3. Window 2, the portal: `cd web` then `npm run serve` (the production build on port
   5173; `npm run dev` also works).
4. Windows 3 and 4: the two tunnels above.
5. Open the `WEB_BASE_URL` address and sign in with `ADMIN_EMAIL`.
6. **Safe first test (you are the only team):**
   1. In the Form, answer as a Team Leader. Use your own phone and email, `Need
      accommodation? = Yes`, a station from the list and an arrival time.
   2. Registrations > **Pull new sign-ups**. You show as 1 participant and 1 team
      ("team too small" is expected).
   3. In Telegram, open your bot, send `/start` and share your phone number.
   4. Arrivals > **Start calls**. You get a **Tap to talk** message; tap it and talk.
      Your row turns confirmed (or delayed).
   5. Logistics > **Plan rooms**, then approve it in Approvals. You get one room email.
7. **Clean up after the test** (stop the API first; keep row 1, the header, in every tab):
   - Form > Responses: delete your answer.
   - Sheet: delete your data rows in these tabs:
     - `Form Responses 1`, `RawRegistrations`, `Participants`, `Teams`
     - `Leaders`: only your row, the one marked `managed_by = registration`
     - `RoomAssignments`, `LogisticsPlans`, `Proposals`, `AuditLog`
   - Start the API again. Talk links live in memory, so old ones stop working.

`python -m hackpilot.seed`, `python -m hackpilot.demo` and the data generators refuse to
run while `MODE=live`. Run them from a new window after `set MODE=fake`.

## Development

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bat
uv sync
copy .env.example .env
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests scripts
```

`uv sync` creates `.venv` and installs the dependencies. Fill in `.env` after copying
it, and never commit it. `uv run pytest` also enforces the coverage floors (core ≥ 90%,
each feature's domain+services ≥ 95%; see `tests/coverage_gate.py`).

## Secrets

Secrets are read only from `.env` (see `.env.example`) and held as `SecretStr`, so
they never appear in reprs or logs. `.env` and `creds.json` are git-ignored.
