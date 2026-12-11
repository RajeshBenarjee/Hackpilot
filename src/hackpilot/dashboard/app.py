"""HackPilot organizer dashboard.

uv run python -m hackpilot                          # API (another terminal)
uv run streamlit run src/hackpilot/dashboard/app.py
"""

from datetime import date, timedelta
from typing import Any

import pandas as pd
import streamlit as st

from hackpilot.dashboard.client import ApiError, HackPilotClient
from hackpilot.dashboard.config import DashboardSettings


def bar(rows: list[dict[str, Any]], label: str = "value", value: str = "count") -> None:
    if not rows:
        st.caption("No data yet.")
        return
    st.bar_chart(pd.DataFrame(rows).set_index(label)[value])


def action_items(items: list[dict[str, Any]]) -> None:
    if not items:
        st.success("No action items: every team can be called.")
        return
    st.subheader(f"Action items ({len(items)})")
    for item in items:
        label = "Team" if item["kind"] == "team" else "Registration"
        st.warning(f"**{label} {item['id']} · {item['title']}**: {item['reason']}")


def overview(summary: dict[str, Any]) -> None:
    action_items(summary["action_items"])
    quality = summary["data_quality"]
    cols = st.columns(4)
    cols[0].metric("Participants", summary["participants"])
    cols[1].metric("Teams", summary["teams"])
    cols[2].metric("Rejected rows", len(quality["rejected"]))
    cols[3].metric("Duplicates merged", quality["duplicates_merged"])

    st.subheader("Registrations over time")
    series = summary["registrations_over_time"]
    if series:
        st.line_chart(pd.DataFrame(series).set_index("date")[["cumulative", "count"]])
    left, right = st.columns(2)
    with left:
        st.subheader("Colleges (top 10)")
        bar(summary["colleges"])
        st.subheader("States")
        bar(summary["states"])
        st.subheader("Tracks")
        bar(summary["tracks"])
        st.subheader("Promotion source")
        bar(summary["sources"])
    with right:
        st.subheader("Cities (top 10)")
        bar(summary["cities"])
        st.subheader("Skills (top 15)")
        bar(summary["skills"])
        st.subheader("Gender")
        bar(summary["gender"], label="gender")
        st.subheader("Accommodation demand by gender")
        acc = summary["accommodation"]
        if acc:
            frame = pd.DataFrame(acc).set_index("gender")
            st.bar_chart(frame[["needs_accommodation", "participants"]])


def arrivals(summary: dict[str, Any]) -> None:
    st.caption("Arrivals per 30-minute window and station (input for pickup planning).")
    rows = [
        {"station": s["station"], "window": w["start"][11:16], "count": w["count"]}
        for s in summary["arrivals"]
        for w in s["windows"]
    ]
    if not rows:
        st.caption("No arrival times yet.")
        return
    table = pd.DataFrame(rows).pivot_table(
        index="window", columns="station", values="count", aggfunc="sum", fill_value=0
    )
    st.bar_chart(table)
    st.dataframe(table)


def data_quality(report: dict[str, Any]) -> None:
    st.subheader("Issues per participant")
    bar([{"value": k, "count": v} for k, v in report["issue_counts"].items()])
    st.subheader("Team problems")
    st.json(report["team_issue_counts"])
    st.subheader("Values standardised")
    st.json(report["standardized"])
    st.subheader("Rejected rows (contact details masked)")
    st.dataframe(pd.DataFrame(report["rejected"]))
    st.subheader("Merged duplicates")
    st.dataframe(pd.DataFrame(report["merges"]))


def proposals(client: HackPilotClient) -> None:
    organizer = st.text_input("Your name (recorded in the audit log)", value="organizer")
    pending = client.proposals("PENDING")
    if not pending:
        st.caption("Nothing waiting for approval.")
    for p in pending:
        with st.expander(f"{p['title']}  ·  {p['kind']}  ·  {p['id']}"):
            st.write(p["summary"])
            st.json(p["payload"])
            reason = st.text_input("Reason (for rejections)", key=f"reason-{p['id']}")
            approve, reject = st.columns(2)
            if approve.button("Approve", key=f"approve-{p['id']}"):
                done = client.decide(p["id"], True, organizer)
                st.success(f"{done['status']}: {done['result'] or done['error']}")
            if reject.button("Reject", key=f"reject-{p['id']}"):
                client.decide(p["id"], False, organizer, reason)
                st.info("Rejected.")
    st.subheader("Audit log")
    st.dataframe(pd.DataFrame(client.audit_log()))


def live_arrivals(client: HackPilotClient) -> None:
    rows = client.arrival_statuses()
    if not rows:
        st.caption("The Leaders tab is empty: ingest registrations first.")
        return
    frame = pd.DataFrame(rows)
    frame["registered with bot"] = frame.pop("registered_with_bot").map({True: "yes", False: "no"})
    st.bar_chart(frame["status"].value_counts())
    unregistered = int((frame["registered with bot"] == "no").sum())
    if unregistered:
        st.warning(f"{unregistered} leader(s) are not registered with the Telegram bot.")
        if st.button("Send registration invite (creates a Proposal)"):
            proposal = client.propose_invites()
            st.info(proposal["title"] if proposal else "Everyone is registered already.")
    st.dataframe(frame)


def promotion(client: HackPilotClient) -> None:
    with st.form("plan"):
        st.subheader("New promotion plan")
        today = date.today()
        name = st.text_input("Event name", "HackPilot Hyderabad 2026")
        left, right = st.columns(2)
        start = left.date_input("Start", today + timedelta(days=40))
        end = right.date_input("End", today + timedelta(days=41))
        deadline = left.date_input("Registration deadline", today + timedelta(days=35))
        venue = right.text_input("Venue", "T-Hub")
        city = left.text_input("City", "Hyderabad")
        tracks = right.text_input("Tracks (comma separated)", "AI/ML, Web3, HealthTech")
        if st.form_submit_button("Create plan (posts become Proposals)"):
            plan = client.create_plan(
                {
                    "name": name,
                    "start_date": str(start),
                    "end_date": str(end),
                    "registration_deadline": str(deadline),
                    "venue": venue,
                    "city": city,
                    "tracks": [t.strip() for t in tracks.split(",") if t.strip()],
                }
            )
            st.success(
                f"Plan {plan['plan_id']}: {len(plan['posts'])} posts "
                f"(timeline from {plan['timeline_source']}). Approve them in Proposals."
            )
    st.subheader("Sign-ups per source vs published posts")
    perf = pd.DataFrame(client.promotion_performance())
    if not perf.empty:
        st.bar_chart(perf.set_index("channel")[["signups", "posts"]])
        st.dataframe(perf)
    if st.button("Run strategy review (adjustments become Proposals)"):
        review = client.strategy_review()
        st.info(f"{len(review['adjustments'])} adjustment(s) from {review['source']}")
    posts = client.promotion_posts()
    st.subheader(f"Posts ({len(posts)})")
    if not posts:
        st.caption("No plan yet.")
        return
    frame = pd.DataFrame(posts)
    st.dataframe(frame[["post_id", "phase", "channel", "publish_at", "status", "receipt"]])
    scheduled = [p["post_id"] for p in posts if p["status"] == "SCHEDULED"]
    if scheduled:
        chosen = st.selectbox("Approved post to publish now", scheduled)
        if st.button("Publish now"):
            done = client.publish_now(chosen)
            st.success(f"{done['status']}: {done['receipt'] or done['error']}")
    with st.expander("Post texts"):
        for p in posts[:40]:
            st.markdown(f"**{p['title']}** · {p['status']}")
            st.text(p["text"])


def logistics(client: HackPilotClient) -> None:
    left, right = st.columns(2)
    if left.button("Plan rooms (CP-SAT, creates a Proposal)"):
        p = client.plan_rooms()
        left.info(f"{p['status']}: {p['summary']}")
    if right.button("Plan pickups (CP-SAT, creates a Proposal)"):
        p = client.plan_pickups()
        right.info(f"{p['status']}: {p['summary']}")
    rooms = client.rooms()
    st.subheader(f"Rooms: {rooms['guests']} guests, {rooms['beds']} beds")
    if not rooms["approved"]:
        st.caption("No approved room plan yet.")
    else:
        frame = pd.DataFrame(
            [
                {
                    "room": r["room_id"],
                    "building": r["building"],
                    "gender": r["gender"],
                    "beds": f"{len(r['occupants'])}/{r['capacity']}",
                    "occupants": ", ".join(o["name"] for o in r["occupants"]),
                }
                for r in rooms["rooms"]
            ]
        )
        st.dataframe(frame)
        for u in rooms["unassigned"]:
            st.warning(f"{u['name']} ({u['participant_id']}): {u['reason']}")
    pickups = client.pickups()
    st.subheader("Station pickups")
    if not pickups["approved"]:
        st.caption("No approved pickup plan yet.")
    else:
        trips = pd.DataFrame(
            [
                {
                    "pickup": t["pickup_at"][11:16],
                    "station": t["station"],
                    "vehicle": t["vehicle_id"],
                    "seats": f"{t['seats_used']}/{t['capacity']}",
                    "teams": ", ".join(x["name"] for x in t["teams"]),
                    "coordinator": t["coordinator"],
                }
                for t in pickups["trips"]
            ]
        )
        st.dataframe(trips)
        for u in pickups["unserved"]:
            st.warning(f"{u['name']} ({u['team_id']}): {u['reason']}")
    with st.expander("Arrivals as logistics sees them (delays from arrival calls)"):
        st.dataframe(pd.DataFrame(client.logistics_arrivals()))


def judging(client: HackPilotClient) -> None:
    left, mid, right = st.columns(3)
    if left.button("Plan panels (CP-SAT, creates a Proposal)"):
        p = client.plan_panels()
        left.info(f"{p['status']}: {p['summary']}")
    if mid.button("Simulate judges (fake mode)"):
        mid.info(f"{client.simulate_judges()['submitted']} scores submitted")
    if right.button("Publish results (creates a Proposal)"):
        right.info(client.publish_results()["summary"])
    panels = client.panels()
    if not panels["approved"]:
        st.caption("No approved panel plan yet.")
    else:
        for panel in panels["panels"]:
            st.markdown(f"**{panel['room']}** · judges {', '.join(panel['judges'])}")
            st.dataframe(
                pd.DataFrame(
                    [
                        {"start": x["start"][11:16], "end": x["end"][11:16], "team": x["team_id"]}
                        for x in panel["slots"]
                    ]
                )
            )
        st.caption(f"{len(panels['conflicts_avoided'])} conflict-of-interest pairs kept apart.")
    progress = client.judging_progress()
    if progress["expected"]:
        st.progress(progress["submitted"] / progress["expected"])
        st.caption(f"{progress['submitted']} of {progress['expected']} scores in")
    board = client.leaderboard()
    if board["overall"]:
        track = st.selectbox("Leaderboard", ["Overall", *board["tracks"]])
        rows = board["overall"] if track == "Overall" else client.leaderboard(track)["overall"]
        frame = pd.DataFrame(rows)
        frame["rank"] = [f"{r['rank']}=" if r["tied"] else str(r["rank"]) for r in rows]
        st.dataframe(frame[["rank", "team_name", "track", "score", "raw", "judges", "tie_break"]])
        for item in board["action_items"]:
            st.warning(item)
        broken = sum(1 for r in rows if r["tie_break"])
        if broken:
            st.caption(f"{broken} equal score(s) separated by the tie-break chain.")
        st.subheader("Judges (raw means: harsh vs lenient)")
        judges = pd.DataFrame(board["judges"])
        st.bar_chart(judges.set_index("judge_id")["mean"])


def post_event(client: HackPilotClient) -> None:
    left, mid, right = st.columns(3)
    if left.button("Send certificates + thank-you emails (Proposal)"):
        left.info(client.send_certificates()["summary"])
    if mid.button("Remind non-responders (Proposal)"):
        proposal = client.feedback_reminders()
        mid.info(proposal["summary"] if proposal else "Nothing to send (or already pending).")
    if right.button("Purge raw registrations (Proposal)"):
        right.info(client.propose_purge()["summary"])
    feedback = client.feedback()
    st.subheader("Feedback")
    if not feedback["responses"]:
        st.caption("No feedback yet.")
    else:
        cols = st.columns(4)
        cols[0].metric("Responses", f"{feedback['responses']}/{feedback['invited']}")
        cols[1].metric("Avg rating", feedback["average_rating"])
        cols[2].metric("NPS", feedback["nps"])
        cols[3].metric("Response rate", f"{feedback['response_rate']:.0%}")
        st.write(feedback["summary"])
        st.bar_chart(pd.Series(feedback["tones"], name="responses"))
        if feedback["themes"]:
            st.dataframe(pd.DataFrame(feedback["themes"]))
    st.subheader("Final report")
    if st.button("Build final report (Markdown + PDF)"):
        paths = client.build_report()
        st.success(f"Written: {paths['markdown']} and {paths['pdf']}")
    with st.expander("Preview"):
        st.markdown(client.report_markdown())


# (label, proposal kind that marks it done or "", action)
LIFECYCLE: list[tuple[str, str, str]] = [
    ("1. Pull registrations from the form", "", "ingest"),
    ("2. Plan rooms", "logistics.room_plan", "rooms"),
    ("3. Plan station pickups", "logistics.pickup_plan", "pickups"),
    ("4. Start arrival calls (delays re-plan pickups)", "", "calls"),
    ("5. Plan judging panels", "judging.panels", "panels"),
    ("6. Simulate judges (fake mode)", "", "simulate"),
    ("7. Publish results", "judging.publish_results", "publish"),
    ("8. Send certificates and thank-you emails", "postevent.certificates", "certificates"),
    ("9. Build the final report", "", "report"),
    ("10. Purge raw registrations", "registration.purge_raw", "purge"),
]


def lifecycle(client: HackPilotClient) -> None:
    st.caption(
        "Run the event step by step. Steps that create a Proposal wait for your approval in "
        "the Proposals tab (unless AUTO_APPROVE=true). The same run, fully automatic: "
        "uv run python -m hackpilot.demo"
    )
    proposals = client.proposals()
    executed = {p["kind"] for p in proposals if p["status"] == "EXECUTED"}
    waiting = {p["kind"] for p in proposals if p["status"] == "PENDING"}
    actions: dict[str, Any] = {
        "ingest": lambda: f"{client.ingest_form()['new']} new rows",
        "rooms": lambda: client.plan_rooms()["summary"],
        "pickups": lambda: client.plan_pickups()["summary"],
        "calls": lambda: f"{len(client.start_calls()['started'])} calls started",
        "panels": lambda: client.plan_panels()["summary"],
        "simulate": lambda: f"{client.simulate_judges()['submitted']} scores submitted",
        "publish": lambda: client.publish_results()["summary"],
        "certificates": lambda: client.send_certificates()["summary"],
        "report": lambda: client.build_report()["pdf"],
        "purge": lambda: client.propose_purge()["summary"],
    }
    for label, kind, key in LIFECYCLE:
        state = "done" if kind in executed else "waiting for approval" if kind in waiting else ""
        left, right = st.columns([3, 1])
        left.markdown(f"**{label}**" + (f"  ·  _{state}_" if state else ""))
        if right.button("Run", key=f"life-{key}"):
            st.info(f"{label}: {actions[key]()}")


def sidebar(client: HackPilotClient) -> None:
    st.sidebar.header("Data")
    if st.sidebar.button("Pull Google Form responses"):
        st.sidebar.success(f"{client.ingest_form()['new']} new rows")
    upload = st.sidebar.file_uploader("Upload registrations CSV", type=["csv"])
    if upload is not None and st.sidebar.button("Ingest uploaded CSV"):
        st.sidebar.success(f"{client.upload_csv(upload.getvalue())['new']} new rows")
    if st.sidebar.button("Sync team leaders to the Leaders tab"):
        result = client.sync_leaders()
        st.sidebar.success(
            f"{result['inserted']} added, {result['updated']} updated, "
            f"{len(result['skipped'])} skipped"
        )
        for conflict in result["conflicts"]:
            st.sidebar.warning(f"{conflict['team_id']}: {conflict['reason']}")


def main() -> None:
    st.set_page_config(page_title="HackPilot", layout="wide")
    st.title("HackPilot organizer dashboard")
    settings = DashboardSettings()
    client = HackPilotClient(
        settings.dashboard_api_url,
        organizer_key=settings.organizer_api_key,
        arrival_secret=settings.dashboard_arrival_secret,
    )
    try:
        sidebar(client)
        summary = client.summary()
        tabs = st.tabs(
            [
                "Overview",
                "Arrival windows",
                "Data quality",
                "Proposals",
                "Live arrivals",
                "Promotion",
                "Logistics",
                "Judging",
                "Post-event",
                "Lifecycle",
            ]
        )
        with tabs[0]:
            overview(summary)
        with tabs[1]:
            arrivals(summary)
        with tabs[2]:
            data_quality(client.report())
        with tabs[3]:
            proposals(client)
        with tabs[4]:
            live_arrivals(client)
        with tabs[5]:
            promotion(client)
        with tabs[6]:
            logistics(client)
        with tabs[7]:
            judging(client)
        with tabs[8]:
            post_event(client)
        with tabs[9]:
            lifecycle(client)
    except ApiError as exc:
        st.error(str(exc))


main()
