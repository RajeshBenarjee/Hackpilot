import { expect, test } from "@playwright/test";
import { API } from "../playwright.config";

test.beforeAll(async ({ request }) => {
  // Fake mode needs no key: load the synthetic sign-ups and propose a room plan.
  expect((await request.post(`${API}/registration/ingest-form`)).ok()).toBe(true);
  expect((await request.post(`${API}/logistics/rooms/plan`)).ok()).toBe(true);
});

test("sign in, approve a proposal, then watch arrivals update live", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel("Email").fill("admin@example.org");
  await page.getByLabel("Password").fill("hackpilot");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();

  await page.getByRole("link", { name: /Approvals/ }).click();
  await page.getByRole("button", { name: "Review" }).first().click();
  const dialog = page.getByRole("dialog", { name: "Room allocation" });
  await dialog.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText("Nothing waiting")).toBeVisible();
  await page.getByRole("tab", { name: /Decided/ }).click();
  await expect(page.getByRole("cell", { name: "Done" }).first()).toBeVisible();

  await page.getByRole("link", { name: /Arrivals/ }).click();
  await expect(page.getByText("Live", { exact: true })).toBeVisible(); // event stream connected
  const board = page.getByRole("table", { name: /Team leaders/ });
  await expect(board.locator("tbody tr").first()).toBeVisible();
  await expect(board.locator('tr[data-status="CONFIRMED"]')).toHaveCount(0);

  await page.getByRole("button", { name: "Start calls" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Start calls" }).click();
  await expect(page.getByText(/Calls: \d+ started/)).toBeVisible();
  // Answers arrive a couple of seconds later and reach the open page without a reload.
  await expect(board.locator('tr[data-status="CONFIRMED"]').first()).toBeVisible();
  await expect(page.getByRole("button", { name: /On time \d+/ })).toBeVisible();
});
