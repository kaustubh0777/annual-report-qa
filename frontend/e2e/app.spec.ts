import { expect, type Page, test } from "@playwright/test";

const SOURCE = {
  number: 1,
  company: "Acme",
  title: "Form 10-K, fiscal 2025",
  page: 35,
  page_label: "32",
  section: "Item 8. Financial Statements",
  kind: "table",
  text: "(In millions)\n | 2025 | 2024\nNet sales | $500 | $450\nCost of a very long labelled thing | 1 | 2",
  url: "https://example.com/a.pdf#page=35",
};
const EXAMPLE = "What were Acme’s net sales?";

async function mock(page: Page, events: object[]) {
  await page.route("**/api/info", (route) =>
    route.fulfill({
      json: {
        reports: ["Acme", "Beta", "Coca-Cola", "Delta", "Epsilon"].map((company) => ({
          id: company.toLowerCase(), company, ticker: "X", title: "Form 10-K", url: "",
        })),
        examples: [EXAMPLE],
      },
    }),
  );
  await page.route("**/api/ask", (route) =>
    route.fulfill({
      contentType: "text/event-stream",
      body: events.map((e) => `data: ${JSON.stringify(e)}\n\n`).join(""),
    }),
  );
}

const ANSWERED = [
  { type: "sources", sources: [SOURCE] },
  { type: "text", text: "Net sales were $500 million in 2025 [1]." },
  { type: "done", cited: [1], removed: 0 },
];

test("answers with a citation that opens the passage", async ({ page }, info) => {
  await mock(page, ANSWERED);
  await page.goto("/");
  await page.getByRole("button", { name: EXAMPLE }).click();
  await expect(page.getByText("Net sales were $500 million in 2025")).toBeVisible();
  await page.screenshot({ path: info.outputPath("answer.png"), fullPage: true });
  await page.getByRole("button", { name: "Open source: Acme, page 35" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("cell", { name: "$500" })).toBeVisible();
  await expect(dialog.getByText("printed as 32")).toBeVisible();
  await expect(dialog.getByRole("link")).toHaveAttribute("href", SOURCE.url);
  await page.screenshot({ path: info.outputPath("source.png") });
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
});

test("sends the company filter", async ({ page }) => {
  await mock(page, ANSWERED);
  await page.goto("/");
  await page.getByLabel("Beta").check();
  await page.getByLabel("Your question").fill("How many employees?");
  const [request] = await Promise.all([
    page.waitForRequest("**/api/ask"),
    page.getByRole("button", { name: "Ask", exact: true }).click(),
  ]);
  expect(request.postDataJSON()).toEqual({ question: "How many employees?", reports: ["beta"] });
});

test("says when nothing was found", async ({ page }) => {
  await mock(page, [{ type: "not_found", text: "Not found in these reports" }]);
  await page.goto("/");
  await page.getByRole("button", { name: EXAMPLE }).click();
  await expect(page.getByText("Not found in these reports")).toBeVisible();
});

test("labels saved answers when the daily limit is reached", async ({ page }) => {
  await mock(page, [
    { type: "unavailable", reason: "daily_limit" },
    {
      type: "saved",
      answer: { question: EXAMPLE, text: "Saved text [1].", sources: [SOURCE], saved_on: "1 Jan 2027" },
    },
  ]);
  await page.goto("/");
  await page.getByRole("button", { name: EXAMPLE }).click();
  await expect(page.getByText("reached its daily limit")).toBeVisible();
  await expect(page.getByText("saved answer from 1 Jan 2027")).toBeVisible();
  await expect(page.getByText("Saved text")).toBeVisible();
});

test("reports a connection that was cut off", async ({ page }) => {
  await mock(page, ANSWERED.slice(0, 2));
  await page.goto("/");
  await page.getByRole("button", { name: EXAMPLE }).click();
  await expect(page.getByText("Something went wrong")).toBeVisible();
});

test("never scrolls sideways", async ({ page }) => {
  await mock(page, ANSWERED);
  await page.goto("/");
  await page.getByRole("button", { name: EXAMPLE }).click();
  await expect(page.getByText("Net sales were")).toBeVisible();
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBe(0);
});
