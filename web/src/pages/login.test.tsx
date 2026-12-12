import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { calls, mockApi, status } from "@/test/api";
import { adminApi, admin, coordinator } from "@/test/fixtures";
import { renderApp } from "@/test/render";

test("signed-out visitors are sent to the sign-in page", async () => {
  mockApi({ "GET /auth/me": status(401, "Not signed in") });
  const { router } = renderApp("/approvals");
  expect(await screen.findByRole("heading", { name: "Sign in to HackPilot" })).toBeInTheDocument();
  expect(router.state.location.pathname).toBe("/login");
});

test("signing in as admin lands on the overview", async () => {
  mockApi({ ...adminApi(), "GET /auth/me": status(401), "POST /auth/login": admin });
  renderApp("/login");
  await userEvent.type(await screen.findByLabelText("Email"), "admin@example.org");
  await userEvent.type(screen.getByLabelText("Password"), "hackpilot");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByRole("heading", { name: /^Good (morning|afternoon|evening), Event$/ })).toBeInTheDocument();
  expect(calls.find((c) => c.path === "/auth/login")?.body).toEqual({ email: "admin@example.org", password: "hackpilot" });
});

test("a wrong password shows the server's reason", async () => {
  mockApi({ "GET /auth/me": status(401), "POST /auth/login": status(401, "Wrong email or password") });
  renderApp("/login");
  await userEvent.type(await screen.findByLabelText("Email"), "admin@example.org");
  await userEvent.type(screen.getByLabelText("Password"), "nope");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByText("Wrong email or password")).toBeInTheDocument();
});

test("coordinators cannot open admin pages", async () => {
  mockApi({ ...adminApi(), "GET /auth/me": coordinator });
  const { router } = renderApp("/approvals");
  await waitFor(() => expect(router.state.location.pathname).toBe("/arrivals"));
  expect(screen.queryByRole("link", { name: /Approvals/ })).not.toBeInTheDocument();
});
