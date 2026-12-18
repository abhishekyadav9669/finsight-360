import { test, expect, type Page } from "@playwright/test";
import { randomBytes } from "node:crypto";
import { readFileSync } from "node:fs";
import path from "node:path";
test.use({
  channel: process.env.FIN_BROWSER || "chrome",
  viewport: { width: 1366, height: 905 },
});
test("J-05 admin, revoked session, job retry and evidence", async ({
  page,
  browser,
}) => {
  test.skip(
    !process.env.FIN_ADMIN_TEST_DIR,
    "Run python -m scripts.admin_browser_check to use the isolated database.",
  );
  test.setTimeout(95000);
  const base = "http://127.0.0.1:" + process.env.FIN_ADMIN_TEST_PORT;
  const secrets = JSON.parse(
    readFileSync(
      path.join(process.env.FIN_ADMIN_TEST_DIR!, "demo-logins.json"),
      "utf8",
    ),
  );
  const username = "test-reviewer",
    email = username + "@demo.invalid",
    password = randomBytes(18).toString("hex");
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  async function login(p: Page, who: string, secret: string) {
    await p.goto(base);
    await p.getByLabel("Email").fill(who);
    await p.getByLabel("Password", { exact: true }).fill(secret);
    await p.getByRole("button", { name: /Open workspace/ }).click();
  }
  const button = (s: string) =>
    page.getByRole("button", { name: s, exact: true });
  await login(page, "admin@demo.invalid", secrets["admin@demo.invalid"]);
  await button("Administration").click();
  await expect(page.getByText("User accounts", { exact: false })).toBeVisible();
  await expect(
    page.getByText("analyst@demo.invalid", { exact: true }),
  ).toBeVisible();
  await expect(page.getByText("Active users")).toBeVisible();
  await page.screenshot({ path: "../artifacts/admin.png" });
  await button("Create user").click();
  await page.locator('[name="alias"]').fill(username);
  await page.getByLabel("Initial password").fill(password);
  await button("Create account").click();
  const row = page.getByRole("row").filter({ hasText: email });
  await expect(row).toBeVisible({ timeout: 9000 });
  const other = await browser.newPage();
  await login(other, email, password);
  await expect(
    other.getByRole("heading", { name: "Loan portfolio" }),
  ).toBeVisible({ timeout: 18000 });
  await row.getByText("Edit").click();
  await page.getByLabel("Account active").uncheck();
  await button("Review change").click();
  await button("Confirm access change").click();
  await expect(row.getByText("Disabled")).toBeVisible();
  await other.reload();
  await expect(other.getByLabel("Password", { exact: true })).toBeVisible();
  await login(other, email, password);
  await expect(other.getByRole("alert")).toContainText("Invalid credentials");
  await other.close();
  await button("Jobs").click();
  await page.getByLabel("Job status").selectOption("failed");
  await button("Retry").click();
  await button("Confirm retry").click();
  await expect(page.getByRole("status")).toContainText("queued");
  await button("Audit").click();
  await page.getByLabel("Filter actions").fill("job.retry");
  await expect(page.getByText("job.retry", { exact: true })).toBeVisible();
  await button("Settings").click();
  await page.getByLabel("Session duration in minutes").fill("120");
  await page.getByLabel("Report retention in days").fill("7");
  await button("Apply limits").click();
  await expect(page.getByRole("status")).toContainText("Limits saved");
  await button("Sign out").click();
  await expect(page.getByLabel("Password", { exact: true })).toBeVisible();
  await login(page, "auditor@demo.invalid", secrets["auditor@demo.invalid"]);
  await expect(
    page.getByRole("heading", { name: "Audit and evidence" }),
  ).toBeVisible();
  await expect(button("Jobs")).toHaveCount(0);
  await expect(button("Users")).toHaveCount(0);
  const pending = page.waitForEvent("download");
  await page.getByText("Export CSV").click();
  const csv = readFileSync(await (await pending).path(), "utf8");
  expect(
    csv.includes("user.access") &&
      csv.includes("job.retry") &&
      !csv.includes(password),
  ).toBeTruthy();
  await button("Evidence").click();
  await expect(page.getByText("Data lineage")).toBeVisible();
  await expect(page.getByText("Service health")).toBeVisible();
  await expect(page.getByText("Database online")).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
    .toBeLessThanOrEqual(390);
  await button("Sign out").click();
  expect(errors).toEqual([]);
});
