import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
test.use({
  channel: process.env.FIN_BROWSER || "chrome",
  viewport: { width: 1366, height: 910 },
});
test("T37 marketing acquisition, downloads and complaints", async ({
  page,
}) => {
  test.setTimeout(60000);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const email = "marketing@demo.invalid";
  const credentials = JSON.parse(
    readFileSync("../artifacts/local/demo-logins.json", "utf8"),
  );
  await page.goto("http://127.0.0.1:3000/");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(credentials[email]);
  await page.getByRole("button", { name: /Open workspace/ }).click();
  await expect(page.getByText("Visitor funnel")).toBeVisible({
    timeout: 20000,
  });
  await expect(page.locator(".numbers")).toContainText("10,000");
  await expect(page.locator(".activity .main-svg").first()).toBeVisible({
    timeout: 15000,
  });
  await page.screenshot({ path: "../artifacts/marketing.png" });
  await page.getByLabel("From", { exact: true }).fill("2026-01-01");
  await page
    .getByRole("combobox", { name: "First source" })
    .selectOption("search");
  await page.getByLabel("Full 30 days only").check();
  const apply = page.getByRole("button", { name: "Apply filters" });
  await apply.click();
  const link = page.getByText("Download summary ZIP");
  await expect(link).toHaveAttribute("href", /source=search&mature=true/);
  await expect(page.getByText(/follow-up excluded/)).toBeVisible();
  const pending = page.waitForEvent("download");
  await link.click();
  expect((await pending).suggestedFilename()).toContain("marketing.zip");
  await page.getByRole("button", { name: "Daily" }).click();
  await expect(
    page.getByRole("heading", { name: "Daily active visitors" }),
  ).toBeVisible();
  await page.getByLabel("From", { exact: true }).fill("2026-12-01");
  await apply.click();
  await expect(page.getByText(/No visitors in this cohort/)).toBeVisible();
  await page.getByRole("button", { name: "Reset" }).click();
  await page.setViewportSize({ width: 390, height: 840 });
  await expect(page.getByText("Visitor funnel")).toBeVisible();
  await page.screenshot({ path: "../artifacts/marketing-mobile.png" });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.getByRole("button", { name: "Complaints" }).click();
  await expect(page.getByText("360 synthetic complaints")).toBeVisible();
  await page.getByRole("combobox", { name: "Product" }).selectOption("Vehicle");
  await apply.click();
  await expect(page.getByText("Download complaint report")).toHaveAttribute(
    "href",
    /product=Vehicle/,
  );
  await expect(page.getByText("Approved terms")).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.getByRole("button", { name: "Sign out" }).click();
  expect(errors).toEqual([]);
});
