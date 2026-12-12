import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, status } from "@/test/api";
import { adminApi } from "@/test/fixtures";
import { renderApp } from "@/test/render";

const card = (title: string) => screen.getByRole("heading", { name: title }).closest("section") as HTMLElement;

test("the command center shows KPIs, agents, approvals and activity from the API", async () => {
  mockApi(adminApi());
  renderApp("/");
  expect(await screen.findByText("100")).toBeInTheDocument();
  const arrivals = await screen.findByRole("link", { name: /Arrival confirmations/ });
  expect(arrivals).toHaveTextContent("1/2");
  expect(arrivals).toHaveTextContent("1 delayed, 0 escalated");
  expect(screen.getByRole("link", { name: /Confirmed teams/ })).toHaveTextContent("1/2");
  expect(await within(card("Pending approvals")).findByText("Room allocation")).toBeInTheDocument();
  expect(await within(card("Live activity")).findByText("Launch post")).toBeInTheDocument();
  const agents = card("AI operations");
  expect(within(agents).getByText("Accommodation Agent")).toBeInTheDocument();
  expect(within(agents).getAllByText("Waiting for approval").length).toBeGreaterThan(0);
  expect(screen.getAllByText("Demo data").length).toBeGreaterThan(0);
});

test("approving from the command center asks first, in the same dialog as Approvals", async () => {
  mockApi(adminApi());
  renderApp("/");
  const pending = await screen.findByRole("heading", { name: "Pending approvals" });
  await userEvent.click(await within(pending.closest("section") as HTMLElement).findByRole("button", { name: "Approve" }));
  const dialog = await screen.findByRole("dialog", { name: "Room allocation" });
  expect(within(dialog).getByText("What changes")).toBeInTheDocument();
});

test("a failing summary shows an error with a retry, not a blank page", async () => {
  mockApi({ ...adminApi(), "GET /analytics/summary": status(500, "Sheet unreachable") });
  renderApp("/");
  expect(await screen.findByText("Sheet unreachable")).toBeInTheDocument();
  expect(screen.getAllByRole("button", { name: /try again/i }).length).toBeGreaterThan(0);
});
