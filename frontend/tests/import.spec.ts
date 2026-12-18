import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";

test.use({
  channel: process.env.FIN_BROWSER || "chrome",
  viewport: { width: 1440, height: 900 },
});
test("T34 analyst publishes a reviewed file and downloads its monthly totals", async ({
  page,
}) => {
  test.skip(!process.env.FIN_ADMIN_TEST_DIR, "Requires an isolated database");
  test.setTimeout(85000);
  const accounts = JSON.parse(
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
  await page.getByLabel("Email").fill("analyst@demo.invalid");
  await page
    .getByLabel("Password", { exact: true })
    .fill(accounts["analyst@demo.invalid"]);
  await page.getByRole("button", { name: /Open workspace/ }).click();
  await click("Imports");
  const raw = readFileSync("public/sample.csv", "utf8")
    .replace("X19,C0,2026-01-01,100.00", "X19,C0,2026-02-01,321.45")
    .replace("100.00,web,Z18", "100.00,<b>source-test</b>,Z18");
  await page.locator("input[type=file]").setInputFiles({
    name: "monthly.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(raw),
  });
  await click("Upload & check");
  await expect(page.getByText("Profile ready for review.")).toBeVisible({
    timeout: 20000,
  });
  const profile = page
    .getByText("Initial quality profile", { exact: true })
    .first();
  await profile.click();
  const opened = page.locator("details[open]").filter({ has: profile });
  await expect(
    opened.getByRole("columnheader", { name: "Missing %" }),
  ).toBeVisible();
  await expect(opened.getByText(/Amount in INR.*median/)).toBeVisible();
  await page.getByLabel("Read DD/MM/YYYY dates as day first").check();
  await page.getByLabel("Convert grouped amounts", { exact: false }).check();
  await page.getByRole("button", { name: "Preview cleaning" }).first().click();
  await expect(
    page.getByRole("heading", { name: /14 accepted.*6 quarantined/ }),
  ).toBeVisible();
  const quarantineDownload = page.waitForEvent("download");
  await page.getByRole("link", { name: /Download quarantined record numbers/ }).click();
  const quarantine = readFileSync(await (await quarantineDownload).path(), "utf8");
  expect(quarantine).toContain("record,rule");
  expect(quarantine).toContain("broken_ref");
  expect(quarantine).not.toContain("missing_optional");
  await click("Approve & publish");
  await expect(page.getByText(/Published reviewed transactions/)).toBeVisible({
    timeout: 15000,
  });
  await click("Explore data");
  await page
    .getByRole("combobox", { name: "Dataset" })
    .selectOption("reviewed");
  await expect(page.getByText(/14 rows.*Missing values/)).toBeVisible({
    timeout: 15000,
  });
  await expect(page.getByText("Top sources", { exact: true })).toBeVisible();
  await expect(page.locator(".source-ranks")).toContainText(
    "<b>source-test</b>",
  );
  await expect(page.locator(".source-ranks b")).toHaveCount(0);
  for (const kind of ["CSV", "XLSX"]) {
    const waiting = page.waitForEvent("download");
    await page
      .getByRole("link", { name: "Download " + kind, exact: true })
      .click();
    const data = readFileSync(await (await waiting).path());
    if (kind === "CSV") {
      const csv = data.toString();
      expect(csv).toContain("2026-01,13,1300");
      expect(csv).toContain("2026-02,1,321.45");
      expect(csv).not.toContain("customer_id");
      expect(csv.trim().split(/\r?\n/)).toHaveLength(3);
    } else expect(data.subarray(0, 2).toString()).toBe("PK");
  }
  await page.setViewportSize({ width: 360, height: 800 });
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
    .toBeLessThanOrEqual(360);
  await click("Sign out");
  expect(errors).toEqual([]);
});
