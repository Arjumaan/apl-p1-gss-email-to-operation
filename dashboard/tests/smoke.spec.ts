import {
  test,
  expect,
  type APIRequestContext,
  type Page,
} from "@playwright/test";
import { mkdir } from "node:fs/promises";
import type { components } from "../src/api/schema";
import { formatDate } from "../src/dates";
type Detail = components["schemas"]["EmailDetail"];
type Draft = components["schemas"]["DraftView"];
const backend = process.env.SMOKE_API_URL || "http://localhost:8000";
const key = process.env.SMOKE_API_KEY;
const password = process.env.SMOKE_PASSWORD;
test.beforeAll(() => {
  if (!key || !password)
    throw new Error(
      "Set SMOKE_API_KEY and SMOKE_PASSWORD for the local synthetic demo. This smoke test sends one approved synthetic reply through n8n.",
    );
});
async function login(page: Page) {
  await page.goto("/login");
  await page
    .getByLabel("Email", { exact: true })
    .fill("sales.manager@gss.test");
  await page.getByLabel("Password", { exact: true }).fill(password!);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Department boards", exact: true }),
  ).toBeVisible();
}
async function create(request: APIRequestContext): Promise<{
  email: Detail;
  draft: Draft;
  headers: { Authorization: string };
}> {
  const auth = await request.post(backend + "/auth/login", {
    data: { email: "sales.manager@gss.test", password },
  });
  expect(auth.ok()).toBeTruthy();
  const signed: { token: string } = await auth.json();
  const headers = { Authorization: "Bearer " + signed.token };
  const run = Date.now() + "-" + Math.random().toString(36).slice(2, 7);
  const ingest = await request.post(backend + "/pipeline/ingest", {
    headers: { "X-API-Key": key! },
    data: {
      message_id: "<ui-smoke-" + run + "@gss.test>",
      mailbox: "sales@gss.test",
      from: "ui-smoke-customer@gss.test",
      to: ["sales@gss.test"],
      subject: "Quote smoke " + run,
      body_text:
        "Synthetic UI smoke enquiry. Please quote 1 x 20GP of machinery from Chennai to Singapore.",
      received_at: new Date().toISOString(),
    },
  });
  expect(ingest.ok()).toBeTruthy();
  const ingested: { email_id: number } = await ingest.json();
  const processed = await request.post(backend + "/pipeline/process-all", {
    headers: { "X-API-Key": key! },
    data: { email_id: ingested.email_id },
  });
  expect(processed.ok()).toBeTruthy();
  const response = await request.get(backend + "/emails/" + ingested.email_id, {
    headers,
  });
  const email: Detail = await response.json();
  expect(email.draft?.status).toBe("pending");
  return { email, draft: email.draft!, headers };
}
test("live login, task action, email drawer, edit, approve and SMTP delivery", async ({
  page,
  request,
}) => {
  const fixture = await create(request);
  await login(page);
  const card = page
    .getByTestId("task-card")
    .filter({ hasText: fixture.email.reference_no! });
  await expect(card).toBeVisible();
  await expect(card.getByText("quotation", { exact: true })).toBeVisible();
  await expect(card.getByText(/AI confidence \d+%/)).toBeVisible();
  await expect(page.getByText("Overdue", { exact: true })).toBeVisible();
  await expect(page.getByText("Refresh interval", { exact: true })).toHaveCount(
    0,
  );
  await card.getByRole("button", { name: "Start", exact: true }).click();
  await expect(
    card.getByRole("button", { name: "Start", exact: true }),
  ).toHaveCount(0);
  await card
    .getByRole("button", { name: fixture.email.task!.title!, exact: true })
    .click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await expect(
    page.getByText("AI understanding", { exact: true }),
  ).toBeVisible();
  await expect(
    page
      .getByRole("dialog")
      .getByText("ui-smoke-customer@gss.test", { exact: false }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Close details", exact: true })
    .click();
  await mkdir("artifacts", { recursive: true });
  await page
    .getByRole("heading", { name: "Department boards", exact: true })
    .scrollIntoViewIfNeeded();
  await page.screenshot({ path: "artifacts/boards.png" });
  await page.getByRole("link", { name: "Approvals", exact: true }).click();
  const approval = page
    .getByTestId("approval-card")
    .filter({ hasText: fixture.draft.subject! });
  await expect(approval).toBeVisible();
  await approval.getByRole("button", { name: "Edit", exact: true }).click();
  const edited =
    "Thank you for your synthetic enquiry. Our team is reviewing the shipment details.\n\nGSS Sales Team";
  await approval.getByLabel("Reply body", { exact: true }).fill(edited);
  await approval
    .getByRole("button", { name: "Save changes", exact: true })
    .click();
  await expect(
    approval.getByRole("button", { name: "Approve and Send", exact: true }),
  ).toBeVisible();
  await approval.scrollIntoViewIfNeeded();
  await approval.screenshot({ path: "artifacts/approvals.png" });
  await approval
    .getByRole("button", { name: "Approve and Send", exact: true })
    .click();
  await expect(
    page.getByRole("status").filter({ hasText: "Reply sent successfully." }),
  ).toBeVisible();
  await expect
    .poll(async () => {
      const response = await request.get(
        backend + "/emails/" + fixture.email.id,
        { headers: fixture.headers },
      );
      const result: Detail = await response.json();
      return result.draft?.status;
    })
    .toBe("sent");
  await page.getByRole("link", { name: "Boards", exact: true }).click();
  await card.getByRole("button", { name: "Done", exact: true }).click();
  await expect(
    card.getByRole("button", { name: "Done", exact: true }),
  ).toHaveCount(0);
  await page
    .getByRole("heading", { name: "Department boards", exact: true })
    .scrollIntoViewIfNeeded();
  await page.screenshot({ path: "artifacts/boards.png" });
  await page.getByRole("link", { name: "Manager", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Manager overview", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Overdue tasks", exact: true }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Settings", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "SLA rules", exact: true }),
  ).toBeVisible();
  await page.screenshot({ path: "artifacts/settings.png" });
});
test("502 keeps approved card visible and offers Retry send (injected transport failure)", async ({
  page,
  request,
}) => {
  const fixture = await create(request);
  let approved = false;
  let sent = false;
  await page.route("**/api/drafts?*", async (route) => {
    const response = await route.fetch();
    const drafts: Draft[] = await response.json();
    await route.fulfill({
      response,
      json: drafts.map((d) =>
        d.id === fixture.draft.id
          ? { ...d, status: sent ? "sent" : approved ? "approved" : d.status }
          : d,
      ),
    });
  });
  await page.route(
    "**/api/drafts/" + fixture.draft.id + "/approve",
    async (route) => {
      approved = true;
      await route.fulfill({
        status: 502,
        json: { detail: "Injected n8n timeout; approval saved." },
      });
    },
  );
  await page.route(
    "**/api/drafts/" + fixture.draft.id + "/retry-send",
    async (route) => {
      sent = true;
      await route.fulfill({
        status: 200,
        json: { ...fixture.draft, status: "sent" },
      });
    },
  );
  await login(page);
  await page.getByRole("link", { name: "Approvals", exact: true }).click();
  const card = page
    .getByTestId("approval-card")
    .filter({ hasText: fixture.draft.subject! });
  await card
    .getByRole("button", { name: "Approve and Send", exact: true })
    .click();
  await expect(card.getByRole("alert")).toContainText("502");
  await expect(
    card.getByRole("button", { name: "Retry send", exact: true }),
  ).toBeVisible();
  await card.getByRole("button", { name: "Retry send", exact: true }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Reply sent successfully." }),
  ).toBeVisible();
  // Only this test's transport is mocked; dispose of its unsent demo draft honestly.
  const rejected = await request.post(
    backend + "/drafts/" + fixture.draft.id + "/reject",
    { headers: fixture.headers },
  );
  expect(rejected.ok()).toBeTruthy();
  const completed = await request.patch(
    backend + "/tasks/" + fixture.email.task!.id,
    { headers: fixture.headers, data: { status: "done" } },
  );
  expect(completed.ok()).toBeTruthy();
});
test("branch display works without a login and shows all three groups", async ({
  page,
  request,
}) => {
  const auth = await request.post(backend + "/auth/login", {
    data: { email: "sales.manager@gss.test", password },
  });
  const signed: { token: string } = await auth.json();
  const issued = await request.post(backend + "/branch-screen/token", {
    headers: { Authorization: "Bearer " + signed.token },
    data: { department: "SALES" },
  });
  expect(issued.ok()).toBeTruthy();
  const token: { token: string } = await issued.json();
  await page.goto("/branch-screen?token=" + encodeURIComponent(token.token));
  await expect(page.getByRole("heading", { name: /^Urgent/ })).toBeVisible();
  await expect(page.getByRole("heading", { name: /^Pending/ })).toBeVisible();
  await expect(
    page.getByRole("heading", { name: /^Completed today/ }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Sign out", exact: true }),
  ).toHaveCount(0);
  await page.screenshot({ path: "artifacts/branch-screen.png" });
  const reference = page.locator(".branch-reference").first();
  if (await reference.count()) {
    expect(
      await reference.evaluate((element) =>
        parseFloat(getComputedStyle(element).fontSize),
      ),
    ).toBeGreaterThanOrEqual(28);
  }
});

test("absolute timestamps use Kolkata even across UTC date boundaries", () => {
  expect(formatDate("2026-12-14T02:40:00Z")).toBe("14 Dec 2026, 8:10 AM");
  expect(formatDate("2026-12-14T20:40:00Z")).toBe("15 Dec 2026, 2:10 AM");
  expect(formatDate(null)).toBe("—");
  expect(formatDate("invalid")).toBe("—");
});
