import { expect, test } from "@playwright/test";

// Runs against a deployed site: BASE_URL=https://... npm run e2e
// Each run uses a few questions from the real daily allowance.

test("answers a real question with a source that holds the figure", async ({ page }, info) => {
  await page.goto("/");
  await expect(page.getByLabel("Apple")).toBeVisible();
  await page.getByLabel("Your question").fill("What were Apple's total net sales in fiscal 2026?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByText(/478[.,]8/).first()).toBeVisible({ timeout: 45_000 });
  await page.screenshot({ path: info.outputPath("live-answer.png"), fullPage: true });
  await page.getByRole("button", { name: /Open source: Apple/ }).first().click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText(/478,834/).first()).toBeVisible();
  await expect(dialog.getByRole("link")).toHaveAttribute("href", /#page=\d+$/);
  await page.screenshot({ path: info.outputPath("live-source.png") });
});

test("refuses a question the reports cannot answer", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Your question").fill("What is the capital of France?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByText("Not found in these reports")).toBeVisible({ timeout: 45_000 });
});
