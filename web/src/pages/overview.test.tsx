import { screen, within } from "@testing-library/react";
import { mockApi, status } from "@/test/api";
import { adminApi } from "@/test/fixtures";
import { renderApp } from "@/test/render";

test("overview shows each phase, what is waiting and recent activity", async () => {
  mockApi(adminApi());
  renderApp("/");
  expect(await screen.findByText("100")).toBeInTheDocument();
  expect(screen.getByText(/2 action items to fix/)).toBeInTheDocument();
  expect(screen.getByText("1/2")).toBeInTheDocument();
  expect(screen.getByText("1 delayed, 0 escalated")).toBeInTheDocument();
  const waiting = screen.getByRole("heading", { name: "Waiting for you" }).closest("section, div[class*=card]") as HTMLElement;
  expect(within(waiting ?? document.body).getByText("Room allocation")).toBeInTheDocument();
  expect(await screen.findByText("Launch post")).toBeInTheDocument();
  expect(screen.getByText("Demo data")).toBeInTheDocument();
});

test("a failing summary shows an error with a retry, not a blank page", async () => {
  mockApi({ ...adminApi(), "GET /analytics/summary": status(500, "Sheet unreachable") });
  renderApp("/");
  expect(await screen.findByText("Sheet unreachable")).toBeInTheDocument();
  expect(screen.getAllByRole("button", { name: /try again/i }).length).toBeGreaterThan(0);
});
