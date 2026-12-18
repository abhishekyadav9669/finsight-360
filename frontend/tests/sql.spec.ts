import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
test.use({
  channel: process.env.FIN_BROWSER || "chrome",
  viewport: { width: 1366, height: 910 },
});
test("Read-only preview, saved SQL, export and mobile", async ({ page }) => {
  test.setTimeout(85000);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const passwords = JSON.parse(
    readFileSync("../artifacts/local/demo-logins.json", "utf8"),
  );
  await page.goto("http://127.0.0.1:3000/");
  await page.getByLabel("Password").fill(passwords["analyst@demo.invalid"]);
  await page.getByRole("button", { name: "Open workspace" }).click();
  await page
    .getByRole("button", { name: "SQL workspace" })
    .click({ timeout: 18000 });
  const editor = page.getByLabel("SQL query");
  await expect(editor).toBeVisible({ timeout: 22000 });
  await expect(editor).toHaveValue(/SUM\(l.principal\)/);
  await page.getByRole("button", { name: "Run query" }).click();
  await expect(page.getByText(/69 rows/)).toBeVisible({ timeout: 9000 });
  await page.screenshot({ path: "../artifacts/sql.png" });
  const name = "QA " + Date.now();
  await page.getByLabel("Query name").fill(name);
  await page.getByRole("button", { name: "Save query" }).click();
  const list = page.getByLabel("Load query");
  await expect(list.locator("option", { hasText: name })).toHaveCount(1, {
    timeout: 9000,
  });
  await list.selectOption({ label: name });
  await page.getByRole("button", { name: "Remove saved query" }).click();
  await expect(list.locator("option", { hasText: name })).toHaveCount(0);
  await editor.fill("SELECT * FROM missing");
  await editor.press("Control+Enter");
  await expect(page.getByRole("alert")).toContainText("workspace", {
    timeout: 8500,
  });
  await editor.fill("SELECT COUNT(*) AS total FROM LoanFacts");
  await editor.press("Control+Enter");
  await expect(
    page.getByRole("cell", { name: "1200", exact: true }),
  ).toBeVisible({ timeout: 8500 });
  const pending = page.waitForEvent("download");
  await page.getByText("Download CSV").click();
  const dl = await pending;
  expect(dl.suggestedFilename()).toBe("FinSight_query.csv");
  expect(readFileSync(await dl.path(), "utf8")).toContain("1200");
  await page.setViewportSize({ width: 390, height: 844 });
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
    .toBeLessThanOrEqual(390);
  await page.getByText("Sign out").click();
  expect(errors).toEqual([]);
});
