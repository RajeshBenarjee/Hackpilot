# HackPilot: live jury demo

You sign up a new team in front of the jury, and the whole event flow then runs on
that team: clean the sign-up, put it on the arrivals board, call the leader with AI
voice, plan a room and a pickup, and wait for your approval. Your existing data stays
as it is. The demo adds one new team, which gets the next free id (T008).

---

## A. The day before

1. **Pick a phone that rings in the room.** The AI calls the team leader, so the
   leader's phone must be with you: a second SIM, or a friend's phone. It must not
   be a number you have already used in a test sign-up, or in the hand-made rows
   L001–L003 on the Leaders tab.
2. **Pick two email addresses** that you can open on your laptop. Gmail "plus"
   addresses work and are treated as new: `yourname+demo1@gmail.com` (the leader)
   and `yourname+demo2@gmail.com` (the member). Both land in your normal inbox.
3. **Check that they are unused.** This reads the Sheet and writes nothing:
   ```
   cd "C:\Benarjee's Documents\Projects\Hackpilot"
   uv run python scripts/demo_check.py
   ```
   Type the leader's phone, the leader's email and `Team Nova`. Every line must say
   `free`. Run it again for the member's phone and email.
4. **Judges (optional, for the judging step).** Open `data\event\judges.csv` and
   replace the three `@example.org` emails with real ones (yours, or the jury's if
   you want them to score). Then:
   ```
   uv run python scripts/load_tab.py judges --check
   uv run python scripts/load_tab.py judges
   ```
   Rooms (8), vehicles (3) and coordinators (4) are already loaded.
5. **Rehearse once** with a different team name, phone and emails, so that the real
   run is the first time the jury sees Team Nova.

## B. 30 minutes before

1. Close any old HackPilot windows, then double-click `run-live.bat`. Wait until the
   portal opens in the browser. Note the `https://….trycloudflare.com` link.
2. Sign in as `rajeshbenarjee01@gmail.com`. Test the password first with
   `uv run python scripts/hash_password.py --check` if you are unsure.
3. Open the Google Form on your phone (or a second browser tab) and the Google
   Sheet in another tab.
4. Arrange the browser tabs in order: portal Overview, Google Form, Google Sheet,
   Gmail, Telegram.

---

## C. The data to type into the Form

Two answers, one per person. Copy the values exactly. Some values are written
"messy" on purpose (`SC`, `Hyd`, a phone number with spaces) so you can show the
clean-up.

| Question | Answer 1: leader | Answer 2: member |
|---|---|---|
| Full Name | Arjun Mehta | Sneha Reddy |
| Email Address | yourname+demo1@gmail.com | yourname+demo2@gmail.com |
| Phone Number | the leader phone, typed with a space: `98xxx xxxxx` | the member phone |
| Team Name | Team Nova | team nova (lowercase, on purpose) |
| Role | Leader | Member |
| Consent | Yes / I agree | Yes / I agree |
| College | IIT Hyderabad | IIT Hyderabad |
| City | Hyd | Hyderabad |
| State | Telangana | Telangana |
| Gender | Male | Female |
| Track | AI/ML | AI/ML |
| Skills | Python, React | Figma, Python |
| Need accommodation? | Yes | Yes |
| Arrival Station | SC | SC |
| Arrival Time | 20/12/2026 09:30 | 20/12/2026 09:30 |
| How did you hear about us? | Instagram | Instagram |

Rules that keep the team valid: exactly one Leader; 2 to 4 members; the same team
name (capitals and spaces don't matter); the leader has a phone number, a station
and an arrival time.

---

## D. The demo, step by step

Each step lists what to **do**, what to **say**, and the reason behind it (**why**),
in case the jury asks.

### 1. The problem (30 s): Overview page
- **Do:** show the Overview: registration, rooms, arrivals and judging at a glance.
- **Say:** "Running a hackathon means hundreds of messy sign-ups, people arriving
  at different stations at different times, rooms, pickups and judges. Organizers
  do this in spreadsheets and phone calls. HackPilot runs it from one Google Sheet,
  and an AI does the routine work."
- **Why:** organizers already live in Google Sheets and Forms. HackPilot uses that
  Sheet as its database, so there is nothing new to install for the team, and
  everyone can still open the Sheet.

### 2. Live sign-up: Google Form
- **Do:** fill in Answer 1, then Answer 2, in front of them.
- **Say:** "This is the normal Google Form participants use. I'm signing up a team
  of two right now."

### 3. Cleaning: Registrations page
- **Do:** Registrations → click **Pull new sign-ups**. (The system also checks on
  its own every 5 minutes; the button does it now.) Search `Nova`.
- **Say:** "Two people, one team. I typed `SC`, `Hyd`, a phone number with spaces
  and a lowercase team name. HackPilot standardized them: Secunderabad Junction,
  Hyderabad, an international phone format, one team, Team Nova. Contact details
  are masked on screen."
- **Show:** the Teams tab (Team Nova, 2 members, leader marked) and **Data
  quality** (what was fixed, what still needs a person).
- **Why:** real sign-up data is messy: typos, abbreviations, duplicates. Duplicate
  sign-ups (same email or phone) are merged automatically. Problems such as a
  missing leader or a team that is too small are flagged instead of silently
  dropped. Masking keeps personal data off projected screens.

### 4. Arrivals board
- **Do:** open Arrivals. Team Nova is there: 09:30, Secunderabad Junction, Train.
- **Say:** "Valid teams flow straight to the arrivals board. The station decides
  train or bus and which coordinator meets them."
- **Why:** the board is grouped by time and station so a coordinator at a station
  sees only their own arrivals. Incomplete teams are held back with a reason, so
  nobody gets called with wrong data.

### 5. Logistics: rooms and pickups
- **Do:** Logistics → Rooms → **Plan rooms** (or "New room plan"). Then Pickups →
  **Plan pickups**.
- **Say:** "HackPilot proposes rooms by gender and capacity: Arjun goes to a men's
  room and Sneha to a women's room. It groups pickups by station and arrival time
  into the vehicles we have. Nothing is saved or sent yet."
- **Why:** these are the two biggest planning jobs before the event, and both
  change when people sign up late or arrive late.

### 6. Approvals: the human in the loop
- **Do:** open Approvals. Show the two pending plans, open one to show exactly
  what it will do, then approve both.
- **Say:** "Every action that leaves the system (emails, Telegram messages, posts)
  waits here for a person to approve it. The AI proposes and the organizer
  decides."
- **Then:** open Gmail. The room and pickup emails for Arjun and Sneha have
  arrived (they're your +demo addresses).
- **Note:** approving also emails the other sign-ups that have a room or pickup,
  meaning your earlier test entries. Every email goes to an address that was
  typed into your Form.
- **Why:** safety and trust. An AI should never email 300 people or message
  coordinators on its own.

### 7. AI voice call (the highlight)
- **Do:** Arrivals → hover over the Team Nova row and click **Call**. Use only
  this row's Call button, *not* "Start calls": that calls every pending leader,
  including your older test rows. The leader phone rings. Answer it on speaker
  and say, for example: *"I'm on the train, but it's running about 30 minutes
  late."*
- **Say:** "An AI voice agent calls each team leader to confirm their train or
  bus. No coordinator has to make 200 calls."
- **Then:** the row's status changes to **Delayed** with the new time. Nobody has
  to refresh: the board updates live. Open Logistics → **Re-plans**: the delay
  has already produced a new pickup proposal, waiting in Approvals.
- **Why:** confirming arrivals is the most time-consuming job on event day.
  Unanswered calls are retried; after 2 failed attempts, or if the leader reports
  a problem, the row is **escalated** to the organizer on Telegram. A delay
  reported on the phone changes the pickup plan automatically, but still only as
  a proposal for a person to approve.

### 8. Audit log
- **Do:** open Audit log.
- **Say:** "Every decision is recorded: who approved what, and when."
- **Why:** accountability. If something goes wrong on event day, you can see
  exactly who decided it.

### 9. Judging (if judges are loaded)
- **Do:** Judging → plan panels → approve. Each judge gets a one-time scoring link
  by email. Open one on a phone and score Team Nova; the leaderboard updates.
- **Why:** judges are matched to tracks by expertise, and never judge a team from
  their own college (conflict-of-interest check). Scoring links work on a phone
  without an account.

### 10. Close (20 s)
- **Say:** "From a Google Form answer to a confirmed arrival, a room, a pickup and
  a judging slot, with a person approving every step that reaches real people."
- **Also mention, if asked:** Promotion plans the social posts and tracks which
  channel brought sign-ups (the "How did you hear about us?" answer). After the
  event, it sends certificates and feedback forms, and can delete the raw personal
  data.

---

## E. If something goes wrong

| What you see | Do this |
|---|---|
| Team Nova not on Registrations | Click **Pull new sign-ups** again. Check that both Form answers say the same team name. |
| Team Nova on Registrations but not Arrivals | Teams → **Send leaders to arrivals** shows the reason (missing leader, phone or station). |
| Two people merged into one | The phone or email was used before. Run `demo_check.py` before the demo. |
| Arrivals doesn't change after the call | Refresh the page once. The call result arrives through the tunnel, so leave the "tunnel – API" window open. |
| Portal link doesn't open | Tunnels expire. Close the windows and run `run-live.bat` again; it prints a new link. |
| Sign-in fails | `uv run python scripts/hash_password.py --check`; if it doesn't match, make a new hash. |

**Backup plan:** if the internet fails, double-click `run-fake.bat`. It runs the
same portal on built-in demo data (100 participants, 25 teams) with no Sheet,
calls or emails. Sign in as `admin@example.org` with password `hackpilot`.
