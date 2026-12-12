import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { calls, mockApi, status } from "@/test/api";
import { adminApi, coordinator, leader } from "@/test/fixtures";
import { renderApp } from "@/test/render";

const board = [
  leader({ row_id: "L1", name: "Asha Rao", group_name: "Byte Ninjas", expected_arrival: "2026-12-20 09:00", status: "CONFIRMED", eta: "on time" }),
  leader({ row_id: "L2", name: "Ravi K", group_name: "Null Crew", expected_arrival: "2026-12-20 07:30", status: "DELAYED", delay_minutes: 25, station: "Kacheguda" }),
  leader({ row_id: "L3", name: "Meera N", group_name: "Async Labs", expected_arrival: "2026-12-20 08:15", status: "ESCALATED", notes: "Missed the train", registered_with_bot: false, station: "Kacheguda" }),
];

const rows = () => screen.getAllByRole("row").slice(1);

test("the board lists leaders by due time with their status", async () => {
  mockApi({ ...adminApi(), "GET /status": board });
  renderApp("/arrivals");
  await screen.findAllByText("Null Crew");
  expect(rows().map((r) => within(r).getAllByRole("cell")[1]?.textContent)).toEqual([
    expect.stringContaining("Null Crew"),
    expect.stringContaining("Async Labs"),
    expect.stringContaining("Byte Ninjas"),
  ]);
  expect(screen.getByText("Delayed 25 min")).toBeInTheDocument();
  expect(screen.getAllByText("07:55").length).toBeGreaterThan(0); // 07:30 + 25 min
  expect(screen.getByText("Missed the train")).toBeInTheDocument();
  expect(screen.queryByText("on time")).not.toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: /Escalated/ }));
  expect(rows()).toHaveLength(1);
  expect(screen.getByRole("button", { name: /Escalated/ })).toHaveAttribute("aria-pressed", "true");
});

test("starting calls asks first, then reports what happened", async () => {
  mockApi({
    ...adminApi(),
    "GET /status": board,
    "POST /start-calls": { started: ["L2", "L3"], failed: [], skipped: ["L1"], skip_reasons: { L1: "already confirmed" } },
  });
  renderApp("/arrivals");
  await userEvent.click(await screen.findByRole("button", { name: "Start calls" }));
  const dialog = screen.getByRole("dialog", { name: "Start arrival calls" });
  expect(within(dialog).getByText(/2 leaders are waiting/)).toBeInTheDocument();
  await userEvent.click(within(dialog).getByRole("button", { name: "Start calls" }));
  expect(await screen.findByText("Calls: 2 started, 1 skipped.")).toBeInTheDocument();
});

test("bot invites go to Approvals", async () => {
  mockApi({
    ...adminApi(),
    "GET /status": board,
    "GET /bot-invites": [{ row_id: "L3", name: "Meera N", group_name: "Async Labs", coordinator: "Coordinator One" }],
    "POST /bot-invites": { id: "PR-9", kind: "arrival.bot_invite", title: "Bot invites", summary: "", payload: {}, status: "PENDING", created_at: "2026-12-11T10:00:00Z", decided_at: null, decided_by: "", result: "", error: "" },
  });
  renderApp("/arrivals");
  await userEvent.click(await screen.findByRole("button", { name: /Invite to bot \(1\)/ }));
  await userEvent.click(await screen.findByRole("button", { name: "Invite 1 leader" }));
  expect(await screen.findByText("Invite is waiting in Approvals.")).toBeInTheDocument();
});

test("coordinators see their station, can call, but cannot start calls", async () => {
  mockApi({
    ...adminApi(),
    "GET /auth/me": { ...coordinator, station: "Kacheguda" },
    "GET /status": board.filter((l) => l.station === "Kacheguda"),
    "POST /calls/L2": { started: ["L2"], failed: [], skipped: [], skip_reasons: {} },
    "POST /calls/L3": status(503, "Phone line busy"),
  });
  renderApp("/arrivals");
  expect(await screen.findByText(/arriving at Kacheguda/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Start calls" })).not.toBeInTheDocument();
  expect(screen.queryByRole("link", { name: /Approvals/ })).not.toBeInTheDocument();
  await userEvent.click(await screen.findByRole("button", { name: "Call Ravi K" }));
  expect(await screen.findByText("Calling Ravi K (Null Crew).")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Call Meera N" }));
  expect(await screen.findByText("Phone line busy")).toBeInTheDocument();
  await waitFor(() => expect(calls.filter((c) => c.path.startsWith("/calls/"))).toHaveLength(2));
});
