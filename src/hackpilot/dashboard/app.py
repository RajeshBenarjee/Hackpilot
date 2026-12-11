"""HackPilot organizer dashboard.

uv run python -m hackpilot                          # API (another terminal)
uv run streamlit run src/hackpilot/dashboard/app.py
"""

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


def overview(summary: dict[str, Any]) -> None:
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
    st.subheader("Rejected rows")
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
    st.bar_chart(frame["status"].value_counts())
    st.dataframe(frame)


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
            ["Overview", "Arrival windows", "Data quality", "Proposals", "Live arrivals"]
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
    except ApiError as exc:
        st.error(str(exc))


main()
