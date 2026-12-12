import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { calls, mockApi } from "@/test/api";
import { coordinator, logisticsApi, pickupsPlan, rooms } from "@/test/fixtures";
import { renderApp } from "@/test/render";

test("rooms by building, with the people who have no bed", async () => {
  mockApi(logisticsApi());
  renderApp("/accommodation");
  expect(await screen.findByText(/guests have a bed/)).toHaveTextContent("2 of 3 guests have a bed (4 beds in 2 rooms).");
  expect(screen.getByRole("heading", { name: "Block A" })).toBeInTheDocument();
  expect(screen.getByText("Without a bed (1)")).toBeInTheDocument();
  expect(screen.getByText("no female bed left")).toBeInTheDocument();
  await userEvent.type(screen.getByLabelText("Find a guest or room"), "asha");
  expect(screen.queryByRole("heading", { name: "Block A" })).not.toBeInTheDocument();
  expect(screen.getByText("Asha Rao")).toBeInTheDocument();
});

test("pickups per station flag teams whose delay misses the trip", async () => {
  mockApi(logisticsApi());
  renderApp("/transportation");
  await userEvent.click(await screen.findByRole("tab", { name: "Pickups" }));
  const kacheguda = screen.getByRole("heading", { name: "Kacheguda" }).closest("section") as HTMLElement;
  expect(within(kacheguda).getByText("Misses this pickup")).toBeInTheDocument();
  expect(within(kacheguda).getByText(/20 min late/)).toBeInTheDocument();
  const secunderabad = screen.getByRole("heading", { name: "Secunderabad Junction" }).closest("section") as HTMLElement;
  expect(within(secunderabad).queryByText("Misses this pickup")).not.toBeInTheDocument();
  expect(within(secunderabad).getByText("4/4 seats")).toBeInTheDocument();
});

test("re-plan history shows each change and links pending ones to Approvals", async () => {
  mockApi(logisticsApi());
  renderApp("/transportation");
  await userEvent.click(await screen.findByRole("tab", { name: /Re-plans \(1\)/ }));
  expect(screen.getByText("V5 at 07:00, Kacheguda")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Review in Approvals" })).toHaveAttribute("href", "/approvals");
});

test("planning rooms creates a proposal and says where it waits", async () => {
  mockApi({
    ...logisticsApi(),
    "GET /logistics/rooms": rooms,
    "POST /logistics/rooms/plan": { proposal_id: "PR-1", kind: "logistics.room_plan", title: "Room allocation", summary: "70 of 73 guests housed", status: "PENDING", result: "", error: "" },
  });
  renderApp("/logistics"); // the old address still lands on rooms
  expect(await screen.findByText("No room plan approved yet")).toBeInTheDocument();
  await userEvent.click(screen.getAllByRole("button", { name: "Plan rooms" })[0] as HTMLElement);
  expect(await screen.findByText("Room allocation is waiting in Approvals.")).toBeInTheDocument();
  expect(calls.some((c) => c.method === "POST" && c.path === "/logistics/rooms/plan")).toBe(true);
});

test("coordinators get only their pickups, without rooms or planning", async () => {
  mockApi({
    ...logisticsApi(),
    "GET /auth/me": { ...coordinator, station: "Kacheguda" },
    "GET /logistics/pickups": { ...pickupsPlan, trips: pickupsPlan.trips.filter((t) => t.station === "Kacheguda") },
  });
  renderApp("/logistics");
  expect(await screen.findByRole("heading", { name: "Pickups" })).toBeInTheDocument();
  expect(await screen.findByText("Byte Ninjas")).toBeInTheDocument();
  expect(screen.queryByRole("tab", { name: "Rooms" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Plan pickups" })).not.toBeInTheDocument();
  expect(calls.some((c) => c.path === "/logistics/rooms" || c.path === "/logistics/replans")).toBe(false);
});
