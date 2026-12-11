import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { calls, mockApi, status } from "@/test/api";
import { assignment, judge, judgingApi, panelsPlan } from "@/test/fixtures";
import { renderApp } from "@/test/render";

test("organizers see progress and missing scores; the leaderboard stays hidden until shown", async () => {
  mockApi({
    ...judgingApi(),
    "POST /judging/results/publish": { proposal_id: "PR-5", kind: "judging.publish_results", title: "Publish judging results", summary: "", status: "PENDING", result: "", error: "" },
  });
  renderApp("/judging");
  expect(await screen.findByText(/of 2 scores in/)).toBeInTheDocument();
  expect(screen.getByText("Overdue")).toBeInTheDocument();
  expect(screen.getByText("1 still to come; 1 past the team's slot.")).toBeInTheDocument();

  await userEvent.click(screen.getByRole("tab", { name: "Leaderboard" }));
  expect(screen.getByText("Results are hidden until you release them")).toBeInTheDocument();
  expect(screen.queryByText("Null Crew")).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Show leaderboard" }));
  expect(screen.getByText("Null Crew")).toBeInTheDocument();
  expect(screen.getByText("Not released, visible to you only")).toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: "Release results" }));
  expect(await screen.findByText("Publish judging results is waiting in Approvals.")).toBeInTheDocument();
});

test("without a schedule the page offers to plan panels", async () => {
  mockApi({ ...judgingApi(), "GET /judging/panels": { ...panelsPlan, approved: false, panels: [] } });
  renderApp("/judging");
  expect(await screen.findByText("No judging schedule approved yet")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Plan panels" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Release results" })).not.toBeInTheDocument();
});

const mine = {
  judge_id: "J01",
  name: "Dr. Lakshmi Bose",
  score_min: 1,
  score_max: 10,
  assignments: [assignment(), assignment({ team_id: "T2", team_name: "Null Crew", start: "2026-12-20T10:20:00+05:30", submitted: true, total: 7.5 })],
};

async function markAll(value: number) {
  for (const c of ["Innovation", "Technical depth", "Impact", "Presentation"])
    await userEvent.click(screen.getByRole("radio", { name: `${c} ${value}` }));
}

test("a signed-in judge lists their teams and scores one", async () => {
  mockApi({
    ...judgingApi(),
    "GET /auth/me": judge,
    "GET /judging/me": mine,
    "POST /judging/me/scores/T1": { team_id: "T1", total: 9 },
  });
  const { router } = renderApp("/judge");
  expect(await screen.findByText("1 of 2 still to score, in presentation order.")).toBeInTheDocument();
  expect(screen.getByText("7.50")).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: /Approvals/ })).not.toBeInTheDocument();

  await userEvent.click(screen.getByRole("link", { name: /Byte Ninjas/ }));
  const send = await screen.findByRole("button", { name: "Send score" });
  expect(send).toBeDisabled();
  await markAll(9);
  expect(screen.getByText(/Average 9.00/)).toBeInTheDocument();
  await userEvent.click(send);
  await waitFor(() => expect(router.state.location.pathname).toBe("/judge"));
  expect(calls.find((c) => c.path === "/judging/me/scores/T1")?.body).toEqual({
    criteria: { innovation: 9, technical: 9, impact: 9, presentation: 9 },
    comment: "",
  });
});

test("judges cannot open organizer pages", async () => {
  mockApi({ ...judgingApi(), "GET /auth/me": judge, "GET /judging/me": mine });
  const { router } = renderApp("/judging");
  await waitFor(() => expect(router.state.location.pathname).toBe("/judge"));
});

test("a one-time link scores without signing in", async () => {
  mockApi({
    "GET /judging/score/tok123/form": { ...assignment(), judge: "Dr. Lakshmi Bose", score_min: 1, score_max: 10 },
    "POST /judging/score/tok123/submit": { team_id: "T1", total: 6 },
  });
  renderApp("/judge/score/tok123");
  expect(await screen.findByText("Scoring as Dr. Lakshmi Bose")).toBeInTheDocument();
  await markAll(6);
  await userEvent.click(screen.getByRole("button", { name: "Send score" }));
  expect(await screen.findByText("Thank you")).toBeInTheDocument();
  expect(calls.some((c) => c.path === "/auth/me")).toBe(false);
});

test("a used link explains itself", async () => {
  mockApi({ "GET /judging/score/old/form": status(410, "This scoring link was already used. Ask an organizer to correct a score.") });
  renderApp("/judge/score/old");
  expect(await screen.findByText("This link cannot be used")).toBeInTheDocument();
  expect(screen.getByText(/already used/)).toBeInTheDocument();
});
