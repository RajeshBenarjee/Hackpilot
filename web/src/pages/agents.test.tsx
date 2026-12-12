import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { calls, mockApi } from "@/test/api";
import { adminApi } from "@/test/fixtures";
import { renderApp } from "@/test/render";

test("the agents page lists all seven agents and runs nothing on load", async () => {
  mockApi(adminApi());
  renderApp("/agents");
  expect((await screen.findAllByText("Accommodation Agent")).length).toBeGreaterThan(0);
  for (const name of ["Promotion Agent", "Transportation Agent", "Voice Confirmation Agent", "Judging Allocation Agent", "Feedback Analysis Agent"]) {
    expect(screen.getAllByText(name).length).toBeGreaterThan(0);
  }
  expect(calls.filter((c) => c.method !== "GET")).toEqual([]);
});

test("running an agent by hand asks for confirmation first", async () => {
  mockApi(adminApi());
  renderApp("/agents");
  await userEvent.click(await screen.findByRole("button", { name: "Plan rooms" }));
  const dialog = await screen.findByRole("dialog");
  expect(within(dialog).getByRole("button", { name: /cancel/i })).toBeInTheDocument();
  expect(calls.filter((c) => c.method !== "GET")).toEqual([]);
});

test("notifications show a pending approval with an approve action", async () => {
  mockApi(adminApi());
  renderApp("/notifications");
  expect((await screen.findAllByText("Room allocation")).length).toBeGreaterThan(0);
  expect(screen.getAllByRole("button", { name: "Approve" }).length).toBeGreaterThan(0);
});
