import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";
test.use({
  channel: process.env.FIN_BROWSER || "chrome",
  viewport: { width: 1366, height: 915 },
});
test("Manager asks for evidence, downloads a private report and manages a schedule", async ({
  page,
}) => {
  test.skip(!process.env.FIN_ADMIN_TEST_DIR, "Uses a temporary replica");
  test.setTimeout(85000);
  const credentials = JSON.parse(
    readFileSync(
      path.join(process.env.FIN_ADMIN_TEST_DIR!, "demo-logins.json"),
      "utf8",
    ),
  );
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const login = async (role: string) => {
    await page.goto(
      "http://127.0.0.1:" + process.env.FIN_ADMIN_TEST_PORT + "/",
    );
    const email = role + "@demo.invalid";
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password", { exact: true }).fill(credentials[email]);
    await page.getByRole("button", { name: /Open workspace/ }).click();
  };
  await login("manager");
  await button("Assistant").click();
  await page
    .getByLabel("Question", { exact: true })
    .fill("Pichle mahine overdue kitna tha?");
  await button("Ask assistant").click();
  await expect(page.locator(".answer")).toContainText("M08", {
    timeout: 15000,
  });
  await expect(page.locator(".answer")).toContainText("2026-11-30");
  await button("Full history").click();
  await expect(page.locator(".answer")).toContainText("M08", {
    timeout: 15000,
  });
  await expect(page.getByLabel("Analysis period")).toHaveValue("full");
  await button("Aur pichle mahine?").click();
  await expect(page.locator(".answer")).toContainText("2026-11-30", {
    timeout: 15000,
  });
  await button("New question").click();
  await expect(page.locator(".followups")).toHaveCount(0);
  await expect(page.getByLabel("Question", { exact: true })).toHaveValue("");
  await page.getByLabel("Analysis period").selectOption("custom");
  await page.getByLabel("Start date", { exact: true }).fill("2026-11-01");
  await page.getByLabel("End date", { exact: true }).fill("2026-11-30");
  await page.getByLabel("Question", { exact: true }).fill("Disbursal growth");
  await button("Ask assistant").click();
  await expect(page.locator(".answer")).toContainText("M10", {
    timeout: 15000,
  });
  await expect(page.locator(".answer")).toContainText("2026-11-01");
  await button("New question").click();
  await button("Compare loan categories").click();
  await expect(page.locator(".calc")).toHaveCount(3);
  await expect(page.locator(".reports .main-svg").first()).toBeVisible();
  await page.screenshot({ path: "../artifacts/assistant.png" });
  await button("Reports").click();
  await expect(
    page.getByRole("heading", { name: "Report center" }),
  ).toBeVisible();
  await button("Generate report").click();
  const download = page.getByText("Download PDF", { exact: true });
  await expect(download).toBeVisible({ timeout: 20000 });
  const pending = page.waitForEvent("download");
  await download.click();
  const file = await pending;
  expect(
    readFileSync(await file.path())
      .subarray(0, 4)
      .toString(),
  ).toBe("%PDF");
  await file.saveAs("../artifacts/manager-sample.pdf");
  await expect(page.getByText(/days for new files/)).toBeVisible();
  page.once("dialog", (d) => d.dismiss());
  await button("Delete file").click();
  await expect(download).toBeVisible();
  page.once("dialog", (d) => d.accept());
  await button("Delete file").click();
  await expect(
    page.getByText("Report file deleted.", { exact: true }),
  ).toBeVisible();
  await expect(download).toHaveCount(0);
  await expect(page.getByText("Deleted", { exact: true })).toBeVisible();
  await button("Create").click();
  await button("Repeat on schedule").click();
  await page
    .getByRole("combobox", { name: "Frequency" })
    .selectOption("monthly");
  await page.screenshot({ path: "../artifacts/schedule.png" });
  await button("Save schedule").click();
  await button("Pause").click();
  await expect(button("Resume")).toBeVisible();
  await button("Edit timing").click();
  await page.getByRole("combobox", { name: "Frequency" }).selectOption("daily");
  await button("Save changes").click();
  await expect(page.getByText(/Daily ·/)).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  page.once("dialog", (dialog) => dialog.accept());
  await button("Retire").click();
  await expect(page.getByText("Schedule retired.")).toBeVisible();
  await button("Assistant").click();
  await button("What was the approval rate?").click();
  await expect(page.locator(".answer")).toContainText("M03");
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await button("Sign out").click();
  await login("admin");
  await button("Administration").click();
  await button("Settings").click();
  await page.getByLabel("Enable local data assistant").uncheck();
  await button("Apply limits").click();
  await expect(page.getByRole("status")).toContainText("Limits saved");
  await button("Assistant").click();
  await expect(page.getByText("Data assistant paused")).toBeVisible();
  expect(errors).toEqual([]);
});
