import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";
test.use({
  channel: process.env.FIN_BROWSER || "chrome",
  viewport: { width: 1366, height: 920 },
});
test("T24 to T26 segments, forecast, bank study and review", async ({
  page,
}) => {
  test.setTimeout(90000);
  const isolated = process.env.FIN_ADMIN_TEST_DIR;
  const secrets = JSON.parse(
    readFileSync(
      path.join(isolated || "../artifacts/local", "demo-logins.json"),
      "utf8",
    ),
  );
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const btn = (name: string) => page.getByRole("button", { name, exact: true });
  await page.goto(
    "http://127.0.0.1:" +
      (isolated ? process.env.FIN_ADMIN_TEST_PORT : "3000") +
      "/",
  );
  const login = "analyst@demo.invalid";
  await page.getByLabel("Email").fill(login);
  await page.getByLabel("Password", { exact: true }).fill(secrets[login]);
  await page.getByRole("button", { name: /Open workspace/ }).click();
  await btn("Advanced ML").click();
  await expect(page.getByText("Borrowing patterns")).toBeVisible({
    timeout: 25000,
  });
  await expect(page.locator(".numbers")).toContainText("695");
  await expect(page.locator(".ml-group")).toHaveCount(2);
  await expect(page.locator(".advanced .main-svg").first()).toBeVisible({
    timeout: 10000,
  });
  await page.screenshot({ path: "../artifacts/segments.png" });
  const pending = page.waitForEvent("download");
  await page.getByText("Download results ZIP").click();
  expect((await pending).suggestedFilename()).toContain("advanced-segments");
  await btn("Loan forecast").click();
  await expect(page.getByText("Rolling backtest")).toBeVisible();
  await expect(page.locator(".advanced table").first()).toContainText(
    "2027-02",
  );
  await page.screenshot({ path: "../artifacts/forecast.png" });
  await btn("Bank marketing").click();
  await expect(page.getByText("Held-out results")).toBeVisible();
  await expect(page.locator(".numbers")).toContainText("45,211");
  await page.setViewportSize({ width: 390, height: 850 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await btn("Anomaly review").click();
  await expect(page.locator(".ml-alert")).toHaveCount(10);
  await btn("Next").click();
  await expect(page.getByText(/Page 2 ·/)).toBeVisible();
  await btn("Previous").click();
  await expect(page.getByText(/Page 1 ·/)).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  if (isolated) {
    await page.locator(".ml-alert button").first().click();
    await page
      .getByLabel("Review reason")
      .fill("QA sample independently checked");
    await btn("Save review").click();
    await expect(page.getByText(/Review saved/)).toBeVisible();
    await page
      .getByRole("combobox", { name: "Review status" })
      .selectOption("Reviewed");
    await expect(page.locator(".ml-alert")).toHaveCount(1);
    await page.locator(".ml-alert button").first().click();
    await expect(page.getByLabel("Review reason")).toHaveValue(
      "QA sample independently checked",
    );
  }
  await btn("Sign out").click();
  expect(errors).toEqual([]);
});
