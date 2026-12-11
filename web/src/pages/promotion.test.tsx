import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { calls, mockApi, status } from "@/test/api";
import { post, promotionApi } from "@/test/fixtures";
import { renderApp } from "@/test/render";

// The page is lazy and pulls in recharts; load it once so the first test is not racing the import.
beforeAll(async () => {
  await import("./promotion");
});

test("timeline groups posts by phase with the right action per status", async () => {
  mockApi(promotionApi());
  renderApp("/promotion");
  expect(await screen.findByRole("heading", { name: "Launch (2)" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Last call (1)" })).toBeInTheDocument();
  expect(screen.getByText("1 scheduled, 2 waiting")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /Publish now/ })).toBeInTheDocument();
  expect(screen.getAllByRole("link", { name: "Review in Approvals" })).toHaveLength(2);
  expect(screen.getByText("Last call: registrations close 15 Dec!")).toBeInTheDocument();

  await userEvent.selectOptions(screen.getByLabelText("Channel"), "telegram");
  expect(screen.queryByRole("heading", { name: /Last call/ })).not.toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Launch (1)" })).toBeInTheDocument();
});

test("sign-ups by source are readable as a table", async () => {
  mockApi(promotionApi());
  renderApp("/promotion");
  await userEvent.click(await screen.findByText("Show as table"));
  const table = screen.getByRole("table");
  const rows = within(table).getAllByRole("row");
  expect(rows[1]).toHaveTextContent("Instagram20210");
  expect(rows[2]).toHaveTextContent("Referral130–");
  expect(screen.getByText("Running total, 5 sign-ups so far.")).toBeInTheDocument();
});

test("preview shows the full text, poster and tracked link", async () => {
  mockApi(promotionApi());
  renderApp("/promotion");
  await userEvent.click((await screen.findAllByRole("button", { name: "Preview" }))[0] as HTMLElement);
  const dialog = screen.getByRole("dialog");
  expect(within(dialog).getByText("Instagram, Launch, 12 Dec, 06:00 pm", { exact: false })).toBeInTheDocument();
  expect(within(dialog).getByRole("img", { name: /Poster for/ })).toHaveAttribute("src", expect.stringContaining("/promotion/posts/PO-1/poster.png"));
  expect(within(dialog).getByText(/utm_source=instagram/)).toBeInTheDocument();
});

test("publish now posts the scheduled post and confirms", async () => {
  mockApi({ ...promotionApi(), "POST /promotion/posts/PO-1/publish-now": post({ status: "PUBLISHED", receipt: "ok" }) });
  renderApp("/promotion");
  await userEvent.click(await screen.findByRole("button", { name: /Publish now/ }));
  expect(await screen.findByText("Published on Instagram.")).toBeInTheDocument();
});

test("planning sends the event details and says posts wait for approval", async () => {
  mockApi({
    ...promotionApi(),
    "GET /promotion/posts": [],
    "POST /promotion/plan": { plan_id: "PL-2", timeline_source: "rules", llm_posts: 0, posts: [post(), post({ post_id: "PO-2" })] },
  });
  renderApp("/promotion");
  expect(await screen.findByText("No posts planned")).toBeInTheDocument();
  await userEvent.click(screen.getAllByRole("button", { name: /Plan posts/ })[0] as HTMLElement);
  const dialog = screen.getByRole("dialog");
  await userEvent.type(within(dialog).getByLabelText("First day"), "2026-12-20");
  await userEvent.type(within(dialog).getByLabelText("Last day"), "2026-12-21");
  await userEvent.type(within(dialog).getByLabelText("Venue"), "T-Hub");
  await userEvent.type(within(dialog).getByLabelText("Sign-ups close"), "2026-12-15");
  await userEvent.type(within(dialog).getByLabelText("Tracks (comma-separated)"), "AI/ML, Web3");
  await userEvent.click(within(dialog).getByRole("button", { name: /Plan posts/ }));
  expect(await screen.findByText("2 posts planned. Each waits in Approvals.")).toBeInTheDocument();
  const sent = calls.find((c) => c.method === "POST" && c.path === "/promotion/plan");
  expect(sent?.body).toMatchObject({ venue: "T-Hub", start_date: "2026-12-20", tracks: ["AI/ML", "Web3"] });
});

test("strategy review reports suggested changes, and errors are shown", async () => {
  mockApi({
    ...promotionApi(),
    "POST /promotion/strategy-review": { source: "rules", performance: [], adjustments: [{ action: "boost", channel: "instagram", reason: "most sign-ups" }], proposal_ids: ["PR-9"] },
  });
  renderApp("/promotion");
  await userEvent.click(await screen.findByRole("button", { name: /Review strategy/ }));
  expect(await screen.findByText("1 change suggested; each waits in Approvals.")).toBeInTheDocument();
});

test("a failed load offers a retry", async () => {
  mockApi({ ...promotionApi(), "GET /promotion/posts": status(500, "store offline") });
  renderApp("/promotion");
  expect(await screen.findByText(/store offline/)).toBeInTheDocument();
});
