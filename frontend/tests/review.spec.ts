import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";
test.use({
  channel: process.env.FIN_BROWSER || "chrome",
  viewport: { width: 1366, height: 910 },
});
test("T37 synthetic research review across three roles", async ({ page }) => {
  test.skip(!process.env.FIN_ADMIN_TEST_DIR, "Requires a disposable database");
  test.setTimeout(80000);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const credentials = JSON.parse(
    readFileSync(
      path.join(process.env.FIN_ADMIN_TEST_DIR!, "demo-logins.json"),
      "utf8",
    ),
  );
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  async function login(role: string) {
    const email = role + "@demo.invalid";
    await page.goto("http://127.0.0.1:" + process.env.FIN_ADMIN_TEST_PORT);
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password", { exact: true }).fill(credentials[email]);
    await page.getByRole("button", { name: /Open workspace/ }).click();
  }
  await login("marketing");
  await button("Competitors").click();
  const compare = page.getByLabel("Compare", { exact: true });
  await compare.nth(0).check();
  await compare.nth(1).check();
  await expect(page.getByText(/Comparison unavailable/)).toBeVisible();
  await compare.nth(1).uncheck();
  await compare.nth(2).check();
  await expect(page.locator(".pair .entry")).toHaveCount(2);
  await button("Acquisition").click();
  await page.getByText(/Record a finding/).click();
  for (const label of [
    "Observed",
    "Hypothesis",
    "Limitation",
    "Recommendation",
    "Verification",
  ])
    await page.getByLabel(label, { exact: true }).fill("Demo review " + label);
  await button("Submit for review").click();
  await expect(page.getByText(/Saved for review/)).toBeVisible();
  await button("Sign out").click();
  await login("admin");
  await button("Marketing").click();
  await button("Findings").click();
  await button("Approve for managers").click();
  await expect(page.getByText("Approved", { exact: true })).toBeVisible();
  await button("Sign out").click();
  await login("manager");
  await button("Findings").click();
  await expect(page.getByText(/Demo review Hypothesis/)).toBeVisible();
  await page.getByText("Saved funnel and source").click();
  await expect(page.getByText(/DEMO-WEB.funded_pct/)).toBeVisible();
  await button("Sign out").click();
  expect(errors).toEqual([]);
});
