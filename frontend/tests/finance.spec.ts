import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";

test.use({
  channel: process.env.FIN_BROWSER || "chrome",
  viewport: { width: 1366, height: 890 },
});
test("Analyst dashboard, date filters, exploratory charts and EMI", async ({
  page,
}) => {
  test.setTimeout(90000);
  page.setDefaultTimeout(9000);
  const creds = JSON.parse(
    readFileSync(path.resolve("../artifacts/local/demo-logins.json"), "utf8"),
  );
  const problems: string[] = [];
  page.on("pageerror", (e) => problems.push(e.message));
  await page.goto("http://127.0.0.1:3000");
  await page.getByLabel("Password").fill(creds["analyst@demo.invalid"]);
  await page.getByRole("button", { name: /Open workspace/ }).click();
  await expect(
    page.getByRole("heading", { name: "Loan portfolio" }),
  ).toBeVisible({ timeout: 20000 });
  await expect(page.locator(".numbers article")).toHaveCount(11);
  await expect(page.locator(".js-plotly-plot").first()).toBeVisible({
    timeout: 15000,
  });
  await page.screenshot({ path: "../artifacts/overview.png" });
  await page
    .getByRole("combobox", { name: "Category", exact: true })
    .selectOption("vehicle");
  await expect(
    page.locator('a[href*="category=vehicle"]').first(),
  ).toBeVisible();
  await page.getByRole("button", { name: "Reset" }).click();
  await page.getByRole("button", { name: "Loans", exact: true }).click();
  await expect(
    page.getByText("Application cohort", { exact: true }),
  ).toBeVisible();
  await page.getByLabel("From", { exact: true }).fill("2026-01-01");
  await expect(
    page.locator('a[href*="start=2026-01-01"]').first(),
  ).toBeVisible();
  await page
    .getByRole("combobox", { name: "Region", exact: true })
    .selectOption({ index: 1 });
  await expect(page.locator('a[href*="region="]').first()).toBeVisible();
  await page
    .getByRole("combobox", { name: "Lender", exact: true })
    .selectOption({ index: 1 });
  await expect(page.locator('a[href*="lender="]').first()).toBeVisible();
  await page.getByRole("button", { name: "Reset" }).click();
  await page.getByRole("button", { name: "Repayments" }).click();
  await expect(page.getByText("Days past due", { exact: true })).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Month-end transitions" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Explore data" }).click();
  await expect(page.getByText("Median", { exact: true })).toBeVisible();
  await page
    .getByRole("combobox", { name: "Correlation", exact: true })
    .selectOption("spearman");
  await expect(
    page.getByRole("heading", { name: "Spearman correlation" }),
  ).toBeVisible({ timeout: 15000 });
  await expect(page.locator(".js-plotly-plot")).toHaveCount(6);
  await page.getByRole("button", { name: "EMI calculator" }).click();
  await expect(
    page.getByText("₹8,884.88", { exact: true }).first(),
  ).toBeVisible();
  await page.getByRole("button", { name: "Add current" }).click();
  await page.getByLabel(/Loan amount/).fill("12000");
  await page.getByLabel(/Annual rate/).fill("0");
  await expect(
    page.getByText("₹1,000.00", { exact: true }).first(),
  ).toBeVisible();
  const pending = page.waitForEvent("download");
  await page.getByRole("button", { name: /XLSX/ }).click();
  const dl = await pending;
  expect(dl.suggestedFilename()).toBe("EMI_INR.xlsx");
  expect(await dl.failure()).toBeNull();
  await page.setViewportSize({ width: 390, height: 844 });
  await expect
    .poll(() =>
      page
        .locator(".js-plotly-plot svg.main-svg")
        .first()
        .evaluate((svg) => svg.getBoundingClientRect().width),
    )
    .toBeLessThan(360);
  await page.screenshot({ path: "../artifacts/mobile.png" });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.getByRole("button", { name: "Imports" }).click();
  await expect(
    page.getByText("Transaction review", { exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByLabel("Password")).toBeVisible();
  expect(problems).toEqual([]);
});
