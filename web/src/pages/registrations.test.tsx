import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { calls, mockApi, status } from "@/test/api";
import { quality, registrationApi, syncStatus } from "@/test/fixtures";
import { renderApp } from "@/test/render";

const ingested = { received: 3, new: 3, report: { ...quality, rejected_by_reason: {} } };

test("shows the cleaning summary and filters participants", async () => {
  mockApi(registrationApi());
  renderApp("/registrations");
  expect(await screen.findByText("sign-up rows received")).toBeInTheDocument();
  expect(screen.getByText("91%")).toBeInTheDocument();
  expect(screen.getByText("Asha Rao")).toBeInTheDocument();
  expect(screen.getByText("Phone looks wrong")).toBeInTheDocument();

  await userEvent.click(screen.getByLabelText("Only with problems"));
  expect(screen.queryByText("Asha Rao")).not.toBeInTheDocument();
  expect(screen.getByText("Ravi Kumar")).toBeInTheDocument();

  await userEvent.click(screen.getByLabelText("Only with problems"));
  await userEvent.selectOptions(screen.getByLabelText("Track"), "AI/ML");
  expect(screen.getByText("Asha Rao")).toBeInTheDocument();
  expect(screen.queryByText("Ravi Kumar")).not.toBeInTheDocument();
});

test("uploading a CSV sends the file as text/csv", async () => {
  mockApi({ ...registrationApi(), "POST /registration/upload": ingested });
  renderApp("/registrations");
  const file = new File(["name,email\nAsha,a@example.com\n"], "signups.csv", { type: "text/csv" });
  await userEvent.upload(await screen.findByLabelText("CSV file"), file);
  await waitFor(() => expect(calls.find((c) => c.path === "/registration/upload")?.body).toBe("name,email\nAsha,a@example.com\n"));
  expect(await screen.findByText(/signups.csv: 3 rows read, 3 new/)).toBeInTheDocument();
});

test("pulling sign-ups reports a closed registration", async () => {
  mockApi({ ...registrationApi(), "POST /registration/ingest-form": status(409, "Registration is closed") });
  renderApp("/registrations");
  await userEvent.click(await screen.findByRole("button", { name: "Pull new sign-ups" }));
  expect(await screen.findByText("Registration is closed")).toBeInTheDocument();
});

test("an empty event invites the first pull", async () => {
  mockApi({ ...registrationApi(), "GET /registration/participants": [], "POST /registration/ingest-form": ingested });
  renderApp("/registrations");
  expect(await screen.findByText("No sign-ups yet")).toBeInTheDocument();
});

test("team leaders are previewed, then sent to arrivals", async () => {
  mockApi({
    ...registrationApi(),
    "GET /registration/leaders/preview": {
      rows: [{ row_id: "T1", leader_name: "Asha Rao", group_name: "Byte Ninjas", phone: "+91******1028", mode: "train", station: "Secunderabad Junction", expected_arrival: "2026-12-20 09:00" }],
      skipped: [{ team_id: "T2", reason: "team has no leader" }],
    },
    "POST /registration/leaders/sync": { inserted: 1, updated: 0, unchanged: 0, writes: 1, skipped: [], conflicts: [] },
  });
  renderApp("/registrations");
  await userEvent.click(await screen.findByRole("tab", { name: /Teams/ }));
  await userEvent.click(screen.getByRole("button", { name: "Send leaders to arrivals" }));
  expect(await screen.findByText("T2: team has no leader")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Send 1 leader" }));
  expect(await screen.findByText(/1 added, 0 updated/)).toBeInTheDocument();
});

test("says when the sign-up form was last read and how often", async () => {
  mockApi(registrationApi());
  renderApp("/registrations");
  expect(await screen.findByText(/Sign-up form last read/)).toHaveTextContent("1 Dec, 09:00 am: 2 new answers. Checked every 5 minutes.");
});

test("a form that cannot be read is shown with the server's reason", async () => {
  mockApi({
    ...registrationApi(),
    "GET /registration/sync-status": { ...syncStatus, ok: false, new: 0, error: "No tab 'Form Responses 1' in the Sheet yet. Link the Google Form to this Sheet." },
  });
  renderApp("/registrations");
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("The sign-up form could not be read.");
  expect(alert).toHaveTextContent("Link the Google Form to this Sheet.");
});
