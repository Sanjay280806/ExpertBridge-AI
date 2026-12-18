import { type Browser, expect, type Locator, type Page } from "@playwright/test";

export const PASSWORD = "ExpertBridge-demo-1";

/** News arrives by asking every 15 seconds, so it may take two rounds on a busy test machine. */
export const NEWS = { timeout: 45_000 };

export async function signIn(browser: Browser, name: string): Promise<Page> {
  const context = await browser.newContext();
  const page = await context.newPage();
  await page.goto("/login");
  await page.getByLabel("Work email").fill(`${name}@demo.expertbridge.example`);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Hello,");
  return page;
}

/** The finished answers on the page. "AI assistant" names the fixed reply "not enough evidence". */
export function answers(page: Page): Locator {
  return page.getByRole("article", { name: /^AI (answer|assistant)$/ });
}

export async function ask(page: Page, question: string): Promise<Locator> {
  await page.goto("/assistant");
  await page.getByLabel("Write your question").fill(question);
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page).toHaveURL(/\/assistant\/[0-9a-f-]{36}$/);
  const answer = answers(page);
  // Answers are streamed and checked first, which takes longer on a busy test machine.
  await expect(answer).toBeVisible({ timeout: 60_000 });
  return answer;
}

export async function expectNoSidewaysScroll(page: Page) {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow, `${page.url()} must not scroll sideways`).toBeLessThanOrEqual(0);
}

export function bell(page: Page): Locator {
  return page.getByRole("button", { name: /^Notifications/ });
}

/** The number that the bell shows now. */
export async function unread(page: Page): Promise<number> {
  const name = await bell(page).getAttribute("aria-label");
  return Number(/(\d+) unread/.exec(name ?? "")?.[1] ?? 0);
}

export async function expectBellToRise(page: Page, before: number) {
  await expect.poll(() => unread(page), NEWS).toBeGreaterThan(before);
}

/** Marks the loaded page. A reload would lose the mark, while moving inside the app keeps it. */
export async function markPage(page: Page) {
  await page.evaluate(() => document.documentElement.setAttribute("data-not-reloaded", ""));
}

export async function expectNotReloaded(page: Page) {
  await expect(page.locator("html")).toHaveAttribute("data-not-reloaded", "");
}

/** Calls the API as the person who is signed in on this page, with the same cookies. */
export async function api(
  page: Page,
  method: "GET" | "POST" | "PATCH",
  path: string,
  data?: unknown,
) {
  const cookies = await page.context().cookies();
  const token = cookies.find((cookie) => cookie.name === "eb_csrf")?.value ?? "";
  return page.request.fetch(`/api/v1${path}`, {
    method,
    data,
    headers: { "X-CSRF-Token": token },
  });
}
