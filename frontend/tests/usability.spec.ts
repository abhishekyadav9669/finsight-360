import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";

test.use({
  channel: process.env.FIN_BROWSER || "chrome",
  viewport: { width: 1440, height: 900 },
});
test("T39 keyboard navigation, responsive charts and recovery", async ({
  page,
}) => {
  test.skip(!process.env.FIN_ADMIN_TEST_DIR, "Needs the disposable replica");
  test.setTimeout(90000);
  const passwords = JSON.parse(
    readFileSync(
      path.join(process.env.FIN_ADMIN_TEST_DIR!, "demo-logins.json"),
      "utf8",
    ),
  );
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const heading = (name: string) =>
    page.getByRole("heading", { name, exact: true });
  const fits = async (width: number, name: string) => {
    await expect
      .poll(() => page.evaluate(() => document.documentElement.scrollWidth), {
        message: name + " at " + width,
      })
      .toBeLessThanOrEqual(width);
  };
  let release!: () => void;
  const pending = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route(
    "**/api/v1/analytics/loans*",
    async (route) => {
      await pending;
      await route.fulfill({
        status: 503,
        json: { detail: "Test interruption" },
      });
    },
    { times: 1 },
  );
  await page.goto("http://127.0.0.1:" + process.env.FIN_ADMIN_TEST_PORT + "/");
  const email = "analyst@demo.invalid";
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(passwords[email]);
  await page.getByRole("button", { name: /Open workspace/ }).press("Enter");
  await expect(page.getByRole("status")).toContainText(
    "Opening financial snapshot",
  );
  release();
  await expect(page.getByRole("alert")).toContainText("Test interruption");
  await button("Try again").press("Enter");
  await expect(heading("Portfolio review")).toBeVisible({ timeout: 15000 });
  const panels = [
    ["Overview", "Portfolio review"],
    ["Loans", "Application cohort"],
    ["Borrowers", "Borrower groups"],
    ["Lenders", "Funding by lender"],
    ["Repayments", "Days past due"],
    ["Explore data", "Explore data"],
    ["Credit risk", "Credit risk research"],
    ["EMI calculator", "EMI simulator"],
    ["Advanced ML", "Advanced analytics"],
    ["SQL workspace", "SQL workspace"],
    ["Imports", "Transaction review"],
  ];
  for (const width of [1440, 360]) {
    await page.setViewportSize({ width, height: 840 });
    await button("Overview").focus();
    await page.keyboard.press("Tab");
    await expect(button("Loans")).toBeFocused();
    await expect(button("Loans")).toHaveCSS("outline-style", "solid");
    for (const [name, title] of panels) {
      await button(name).press("Enter");
      await expect(button(name)).toHaveAttribute("aria-pressed", "true");
      await expect(heading(title)).toBeVisible({ timeout: 15000 });
      if (name === "Overview" || name === "Explore data") {
        const charts = page.locator("article [role=img]");
        await expect(charts.first().locator(".main-svg").first()).toBeVisible({
          timeout: 15000,
        });
        const labels = await charts.evaluateAll((nodes) =>
          nodes.map((n) => n.getAttribute("aria-label")),
        );
        expect(labels.length).toBeGreaterThan(1);
        expect(labels.every((x) => x?.trim())).toBeTruthy();
      }
      await fits(width, name);
    }
  }
  await button("Loans").press("Enter");
  await page.getByLabel("Group loans by").selectOption("source");
  const breakdown = page.getByRole("region", { name: "Loan breakdown" });
  await expect(
    breakdown.getByRole("rowheader", { name: "demo" }),
  ).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download loan breakdown CSV" }).click();
  expect((await download).suggestedFilename()).toBe("Loan_breakdown.csv");
  await button("Explore data").press("Enter");
  await page.getByLabel("From", { exact: true }).fill("2024-12-02");
  await page.getByLabel("Through", { exact: true }).fill("2024-12-02");
  await expect(page.getByText(/No matching records/)).toBeVisible({
    timeout: 15000,
  });
  await button("Reset").press("Enter");
  await expect(heading("Principal distribution")).toBeVisible({
    timeout: 15000,
  });
  await button("Sign out").press("Enter");
  expect(errors).toEqual([]);
});
