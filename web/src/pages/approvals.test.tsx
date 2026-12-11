import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { calls, mockApi } from "@/test/api";
import { adminApi, proposal, settings } from "@/test/fixtures";
import { renderApp } from "@/test/render";

test("approving a proposal sends the decision and refreshes the queue", async () => {
  let decided = false;
  mockApi({
    ...adminApi(),
    "GET /proposals": () => (decided ? [proposal({ status: "EXECUTED", decided_by: "admin@example.org", result: "Emailed 70 guests" })] : [proposal()]),
    "POST /proposals/PR-1/approve": () => {
      decided = true;
      return proposal({ status: "EXECUTED" });
    },
  });
  renderApp("/approvals");
  await userEvent.click(await screen.findByRole("button", { name: "Review" }));
  expect(screen.getByRole("dialog", { name: "Room allocation" })).toBeInTheDocument();
  expect(screen.getByText("70 of 73 guests housed in 28 rooms.")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Approve" }));
  await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/proposals/PR-1/approve")).toBe(true));
  expect(await screen.findByText("Nothing waiting")).toBeInTheDocument();
});

test("rejecting asks for an optional reason and sends it", async () => {
  mockApi({ ...adminApi(), "POST /proposals/PR-1/reject": proposal({ status: "REJECTED" }) });
  renderApp("/approvals");
  await userEvent.click(await screen.findByRole("button", { name: "Review" }));
  await userEvent.click(screen.getByRole("button", { name: "Reject…" }));
  await userEvent.type(screen.getByLabelText(/Why reject/), "Hall B is closed");
  await userEvent.click(screen.getByRole("button", { name: "Reject" }));
  await waitFor(() =>
    expect(calls.find((c) => c.path === "/proposals/PR-1/reject")?.body).toMatchObject({ reason: "Hall B is closed" }),
  );
});

test("auto-approve mode is called out", async () => {
  mockApi({ ...adminApi(), "GET /settings": { ...settings, auto_approve: true }, "GET /proposals": [] });
  renderApp("/approvals");
  expect(await screen.findByText("Nothing waiting")).toBeInTheDocument();
  expect((await screen.findAllByText(/auto-approve/i)).length).toBeGreaterThan(0);
});
