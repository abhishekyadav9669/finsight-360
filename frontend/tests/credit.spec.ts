import { test, expect, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
test.use({
  channel: process.env.FIN_BROWSER || "chrome",
  viewport: { width: 1366, height: 920 },
});
const login = async (page: Page, role: string) => {
  const email = role + "@demo.invalid";
  const passwords = JSON.parse(
    readFileSync("../artifacts/local/demo-logins.json", "utf8"),
  );
  await page.goto("http://127.0.0.1:3000/");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(passwords[email]);
  await page.getByRole("button", { name: "Open workspace" }).click();
  await expect(
    page.getByRole("heading", { name: "Loan portfolio" }),
  ).toBeVisible({ timeout: 18000 });
};
test("Risk research with approved local model and manager restrictions", async ({
  page,
}) => {
  test.setTimeout(75000);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await login(page, "risk");
  await page.getByRole("button", { name: "Credit risk" }).click();
  await expect(page.getByText("Held-out model comparison")).toBeVisible();
  await expect(page.getByText("Active simulation")).toBeVisible();
  await expect(page.locator(".js-plotly-plot")).toHaveCount(2);
  await page.screenshot({ path: "../artifacts/credit.png" });
  await page.getByRole("button", { name: "Decision tree" }).click();
  await expect(
    page.getByRole("heading", { name: /Decision tree/ }),
  ).toBeVisible();
  const pending = page.waitForEvent("download");
  await page.getByText("Download model card").click();
  expect((await pending).suggestedFilename()).toMatch(/^cc-.*\.json$/);
  await page.getByLabel("Credit limit").fill("0");
  await page.getByText("Run simulation").click();
  await expect(page.locator(".simulation")).toHaveCount(0);
  await page.getByText("Reset example").click();
  await page.getByText("Run simulation").click();
  await expect(page.locator(".simulation")).toContainText("illustrative band");
  await page.getByLabel("September status").selectOption("3");
  await expect(page.locator(".simulation")).toHaveCount(0);
  await page.getByText("Run simulation").click();
  await expect(page.locator(".simulation")).toContainText("illustrative band");
  await page.setViewportSize({ width: 390, height: 844 });
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
    .toBeLessThanOrEqual(390);
  await page.getByText("Sign out").click();
  await expect(page.getByLabel("Password")).toBeVisible();
  await login(page, "manager");
  await expect(page.getByRole("button", { name: "Credit risk" })).toHaveCount(
    0,
  );
  await expect(page.getByText("Power BI data")).toHaveCount(0);
  await page.getByText("Sign out").click();
  expect(errors).toEqual([]);
});
