import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
test.use({
  channel: process.env.FIN_BROWSER || "chrome",
  viewport: { width: 1366, height: 890 },
});
test("J-03 manager category review and aggregate download", async ({
  page,
}) => {
  test.setTimeout(60000);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const passwords = JSON.parse(
    readFileSync("../artifacts/local/demo-logins.json", "utf8"),
  );
  await page.goto("http://127.0.0.1:3000/");
  await page.getByLabel("Email").fill("manager@demo.invalid");
  await page
    .getByLabel("Password", { exact: true })
    .fill(passwords["manager@demo.invalid"]);
  await page.getByRole("button", { name: /Open workspace/ }).click();
  await expect(
    page.getByRole("heading", { name: "Portfolio review" }),
  ).toBeVisible({ timeout: 20000 });
  await page.getByLabel("From", { exact: true }).fill("2026-01-01");
  await page
    .getByRole("combobox", { name: "Region", exact: true })
    .selectOption("West");
  await page.getByRole("button", { name: /^Vehicle / }).click();
  await expect(page.getByText("Clear category")).toBeVisible();
  await expect(
    page.getByRole("combobox", { name: "Category", exact: true }),
  ).toHaveValue("vehicle");
  await expect(
    page.getByRole("heading", { name: "Collection evidence" }),
  ).toBeVisible();
  const link = page.getByText("Summary CSV");
  await expect(link).toHaveAttribute("href", /category=vehicle/);
  const pending = page.waitForEvent("download");
  await link.click();
  const file = await pending;
  const data = readFileSync(await file.path(), "utf8");
  expect(data).toContain("2026-01-01");
  expect(data).toContain("West");
  expect(data).toContain("vehicle");
  expect(data).not.toContain("customer_id");
  expect(data.trim().split(/\r?\n/)).toHaveLength(12);
  await expect(page.getByText("Excel workbook")).toHaveCount(0);
  await expect(page.getByText("SQL workspace")).toHaveCount(0);
  await page.getByText("Reset", { exact: true }).click();
  await expect(page.getByText("Clear category")).toHaveCount(0);
  await page.getByText("Sign out").click();
  expect(errors).toEqual([]);
});
