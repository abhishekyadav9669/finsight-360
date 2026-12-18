import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";

test.use({ channel: process.env.FIN_BROWSER || "chrome" });

const portfolio = [
  ["Overview", "Loan portfolio"],
  ["Loans", "Loan breakdown"],
  ["Borrowers", "Borrower groups"],
  ["Lenders", "Funding by lender"],
  ["Repayments", "Days past due"],
  ["EMI calculator", "EMI simulator"],
];
const analystTools = [
  ["Advanced ML", "Advanced analytics"],
  ["SQL workspace", "SQL workspace"],
  ["Imports", "Transaction review"],
];

for (const role of [
  "admin",
  "analyst",
  "manager",
  "risk",
  "marketing",
  "auditor",
]) {
  test(`${role} navigation fits desktop and phone widths`, async ({ page }) => {
    test.skip(
      !process.env.FIN_ADMIN_TEST_DIR,
      "Requires a disposable database",
    );
    test.setTimeout(80000);
    const logins = JSON.parse(
      readFileSync(
        path.join(process.env.FIN_ADMIN_TEST_DIR!, "demo-logins.json"),
        "utf8",
      ),
    );
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    const email = role + "@demo.invalid";
    const button = (name: string) =>
      page.getByRole("button", { name, exact: true });
    const heading = (name: string) =>
      page.getByRole("heading", { name, exact: true });
    const fits = async (width: number, screen: string) => {
      await expect
        .poll(() => page.evaluate(() => document.documentElement.scrollWidth), {
          message: `${role} ${screen} at ${width}px`,
        })
        .toBeLessThanOrEqual(width);
    };
    const open = async (name: string, title: string, width: number) => {
      await button(name).click();
      await expect(heading(title)).toBeVisible();
      await fits(width, title);
    };
    const mainPanels = async (width: number) => {
      if (role === "auditor") {
        await expect(heading("Audit and evidence")).toBeVisible();
        await expect(button("Users")).toHaveCount(0);
        await open("Evidence", "Data lineage", width);
        await button("Audit").click();
        await expect(page.getByLabel("Filter actions")).toBeVisible();
        return fits(width, "Audit");
      }
      if (role === "marketing") {
        await expect(heading("Marketing analytics")).toBeVisible();
        await expect(button("Loans")).toHaveCount(0);
        await open("Acquisition", "Visitor funnel", width);
        await open("Competitors", "Observations", width);
        await open("Findings", "Research findings", width);
        await button("Complaints").click();
        await expect(heading("Approved terms")).toBeVisible();
        return fits(width, "Complaints");
      }
      const tabs = [
        ...portfolio,
        ...(role === "manager"
          ? []
          : [
              ["Explore data", "Explore data"],
              ["Credit risk", "Credit risk research"],
            ]),
        ...(role === "admin" || role === "analyst" ? analystTools : []),
      ];
      for (const [name, title] of tabs) {
        await open(name, title, width);
        if (name === "Loans" && role === "analyst") {
          const grouping = page.getByLabel("Group loans by");
          for (const [value, band] of [
            ["tenure", "Up to 12 months"],
            ["rate", "Below 10%"],
          ]) {
            await grouping.selectOption(value);
            await expect(page.getByRole("rowheader", { name: band, exact: true })).toBeVisible();
            await expect(page.getByRole("link", { name: "Download loan breakdown CSV" })).toHaveAttribute("href", new RegExp("dimension=" + value));
            await fits(width, "Loan breakdown");
          }
        }
      }
      if (role === "manager" || role === "risk")
        await expect(button("Imports")).toHaveCount(0);
      if (role === "manager")
        await open("Findings", "Approved findings", width);
      if (role === "admin" || role === "analyst") {
        await open("Marketing", "Marketing analytics", width);
        await open("Complaints", "Approved terms", width);
        await open("Portfolio", "Loan portfolio", width);
      }
      if (role === "admin") {
        await open("Administration", "Administration", width);
        await expect(
          page.getByText("User accounts", { exact: false }),
        ).toBeVisible();
        await open("Settings", "Session and upload limits", width);
        await open("Evidence", "Data lineage", width);
        await button("Jobs").click();
        await expect(page.getByLabel("Job status")).toBeVisible();
        await fits(width, "Job history");
      }
    };

    await page.goto("http://127.0.0.1:" + process.env.FIN_ADMIN_TEST_PORT);
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password", { exact: true }).fill(logins[email]);
    await page.getByRole("button", { name: /Open workspace/ }).click();
    await expect(button("Sign out")).toBeVisible();
    for (const width of [1440, 360]) {
      await page.setViewportSize({ width, height: 900 });
      await mainPanels(width);
      if (role === "risk" || role === "auditor")
        await expect(button("Assistant")).toHaveCount(0);
      else await open("Assistant", "Data assistant", width);
      if (role === "auditor") await expect(button("Reports")).toHaveCount(0);
      else await open("Reports", "Report center", width);
      await open("Account", "Change password", width);
      await open(
        "Back",
        role === "marketing"
          ? "Marketing analytics"
          : role === "auditor"
            ? "Audit and evidence"
            : "Loan portfolio",
        width,
      );
    }
    await button("Sign out").click();
    await expect(page.getByLabel("Password", { exact: true })).toBeVisible();
    expect(errors).toEqual([]);
  });
}
