# HackPilot: Full Specification

HackPilot automates a hackathon end to end: promotion, registration and analytics, accommodation
and pickups, arrival confirmation, judging, and post-event follow-up. Organizers approve; the system executes.

## Status
- ✅ Arrival Confirmation (Telegram one-time voice links, Vapi, escalation policy, reminders) — `hackpilot.arrival`
- ✅ Milestone 0: package rename + core/arrival split
- ✅ Milestone 0.5: settings split, event bus, import rules, per-package coverage gate
- ✅ Milestone 1: Registration & Data Intelligence (tagged `v0.6-registration`)
- ✅ Milestone 1.1: fixes after review (see below)
- ✅ Milestone 2: Planning & Promotion — `hackpilot.promotion`
- ✅ Synthetic event generator + `python -m hackpilot.seed` — `hackpilot.synthetic`
- ✅ Milestone 3: Accommodation & Pickup Logistics — `hackpilot.logistics`
- ✅ Milestone 4: Event-Day Judging — `hackpilot.judging` (scoring via one-time email links; Telegram buttons not built)
- ✅ Milestone 5: Post-Event — `hackpilot.postevent`
- ✅ Milestone 6 (part): `python -m hackpilot.demo` full lifecycle on synthetic data + dashboard Lifecycle tab
- ⏭ Stage 2: real data and live services; Milestone 6 voice upgrade (Nemotron STT/TTS) and Mermaid README

## Non-negotiable rules
1. Keep the layering: domain / ports / adapters / services / api per feature package under `src/hackpilot/<feature>/`.
   `core` imports no feature; features never import each other; only `hackpilot/app.py` (composition root) imports all.
2. Cross-feature communication goes only through `core/events.py` (publish/subscribe) or shared Sheet data.
3. Every external service is a port with a real adapter AND a fake adapter. Everything runs in `MODE=fake` with no credentials.
4. All existing tests keep passing. Coverage floors: core ≥90%, each feature's domain+services ≥95%.
   New tests live in `tests/<feature>/`. `mypy` strict, `ruff check` and `ruff format --check` stay clean.
5. Reuse core: Sheets access, Telegram notifier, scheduler, settings base, paths, logging, events. No duplication.
6. Human-in-the-loop: any action that reaches people or commits resources (publishing, mass messages,
   room/pickup/judge plans, certificates) is created as a `Proposal` (core) and executes only after
   organizer approval, or automatically when `AUTO_APPROVE=true`. Every executed proposal is written to `AuditLog`.
7. LLM access via a core `LLMPort` (NVIDIA NIM / Nemotron adapter + deterministic fake).
8. Privacy: store only needed fields, record consent, never log raw phone numbers or emails (mask them).
9. Use uv only (`uv add`, `uv run`). Paths via `core/paths.py`; the project path contains an apostrophe.
10. Small commits; one commit (or squashed set) per milestone; stop and report after each milestone.

## Shared data (Google Sheet tabs; fake mode uses in-memory/CSV equivalents)
- `Participants`: id, name, email, phone (E.164), college, city, state, gender, team_id, role (leader/member),
  skills, track, needs_accommodation, arrival_station, arrival_time, consent, source (UTM), created_at, issues
- `Teams`: team_id, name, leader_participant_id, track, college, size
- `Leaders`: existing arrival tab — populated automatically from Teams + Participants
- `Rooms`, `RoomAssignments`, `Pickups` (pickup_id, station, window_start, vehicle, capacity, coordinator, participant_ids, status)
- `Judges` (judge_id, name, email, college, expertise_tracks, max_teams), `JudgingSlots`, `Scores` (judge_id, team_id, criterion, score)
- `Feedback`, `Proposals`, `AuditLog`

## Milestone 1: Registration & Data Intelligence (`hackpilot.registration` + `hackpilot.dashboard`)
Foundation pieces to add to core first (if not present): `Proposal` model + `ProposalRepository` port
(Sheet + in-memory adapters) + approve/reject service and API; `AuditLog`; `LLMPort` with fake adapter.

1. Ingestion
   - Read raw rows from a Google Form response sheet (configurable tab name) and from `POST /registration/upload` (CSV).
   - Raw rows are kept untouched in a `RawRegistrations` tab; cleaned data goes to `Participants`/`Teams`.
2. Cleaning pipeline (pure functions in domain, pandas allowed in services/adapters only)
   - Trim/normalize names (title case, collapse spaces); lowercase + validate emails.
   - Phones → E.164 (default region IN) using `phonenumbers`; reuse/extend `core` or arrival phone logic rather than duplicating.
   - Standardize college/city/state with fuzzy matching (`rapidfuzz`) against canonical lists in `data/`; keep unmatched values and flag them.
   - Normalize arrival station names and arrival times (various formats → ISO datetime, Asia/Kolkata).
   - Deduplicate by email or phone (keep the most complete/latest row); record merges.
   - Validate team rules (team size min/max from settings, exactly one leader per team).
   - Every row gets an `issues` list; output a `CleaningReport` (counts per issue type, duplicates merged, rows rejected).
3. Leader sync
   - Team leaders are synced into the arrival `Leaders` tab (name, phone, group=team, station, expected arrival,
     coordinator blank, status initial). Done via shared Sheet data — registration must not import arrival.
     Idempotent: re-running updates, never duplicates; never overwrites arrival-owned fields (status, attempts, chat id).
4. Analytics (services + `GET /analytics/*` JSON endpoints)
   - Registrations over time; by college / city / state; track & skill distribution; gender ratio;
     accommodation demand by gender; arrival-time histogram per station (feeds Milestone 3);
     promotion source (UTM) breakdown; data-quality summary from the CleaningReport.
5. Organizer dashboard (`hackpilot.dashboard`, UI-only, exempt from the coverage gate)
   - Streamlit app (`uv run streamlit run ...`) calling the API: analytics charts, cleaning report,
     Proposals queue (approve/reject), live arrival statuses from the Leaders tab.
6. Fake data
   - Extend the Data Designer seeding: ~100 participants, 25 teams, plus rooms and judges for later milestones,
     with deliberately dirty rows (bad phones, duplicate emails, misspelled colleges, mixed time formats, missing fields).
     Deterministic fake-mode fixtures for tests.
7. Done when: `MODE=fake` ingest → clean → sync leaders → analytics works end to end via API and dashboard;
   arrival's `/start-calls` works on the synced leaders; tests and floors pass.

## Milestone 1.1: Fixes after review
1. Teams without a callable leader (no leader / several leaders) appear with the reason as
   action items in the CleaningReport, the analytics summary and the dashboard.
2. Live-mode safety: leader sync never updates, overwrites or deletes Leaders rows it did not
   create (ownership column `managed_by`).
3. Fuzzy matching: `token_sort_ratio` + an abbreviation table in `data/`, threshold 85.
4. Arrival uses core `normalize_phone`; its duplicate is deleted.
5. Stable ids: participant ids from form timestamp + normalized email hash; a re-sorted
   sheet gives the same ids.
6. Consent-rejected rows are listed (masked) in the CleaningReport.
7. Fake mode persists nothing (documented); the API refuses to start on a busy port.
8. Telegram link channel: unregistered leaders are "skipped" with reason
   "not registered with bot"; fake mode gives synced leaders console chat ids; the dashboard
   shows "registered with bot: yes/no" and a "send registration invite" Proposal.
9. `X-Vapi-Secret` and `X-Organizer-Key` are OpenAPI API-key security schemes (Authorize button).
10. README commands for Windows cmd.

## Milestone 2: Planning & Promotion (`hackpilot.promotion`)
- `POST /promotion/plan`: event details → LLM-generated dated timeline (teaser → launch → reminders → last call) with channels and audiences.
- Per-post content: Instagram/LinkedIn captions, Telegram/WhatsApp broadcast text, email; optional poster image via Pillow.
- Unique UTM registration links per channel/post (feeds Milestone 1 source analytics).
- Scheduled publishing via core scheduler and a `PublisherPort`: Telegram channel + SMTP email adapters,
  export files for Instagram/LinkedIn, fake adapter. Each post is a Proposal.
- Daily job compares sign-ups per source and asks the LLM for strategy adjustments → Proposals.

## Milestone 3: Accommodation & Pickup Logistics (`hackpilot.logistics`)
- Room allocation with OR-Tools CP-SAT. Hard: gender, capacity, only those needing accommodation.
  Soft: teammates together, then same college. Explain anyone unassigned.
- Pickup plan: group by station + 30-min arrival windows, pack into vehicles by capacity, assign coordinators.
- Plans are Proposals; on approval write to Sheet and message each participant (room, pickup point, time, coordinator).
- Subscribe to `LeaderStatusChanged`: DELAYED/ESCALATED re-plans the affected pickup group and notifies its coordinator.
- Day-before job: send coordinators their schedules; flag unassigned rooms/pickups.

## Milestone 4: Event-Day Judging (`hackpilot.judging`)
- Panel formation with CP-SAT: match tracks/expertise, balance load (max_teams), no judge evaluates a team from their own college.
- Slot scheduling: no double-booking of judges, teams or rooms; buffers between slots.
- Scoring through Telegram inline buttons or one-time web links (reuse the arrival token approach via core if needed — move it to core rather than importing arrival).
- Ranking: per-judge z-score normalization, weighted criteria, tie-breaks, per-track and overall leaderboards.
- Dashboard: panel progress, missing scores, hidden leaderboard until released.

## Milestone 5: Post-Event (`hackpilot.post_event`)
- PDF certificates (participation, winners, judges) from templates.
- LLM-personalized thank-you + feedback emails with certificate attached; `EmailPort` with rate limit and retries; 48 h reminder to non-responders.
- Feedback analysis: sentiment + themes per question, NPS-style score, top praise/complaints.
- Final report (PDF + Markdown): registration funnel, promotion source performance, arrival stats,
  accommodation utilization, judging summary, winners, feedback insights, recommendations.
- Purge `RawRegistrations` after the event (privacy: raw rows hold unmasked contact data),
  created as a Proposal; the purge is written to `AuditLog`.

## Milestone 6: Voice upgrade, demo, docs
- NVIDIA Nemotron STT and TTS as Vapi providers, current setup as fallback.
- `make demo` / `uv run python -m hackpilot.demo`: full `MODE=fake` simulation from seed data to final report,
  including late and no-answer leaders.
- Optional NVIDIA Data Designer script for richer demo data (registrations, rooms, judges),
  in the `datagen` dependency group; the app and tests must not need it.
- README: Mermaid architecture diagram, setup per mode, env vars, API reference, demo walkthrough for judges.

## Report format after each milestone
What was added (files/packages), test count, coverage per package, lint/type status,
how to try it in `MODE=fake`, and any choices the owner should confirm.
