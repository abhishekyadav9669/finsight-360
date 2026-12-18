import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";
test.use({
  channel: process.env.FIN_BROWSER || "chrome",
  viewport: { width: 1366, height: 860 },
});
test("T14 borrower groups, lender drill and manager limits", async ({
  page,
}) => {
  test.skip(!process.env.FIN_ADMIN_TEST_DIR, "Runs on the disposable replica");
  test.setTimeout(90000);
  const secrets = JSON.parse(
    readFileSync(
      path.join(process.env.FIN_ADMIN_TEST_DIR!, "demo-logins.json"),
      "utf8",
    ),
  );
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));
  await page.goto("http://127.0.0.1:" + process.env.FIN_ADMIN_TEST_PORT + "/");
  const click = async (name: string) =>
    page.getByRole("button", { name, exact: true }).click();
  const login = async (who: string) => {
    const email = who + "@demo.invalid";
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password", { exact: true }).fill(secrets[email]);
    await page.getByRole("button", { name: /Open workspace/ }).click();
    await expect(
      page.getByRole("heading", { name: "Portfolio review" }),
    ).toBeVisible({ timeout: 20000 });
  };
  await login("analyst");
  await click("Borrowers");
  const table = page.getByRole("region", { name: "Borrower comparison" });
  await expect(table).toContainText("25,000", { timeout: 15000 });
  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download borrower segments CSV" }).click();
  expect((await download).suggestedFilename()).toBe("Borrower_segments.csv");
  const group = page.getByLabel("Group by");
  await group.selectOption("debt_band");
  await expect(table).toContainText("20%");
  await group.selectOption("category");
  await table.getByRole("button", { name: "Vehicle", exact: true }).click();
  await expect(
    page.getByRole("combobox", { name: "Category", exact: true }),
  ).toHaveValue("vehicle");
  await click("Reset");
  await click("Lenders");
  const funding = page.getByRole("region", { name: "Lender comparison" });
  await expect(funding.getByRole("button")).toHaveCount(10, { timeout: 15000 });
  await expect(
    page.getByRole("region", { name: "Category matrix" }),
  ).toContainText("Vehicle");
  await funding.getByRole("button", { name: "Demo 0", exact: true }).click();
  await expect(funding.getByRole("button")).toHaveCount(1, { timeout: 15000 });
  await expect(page.getByText("1.0000", { exact: true })).toBeVisible();
  await page.setViewportSize({ width: 360, height: 800 });
  await expect(
    page.getByRole("region", { name: "Monthly funding" }),
  ).toBeVisible();
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
    .toBeLessThanOrEqual(360);
  await click("Sign out");
  await login("manager");
  await click("Borrowers");
  await expect(table).toBeVisible({ timeout: 15000 });
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
    .toBeLessThanOrEqual(360);
  await page.getByLabel("From", { exact: true }).fill("2026-12-01");
  await expect(page.getByRole("alert")).toContainText("larger cohort");
  await expect(table).toHaveCount(0);
  await click("Reset");
  await expect(table).toBeVisible({ timeout: 15000 });
  await click("Sign out");
  expect(errors).toEqual([]);
});
