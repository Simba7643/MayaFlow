import { test, expect, type Page } from "@playwright/test";
import { deliveredLink } from "./mail";

const password = "Browser-QA-only-2026!";
async function login(page: Page, role = "owner") {
  await page.goto("/login");
  await page
    .getByLabel("Email address", { exact: true })
    .fill(`${role}@mayaflow.example.com`);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Log in", exact: true }).click();
  await expect(page).toHaveURL(/\/(workspace|portal|admin)/);
}

test("public routes, pricing toggle and contact submission", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  for (const route of [
    "/",
    "/product",
    "/product/crm",
    "/solutions/digital-agencies",
    "/pricing",
    "/about",
    "/contact",
    "/privacy",
    "/terms",
    "/updates",
  ]) {
    await page.goto(route);
    await expect(page.locator("main")).toBeVisible();
    await expect(
      page.getByText("Something interrupted this page."),
    ).toHaveCount(0);
  }
  await page.goto("/pricing");
  await page.getByRole("button", { name: /annual/i }).click();
  await expect(page.getByText(/billed annually/i).first()).toBeVisible();
  await page.goto("/contact");
  await page.getByLabel(/name/i).first().fill("Browser QA");
  await page.getByLabel(/email/i).fill("browser-contact@example.com");
  await page
    .getByLabel("How can we help?", { exact: false })
    .fill(
      "Please help with the staging acceptance workflow. This is a browser test.",
    );
  await page.getByRole("button", { name: /send message/i }).click();
  await expect(
    page.getByRole("heading", { name: "Your message is with us", exact: true }),
  ).toBeVisible();
  expect(errors).toEqual([]);
});

test("owner creates customer, project and assigned task; board persists status", async ({
  page,
}) => {
  await login(page);
  await expect(page.getByText("Demo Workspace", { exact: true })).toBeVisible();
  await page.goto("/workspace/customers");
  await page.getByRole("button", { name: "New customer", exact: true }).click();
  let dialog = page.getByRole("dialog");
  await dialog
    .getByLabel("Customer name", { exact: false })
    .fill("Browser workflow customer");
  await dialog
    .getByLabel("Email address", { exact: true })
    .fill("browser-customer@example.com");
  await dialog
    .getByRole("button", { name: "Create customer", exact: true })
    .click();
  await expect(dialog).toHaveCount(0);
  await page
    .getByPlaceholder("Search customers…")
    .fill("Browser workflow customer");
  await expect(
    page.getByRole("table").getByText("Browser workflow customer"),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("table").getByText("Browser workflow customer"),
  ).toBeVisible();

  await page.goto("/workspace/projects");
  await page.getByRole("button", { name: "New project", exact: true }).click();
  dialog = page.getByRole("dialog");
  await dialog
    .getByLabel("Project name", { exact: false })
    .fill("Browser delivery project");
  await dialog
    .getByLabel("Choose customers", { exact: true })
    .selectOption({ label: "Browser workflow customer" });
  await dialog
    .getByRole("button", { name: "Create project", exact: true })
    .click();
  await expect(dialog).toHaveCount(0);
  await page.getByRole("button", { name: "Kanban view", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Browser delivery project", exact: true }),
  ).toBeVisible();
  await page
    .getByLabel("Move Browser delivery project to status")
    .selectOption("in_progress");
  await expect(
    page.getByLabel("Move Browser delivery project to status"),
  ).toHaveValue("in_progress");
  await page
    .getByRole("button", { name: "Calendar view", exact: true })
    .click();
  await expect(page.getByLabel("Calendar month")).toBeVisible();
  await page
    .getByRole("button", { name: "Timeline view", exact: true })
    .click();
  await expect(page.getByText("No dates scheduled").first()).toBeVisible();

  await page.goto("/workspace/tasks");
  await page.getByRole("button", { name: "New task", exact: true }).click();
  dialog = page.getByRole("dialog");
  await dialog
    .getByLabel("Task title", { exact: false })
    .fill("Browser assigned task");
  await dialog
    .getByLabel("Choose projects", { exact: true })
    .selectOption({ label: "Browser delivery project" });
  await dialog
    .getByLabel("Choose members", { exact: true })
    .selectOption({ label: "Mikael Solomon" });
  await dialog
    .getByRole("button", { name: "Create task", exact: true })
    .click();
  await expect(dialog).toHaveCount(0);
  await page.getByPlaceholder("Search tasks…").fill("Browser assigned task");
  await expect(
    page.getByRole("table").getByText("Browser assigned task"),
  ).toBeVisible();
});

test("invoice issue, decimal total, payment record and PDF download", async ({
  page,
}) => {
  await login(page);
  await page.goto("/workspace/finance");
  await page
    .getByRole("button", { name: "Create invoice", exact: true })
    .click();
  let dialog = page.getByRole("dialog");
  await dialog
    .getByLabel("Choose customers", { exact: true })
    .selectOption({ label: "Aster Consulting" });
  await dialog
    .getByLabel("Invoice title", { exact: false })
    .fill("Browser decimal invoice");
  await dialog
    .getByLabel("Item 1 description", { exact: true })
    .fill("Quality assurance delivery");
  await dialog.getByLabel("Item 1 quantity", { exact: true }).fill("2");
  await dialog.getByLabel("Item 1 unit price", { exact: true }).fill("100.25");
  await dialog.getByLabel("Item 1 tax rate", { exact: true }).fill("15");
  await dialog
    .getByRole("button", { name: "Save draft invoice", exact: true })
    .click();
  await expect(dialog).toHaveCount(0);
  await page
    .getByPlaceholder("Search invoices…")
    .fill("Browser decimal invoice");
  await page
    .getByRole("table")
    .getByText("Browser decimal invoice", { exact: true })
    .click();
  dialog = page.getByRole("dialog").first();
  await expect(dialog.getByText(/230.58/).first()).toBeVisible();
  await dialog
    .getByRole("button", { name: "Issue invoice", exact: true })
    .click();
  await page
    .getByRole("dialog", { name: "Issue this invoice?" })
    .getByRole("button", { name: /confirm/i })
    .click();
  await expect(
    dialog.getByRole("button", { name: "Record received payment" }),
  ).toBeVisible();
  await dialog.getByRole("button", { name: "Record received payment" }).click();
  const payment = page.getByRole("dialog", {
    name: "Record a received payment",
  });
  await payment
    .getByLabel("Verified payment reference", { exact: false })
    .fill("BROWSER-QA-RECEIPT-001");
  await payment
    .getByRole("button", { name: "Save changes", exact: true })
    .click();
  await expect(payment).toHaveCount(0);
  await expect(dialog.getByText("Paid", { exact: true })).toBeVisible();
  const pending = page.waitForEvent("download");
  await dialog
    .getByRole("button", { name: "PDF invoice", exact: true })
    .click();
  const download = await pending;
  expect(download.suggestedFilename()).toMatch(/\.pdf$/);
});

test("all workspace modules load without runtime or unexpected API errors", async ({
  page,
}) => {
  await login(page);
  const errors: string[] = [];
  const failed: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("response", (r) => {
    if (r.url().includes("/api/v1/") && r.status() >= 400)
      failed.push(`${r.status()} ${new URL(r.url()).pathname}`);
  });
  for (const route of [
    "/workspace",
    "/workspace/customers",
    "/workspace/projects",
    "/workspace/tasks",
    "/workspace/services",
    "/workspace/services?tab=requests",
    "/workspace/employees",
    "/workspace/agents",
    "/workspace/agents?tab=referrals",
    "/workspace/agents?tab=commissions",
    "/workspace/finance",
    "/workspace/finance?tab=quotations",
    "/workspace/finance?tab=expenses",
    "/workspace/reports",
    "/workspace/documents",
    "/workspace/ai",
    "/workspace/news",
    "/workspace/notifications",
    "/workspace/settings",
    "/workspace/settings?tab=billing",
    "/workspace/settings?tab=integrations",
    "/workspace/settings?tab=automations",
    "/workspace/settings?tab=preferences",
    "/workspace/settings?tab=account",
    "/workspace/billing",
  ]) {
    await page.goto(route);
    await expect(page.locator("#workspace-content")).toBeVisible();
    await page.waitForLoadState("networkidle");
    await expect(
      page.getByText("Something interrupted this page."),
    ).toHaveCount(0);
  }
  expect(errors).toEqual([]);
  expect(failed).toEqual([]);
});

test("customer portal creates a request and cannot use internal workspace", async ({
  page,
}) => {
  await login(page, "customer");
  await expect(page).toHaveURL(/\/portal/);
  await expect(
    page.getByText("Aster brand & website", { exact: true }).first(),
  ).toBeVisible();
  await expect(
    page.getByText("Bluebird booking experience", { exact: true }),
  ).toHaveCount(0);
  await page
    .getByRole("button", { name: /request.*service|new.*request/i })
    .first()
    .click();
  const dialog = page.getByRole("dialog");
  await dialog
    .getByLabel("What do you need?", { exact: false })
    .fill("Browser customer service request");
  await dialog
    .getByRole("button", { name: /submit|save|request/i })
    .last()
    .click();
  await expect(dialog).toHaveCount(0);
  await expect(
    page.getByText("Browser customer service request", { exact: true }).first(),
  ).toBeVisible();
  await page.goto("/workspace/customers");
  await expect(page).toHaveURL(/\/portal/);
});

test("agent and admin portals load their scoped modules", async ({ page }) => {
  await login(page, "agent");
  await expect(page).toHaveURL(/\/portal/);
  await page
    .getByRole("navigation", { name: "Portal navigation" })
    .getByRole("button", { name: "My referrals", exact: true })
    .click();
  await expect(
    page.getByText("Orchid Consulting", { exact: true }).first(),
  ).toBeVisible();
  await page.context().clearCookies();
  await login(page, "admin");
  await expect(page).toHaveURL(/\/admin/);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  for (const route of [
    "/admin",
    "/admin?tab=organizations",
    "/admin?tab=users",
    "/admin?tab=subscriptions",
    "/admin?tab=transactions",
    "/admin?tab=plans",
    "/admin?tab=content",
    "/admin?tab=support",
    "/admin?tab=audit-logs",
  ]) {
    await page.goto(route);
    await page.waitForLoadState("networkidle");
    await expect(
      page.getByText("Something interrupted this page."),
    ).toHaveCount(0);
  }
  expect(errors).toEqual([]);
});

test("mobile navigation, dark theme and bounded page width", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await login(page);
  for (const route of [
    "/workspace",
    "/workspace/customers",
    "/workspace/projects",
    "/workspace/finance",
    "/workspace/settings",
  ]) {
    await page.goto(route);
    await expect(page.locator("#workspace-content")).toBeVisible();
    const dimensions = await page.evaluate(() => ({
      width: document.documentElement.clientWidth,
      scroll: document.documentElement.scrollWidth,
    }));
    expect(dimensions.scroll).toBeLessThanOrEqual(dimensions.width + 1);
  }
  await page.getByRole("button", { name: "Open menu", exact: true }).click();
  await expect(
    page
      .getByRole("navigation", { name: "Workspace navigation" })
      .getByRole("link", { name: "Customers", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("navigation", { name: "Workspace navigation" })
    .getByRole("link", { name: "Customers", exact: true })
    .click();
  await expect(page).toHaveURL(/\/workspace\/customers/);
  await page
    .getByRole("button", { name: "Switch to dark theme", exact: true })
    .click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
});

test("registration, delivered verification email and password recovery", async ({
  page,
}) => {
  const email = "browser-founder@example.com";
  const initialPassword = "Browser-founder-first-2026!";
  const nextPassword = "Browser-founder-recovered-2026!";
  await page.goto("/register");
  await page.getByLabel("Full name", { exact: true }).fill("Browser Founder");
  await page.getByLabel("Email address", { exact: true }).fill(email);
  await page
    .getByLabel("Organization name", { exact: true })
    .fill("Browser acceptance organization");
  await page.getByLabel("New password", { exact: true }).fill(initialPassword);
  await page
    .getByRole("button", { name: "Create your workspace", exact: true })
    .click();
  await expect(page).toHaveURL(/\/workspace/);
  await expect(
    page.getByText("Verify your email to secure your account.", {
      exact: true,
    }),
  ).toBeVisible();
  await page.goto(deliveredLink(email, "verify-email"));
  await page.getByRole("button", { name: "Verify email", exact: true }).click();
  await expect(
    page.getByText("Your email has been verified.", { exact: false }),
  ).toBeVisible();
  await page
    .getByRole("link", { name: "Continue to workspace", exact: true })
    .click();
  await expect(
    page.getByText("Verify your email to secure your account.", {
      exact: true,
    }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Log out", exact: true }).click();
  await page.goto("/forgot-password");
  await page.getByLabel("Email address", { exact: true }).fill(email);
  await page
    .getByRole("button", { name: "Send reset link", exact: true })
    .click();
  await expect(
    page.getByText("If this address has an account,", { exact: false }),
  ).toBeVisible();
  await page.goto(deliveredLink(email, "reset-password"));
  await page.getByLabel("New password", { exact: true }).fill(nextPassword);
  await page
    .getByRole("button", { name: "Save new password", exact: true })
    .click();
  await expect(
    page.getByText("Your password has been updated.", { exact: false }),
  ).toBeVisible();
  await page.goto("/login");
  await page.getByLabel("Email address", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill(nextPassword);
  await page.getByRole("button", { name: "Log in", exact: true }).click();
  await expect(page).toHaveURL(/\/workspace/);
  await expect(
    page
      .locator("main")
      .getByText("Browser acceptance organization", { exact: true }),
  ).toBeVisible();
});

test("team invitation is delivered, accepted and applies employee access", async ({
  page,
}) => {
  const email = "browser-invitee@example.com";
  await login(page);
  await page.goto("/workspace/employees");
  await page
    .getByRole("button", { name: "Invite someone", exact: true })
    .click();
  const invite = page.getByRole("dialog", {
    name: "Invite someone to your workspace",
  });
  await invite.getByLabel("Email address", { exact: false }).fill(email);
  await invite
    .getByRole("combobox", { name: "Role", exact: true })
    .selectOption("employee");
  await invite
    .getByRole("button", { name: "Send invitation", exact: true })
    .click();
  await expect(invite).toHaveCount(0);
  const invitation = deliveredLink(email, "accept-invitation");
  await page.getByRole("button", { name: "Log out", exact: true }).click();
  await page.goto("/register");
  await page
    .getByRole("combobox", { name: "I’m joining as", exact: true })
    .selectOption("customer");
  await page
    .getByLabel("Full name", { exact: true })
    .fill("Browser Invited Teammate");
  await page.getByLabel("Email address", { exact: true }).fill(email);
  await page
    .getByLabel("New password", { exact: true })
    .fill("Browser-invited-account-2026!");
  await page
    .getByRole("button", { name: "Create account", exact: true })
    .click();
  await expect(page).toHaveURL(/\/portal/);
  await page.goto(deliveredLink(email, "verify-email"));
  await page.getByRole("button", { name: "Verify email", exact: true }).click();
  await expect(
    page.getByText("Your email has been verified.", { exact: false }),
  ).toBeVisible();
  await page.goto(invitation);
  await page
    .getByRole("button", { name: "Accept invitation", exact: true })
    .click();
  await expect(page).toHaveURL(/\/workspace/);
  await expect(
    page
      .getByRole("navigation", { name: "Workspace navigation" })
      .getByRole("link", { name: "Tasks", exact: true }),
  ).toBeVisible();
  await expect(
    page
      .getByRole("navigation", { name: "Workspace navigation" })
      .getByRole("link", { name: "Finance", exact: true }),
  ).toHaveCount(0);
});

test("admin publishes a product update, public website displays it, then deletes it", async ({
  page,
}) => {
  await login(page, "admin");
  await page.goto("/admin?tab=content");
  await page.getByRole("button", { name: "New content", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Create platform content" });
  await dialog
    .getByLabel("Title", { exact: false })
    .fill("Browser verified product update");
  await dialog
    .getByRole("combobox", { name: "Content type", exact: true })
    .selectOption("product_update");
  await dialog
    .getByLabel("Content *", { exact: true })
    .fill(
      "This product update was published and checked through the real browser and API.",
    );
  await dialog.getByLabel("Publish to public website", { exact: true }).check();
  await dialog
    .getByRole("button", { name: "Save changes", exact: true })
    .click();
  await expect(dialog).toHaveCount(0);
  await page.goto("/updates");
  await expect(
    page.getByRole("heading", {
      name: "Browser verified product update",
      exact: true,
    }),
  ).toBeVisible();
  await page.goto("/admin?tab=content");
  const row = page
    .getByRole("row")
    .filter({ hasText: "Browser verified product update" });
  await row
    .getByRole("button", { name: "Delete content", exact: true })
    .click();
  await page
    .getByRole("dialog", { name: "Delete this content?" })
    .getByRole("button", { name: "Confirm", exact: true })
    .click();
  await expect(row).toHaveCount(0);
  await page.goto("/updates");
  await expect(
    page.getByRole("heading", {
      name: "Browser verified product update",
      exact: true,
    }),
  ).toHaveCount(0);
});

test("private document upload, download and confirmed archive", async ({
  page,
}) => {
  await login(page);
  await page.goto("/workspace/documents");
  await page
    .getByRole("button", { name: "Upload document", exact: true })
    .click();
  const dialog = page.getByRole("dialog", { name: "Upload a document" });
  await dialog.locator("input[type=file]").setInputFiles({
    name: "browser-acceptance.txt",
    mimeType: "text/plain",
    buffer: Buffer.from(
      "Private acceptance document for the browser workflow.\n",
    ),
  });
  await dialog
    .getByRole("button", { name: "Upload document", exact: true })
    .click();
  await expect(dialog).toHaveCount(0);
  await expect(
    page
      .getByRole("table")
      .getByText("browser-acceptance.txt", { exact: true }),
  ).toBeVisible();
  const pending = page.waitForEvent("download");
  await page
    .getByRole("button", {
      name: "Download browser-acceptance.txt",
      exact: true,
    })
    .click();
  const download = await pending;
  expect(download.suggestedFilename()).toBe("browser-acceptance.txt");
  await page
    .getByRole("button", {
      name: "Archive browser-acceptance.txt",
      exact: true,
    })
    .click();
  await page
    .getByRole("dialog", { name: "Archive this document?" })
    .getByRole("button", { name: "Confirm", exact: true })
    .click();
  await expect(
    page
      .getByRole("table")
      .getByText("browser-acceptance.txt", { exact: true }),
  ).toHaveCount(0);
});
