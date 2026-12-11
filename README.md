# HackPilot

Organizer tooling for a hackathon. Features so far:

- **Registration & Data Intelligence** (Milestone 1): ingest Google Form / CSV
  registrations, clean them, sync team leaders into the Leaders tab, analytics API and
  a Streamlit dashboard.
- **Arrival confirmation** (below): an AI calling agent for team leaders.

The full roadmap and rules are in [docs/SPEC.md](docs/SPEC.md).

> **Commands in this README are for Windows `cmd`.** `set NAME=value` lasts until the
> cmd window is closed; to keep a value, put it in `.env` instead. `curl.exe` ships with
> Windows 10/11. In cmd, `^` continues a line and `%NAME%` reads a variable.
> The easiest way to try the API is the browser: http://localhost:8000/docs
> (click **Authorize** to enter the organizer key or Vapi secret, if you set them).

## Arrival: AI Travel-Confirmation Calling Agent

An AI voice agent that calls event team leaders, confirms whether they have reached
their railway/bus station, updates live status in a Google Sheet, alerts the pickup
coordinator on Telegram, and escalates to a human organizer when calls go unanswered
or a leader is delayed (≥ 30 min) or reports a problem.

Runs entirely on free tiers (Vapi free credits, Twilio trial, Google Sheets API,
Telegram Bot API, NVIDIA build.nvidia.com, Cloudflare Tunnel).

> **Status:** Phases 1–3 complete; Phase 4 (calling + webhook + escalation) built and verified in fake mode. Full account setup and run
> instructions arrive in Phase 6.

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
    domain/      normalisers, fuzzy matching (rapidfuzz), cleaning + dedupe + team
                 rules -> CleaningReport, leader rows, CSV upload parsing
    adapters/    Sheet stores (RawRegistrations, Participants, Teams, Leaders), catalogs
    services/    ingestion, leader sync (idempotent), analytics
    api/         /registration/* and /analytics/* (organizer only, masked output)
    data_gen/    deterministic fake registrations, rooms, judges (with dirty rows)
  dashboard/       Streamlit UI over the HTTP API (UI only, outside the coverage gate)
data/catalogs/    colleges, cities, states, stations, tracks, skills (name, aliases)
                  + abbreviations.csv (univ -> university, engg -> engineering ...)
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
- Regenerate the fake data files with
  `uv run python -m hackpilot.registration.data_gen.generate`.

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
