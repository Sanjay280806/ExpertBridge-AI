import { type Browser, expect, type Page, test } from "@playwright/test";

// The whole Phase 1 workflow in a real browser, against the real API, database, search and worker.
// Only the AI model is simulated. Needs a freshly seeded system, which scripts/verify.py provides.

const PASSWORD = "ExpertBridge-demo-1";

async function signIn(browser: Browser, name: string): Promise<Page> {
  const context = await browser.newContext();
  const page = await context.newPage();
  await page.goto("/login");
  await page.getByLabel("Work email").fill(`${name}@demo.expertbridge.example`);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Hello,");
  return page;
}

async function ask(page: Page, question: string) {
  await page.goto("/assistant");
  await page.getByLabel("Write your question").fill(question);
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page).toHaveURL(/\/assistant\/[0-9a-f-]{36}$/);
  // "AI assistant" is the name of the fixed reply "not enough evidence".
  return page.getByRole("article", { name: /^AI (answer|assistant)$/ });
}

async function expectNoSidewaysScroll(page: Page) {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow, `${page.url()} must not scroll sideways`).toBeLessThanOrEqual(0);
}

test("the core workflow, from a document to a resolved ticket", async ({ browser }) => {
  const admin = await signIn(browser, "admin");
  const junior = await signIn(browser, "junior1");
  const mentor = await signIn(browser, "mentor1");
  const title = "Printer guide";
  const question = "How do I reset the office printer?";
  const row = admin
    .getByRole("region", { name: "Documents" })
    .getByRole("listitem")
    .filter({ hasText: title });

  await test.step("the AI does not know the subject yet", async () => {
    const answer = await ask(junior, question);
    await expect(answer).toContainText("Not enough evidence");
    await expect(answer).toContainText("the AI model was not asked");
  });

  await test.step("an admin uploads a document and watches it become ready", async () => {
    await admin.getByRole("link", { name: "Company documents", exact: true }).click();
    await admin.getByLabel("File", { exact: true }).setInputFiles({
      name: "printer.md",
      mimeType: "text/markdown",
      buffer: Buffer.from(
        "# Printer guide\n\n## Reset the office printer\n\n" +
          "To reset the office printer, hold the green button for ten seconds.\n",
      ),
    });
    await admin.getByLabel("Title (optional)").fill(title);
    await admin.getByRole("button", { name: "Upload" }).click();
    await expect(row).toContainText("Indexed, needs approval", { timeout: 60_000 });
  });

  await test.step("the document is not used before it is approved", async () => {
    const answer = await ask(junior, question);
    await expect(answer).toContainText("Not enough evidence");
  });

  await test.step("the admin approves the document", async () => {
    await admin.getByRole("button", { name: `Approve ${title}` }).click();
    await expect(row).toContainText("Used by the AI");
  });

  await test.step("the junior gets an answer and opens its source", async () => {
    const answer = await ask(junior, question);
    await expect(answer).toContainText("hold the green button for ten seconds");
    await expect(answer).toContainText("Simulated");
    await expect(answer).toContainText("AI-generated; verify important guidance.");
    await answer.getByRole("button", { name: "Show source 1" }).click();
    const panel = junior.getByRole("dialog");
    await expect(panel).toContainText(title);
    await expect(panel).toContainText("hold the green button for ten seconds");
    await junior.keyboard.press("Escape");
    await expect(panel).toBeHidden();
  });

  const ticketTitle = "Cafeteria hours";
  await test.step("a question without evidence is escalated", async () => {
    const answer = await ask(junior, "When does the cafeteria open on Sundays?");
    await expect(answer).toContainText("Not enough evidence");
    await answer.getByRole("button", { name: "Ask a senior employee" }).click();
    const dialog = junior.getByRole("dialog");
    await expect(dialog.getByRole("region", { name: "What will be shared" })).toContainText(
      "When does the cafeteria open on Sundays?",
    );
    await dialog.getByLabel("Title").fill(ticketTitle);
    await dialog.getByLabel("Priority").selectOption("high");
    await dialog.getByRole("button", { name: "Create ticket" }).click();
    await expect(junior.getByRole("heading", { level: 1 })).toHaveText(ticketTitle);
    await expect(junior.getByText(/^EB-\d{6}$/)).toBeVisible();
    await expect(junior.getByText("Waiting for a mentor")).toBeVisible();
  });
  const ticketUrl = junior.url();

  await test.step("a mentor claims the ticket and replies", async () => {
    await mentor.getByRole("link", { name: "Mentor queue", exact: true }).click();
    await mentor.getByRole("link", { name: new RegExp(ticketTitle) }).click();
    await expect(mentor.getByRole("article", { name: "AI assistant" })).toBeVisible();
    await mentor.getByRole("button", { name: "Claim this ticket" }).click();
    await mentor.getByLabel("Your reply").fill("It opens at 8 in the morning.");
    await mentor.getByRole("button", { name: "Send reply" }).click();
    await expect(mentor.getByRole("listitem").filter({ hasText: "It opens at 8" })).toBeVisible();
  });

  await test.step("the junior answers on the same ticket", async () => {
    await junior.reload();
    const reply = junior.getByRole("listitem").filter({ hasText: "It opens at 8" });
    await expect(reply).toContainText("Senior mentor");
    await junior.getByLabel("Your reply").fill("Thank you!");
    await junior.getByRole("button", { name: "Send reply" }).click();
    await expect(junior.getByRole("listitem").filter({ hasText: "Thank you!" })).toBeVisible();
  });

  await test.step("the mentor resolves it", async () => {
    await mentor.getByRole("button", { name: "Resolve ticket" }).click();
    const dialog = mentor.getByRole("dialog");
    await dialog.getByLabel("Summary of the solution").fill("The cafeteria opens at 8.");
    await dialog.getByRole("button", { name: "Resolve ticket" }).click();
    await expect(mentor.getByRole("region", { name: "Resolution" })).toBeVisible();
    await expect(mentor.getByText(/^EB-\d{6} resolved$/)).toBeVisible();
  });

  await test.step("the junior reads the resolution", async () => {
    await junior.reload();
    const resolution = junior.getByRole("region", { name: "Resolution" });
    await expect(resolution).toContainText("The cafeteria opens at 8.");
    await expect(resolution).toContainText("Meera Iyer");
    await expect(junior.getByLabel("Your reply")).toHaveCount(0);
  });

  await test.step("nobody else can open the ticket or the conversation", async () => {
    await junior.goto("/assistant");
    await junior
      .getByRole("navigation", { name: "Your conversations" })
      .getByRole("link")
      .first()
      .click();
    await expect(junior).toHaveURL(/\/assistant\/[0-9a-f-]{36}$/);
    const conversationUrl = junior.url();

    for (const name of ["junior2", "mentor2", "admin"]) {
      const other = await signIn(browser, name);
      await other.goto(ticketUrl);
      await expect(other.getByText("This ticket was not found")).toBeVisible();
      await other.goto(conversationUrl);
      await expect(other.getByText("This conversation was not found")).toBeVisible();
      await other.context().close();
    }
  });
});

test("each role gets its own pages, and signing out ends access", async ({ browser, page }) => {
  await test.step("without signing in, every page leads to the login page and back", async () => {
    await page.goto("/tickets");
    await expect(page).toHaveURL(/\/login\?next=%2Ftickets$/);
    await page.getByLabel("Work email").fill("junior3@demo.expertbridge.example");
    await page.getByLabel("Password").fill(PASSWORD);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("My tickets");
  });

  await test.step("a junior cannot open the pages of other roles", async () => {
    for (const path of ["/admin/knowledge", "/queue"]) {
      await page.goto(path);
      await expect(page.getByText("You do not have access to this page")).toBeVisible();
    }
    const refused = await page.request.get("/api/v1/knowledge/sources");
    expect(refused.status()).toBe(403);
  });

  await test.step("the reviewer manages documents, the mentor has a queue", async () => {
    const reviewer = await signIn(browser, "reviewer");
    await expect(reviewer.getByRole("heading", { name: "Company documents" })).toBeVisible();
    const mentor = await signIn(browser, "mentor2");
    await expect(mentor.getByRole("heading", { name: /^Waiting for a mentor/ })).toBeVisible();
  });

  await test.step("signing out ends access at once, also for a copied cookie", async () => {
    const cookies = await page.context().cookies();
    await page.goto("/");
    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page).toHaveURL(/\/login$/);
    const thief = await browser.newContext();
    await thief.addCookies(cookies);
    expect((await thief.request.get("/api/v1/users/me")).status()).toBe(401);
    await page.goto("/");
    await expect(page).toHaveURL(/\/login/);
  });

  await test.step("an unknown address has its own page", async () => {
    await page.goto("/nothing-here");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("This page does not exist");
  });
});

test("the status page shows every part, and an admin can test the model", async ({ browser }) => {
  const admin = await signIn(browser, "admin");
  await admin.getByRole("link", { name: "System status" }).click();
  for (const part of ["API", "Database", "Job queue", "Document worker", "Document search"]) {
    const row = admin.getByRole("listitem").filter({ has: admin.getByText(part, { exact: true }) });
    await expect(row).toContainText("Connected", { timeout: 60_000 });
  }
  await admin.getByRole("button", { name: "Send test message" }).click();
  await expect(admin.getByText(/simulated reply/)).toBeVisible();
});

test("the pages fit on a phone and work with the keyboard", async ({ browser }) => {
  const context = await browser.newContext({ viewport: { width: 360, height: 740 } });
  const page = await context.newPage();
  await page.goto("/login");
  await page.getByLabel("Work email").fill("mentor1@demo.expertbridge.example");
  await page.keyboard.press("Tab");
  await page.keyboard.type(PASSWORD);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Hello,");

  for (const path of ["/", "/assistant", "/tickets", "/queue", "/status"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expectNoSidewaysScroll(page);
  }

  await page.goto("/");
  await page.getByRole("button", { name: "Open menu" }).press("Enter");
  await page.getByRole("dialog").getByRole("link", { name: "Mentor queue" }).press("Enter");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Mentor queue");
  await expect(page.getByRole("dialog")).toBeHidden();
});

test("long texts fit on a phone and a long summary can still be saved", async ({ browser }) => {
  const junior = await signIn(browser, "junior2");
  const mentor = await signIn(browser, "mentor1");
  const admin = await signIn(browser, "admin");
  const phone = { width: 360, height: 740 };
  const longWord = "packages/authentication/".repeat(6);
  const title = "How should I name a branch for a bug fix when two teams work on the same part?";

  await test.step("an answer with a source, and a question with a long path", async () => {
    await junior.setViewportSize(phone);
    const answer = await ask(junior, "How should I name a branch for a bug fix?");
    await expect(answer.getByRole("button", { name: "Show source 1" })).toBeVisible();
    await expectNoSidewaysScroll(junior);
    await ask(junior, `What is in ${longWord}?`);
    await expectNoSidewaysScroll(junior);
    await expect(junior.getByRole("button", { name: "Ask", exact: true })).toBeInViewport();
  });

  await test.step("a ticket with a long title, on the ticket page and the home page", async () => {
    await junior.goto("/tickets");
    await junior.getByRole("button", { name: /Ask a senior employee/ }).click();
    await junior.getByLabel("Title").fill(title);
    await junior.getByLabel("What do you need help with?").fill(`The folder is ${longWord}`);
    await junior.getByRole("button", { name: "Create ticket" }).click();
    await expect(junior.getByRole("heading", { level: 1 })).toHaveText(title);
    await expectNoSidewaysScroll(junior);
    await junior.goto("/");
    await expect(junior.getByRole("link", { name: /two teams/ })).toBeVisible();
    await expectNoSidewaysScroll(junior);
  });

  await test.step("the document list", async () => {
    await admin.setViewportSize(phone);
    await admin.goto("/admin/knowledge");
    await expect(admin.getByText("Used by the AI").first()).toBeVisible();
    await expectNoSidewaysScroll(admin);
  });

  await test.step("a summary of 45 lines", async () => {
    await mentor.goto("/queue");
    await mentor.getByRole("link", { name: /two teams/ }).click();
    await mentor.getByRole("button", { name: "Claim this ticket" }).click();
    await mentor.getByRole("button", { name: "Resolve ticket" }).click();
    const dialog = mentor.getByRole("dialog");
    await dialog.getByLabel("Summary of the solution").fill("One more step\n".repeat(45));
    await dialog.getByRole("button", { name: "Resolve ticket" }).click();
    await expect(mentor.getByRole("region", { name: "Resolution" })).toBeVisible();
  });
});

test("problems are explained instead of leaving the user waiting", async ({ browser }) => {
  await test.step("a file above 10 MB reaches the API, and one above 20 MB is stopped", async () => {
    const admin = await signIn(browser, "admin");
    await admin.goto("/admin/knowledge");
    const upload = async (megabytes: number) => {
      const buffer = Buffer.alloc(megabytes * 1024 * 1024);
      const file = { name: "large.txt", mimeType: "text/plain", buffer };
      await admin.getByLabel("File", { exact: true }).setInputFiles(file);
      await admin.getByRole("button", { name: "Upload" }).click();
    };
    await upload(12);
    // The file holds no text, so the API itself refuses it.
    await expect(admin.getByRole("alert").filter({ hasText: /text/ })).toBeVisible();
    await upload(21);
    await expect(admin.getByText("Choose a file of at most 20 MB")).toBeVisible();
  });

  await test.step("without a connection, the text stays and can be sent later", async () => {
    const junior = await signIn(browser, "junior3");
    await junior.goto("/tickets");
    await junior.getByRole("button", { name: /Ask a senior employee/ }).click();
    const dialog = junior.getByRole("dialog");
    await dialog.getByLabel("Title").fill("Wi-Fi is gone");
    await dialog.getByLabel("What do you need help with?").fill("Nothing loads");
    await junior.context().setOffline(true);
    await dialog.getByRole("button", { name: "Create ticket" }).click();
    await expect(dialog.getByRole("alert")).toContainText("connection");
    await junior.context().setOffline(false);
    await dialog.getByRole("button", { name: "Create ticket" }).click();
    await expect(junior.getByRole("heading", { level: 1 })).toHaveText("Wi-Fi is gone");
  });
});

// Phase 2, Journey A: a junior gets a grounded answer with its source and rates it helpful.
test("journey A: a grounded answer with its source, rated helpful", async ({ browser }) => {
  const junior = await signIn(browser, "junior1");

  await test.step("the junior asks a question a demo document answers", async () => {
    const answer = await ask(junior, "How should I name a new branch for a bug fix?");
    await expect(answer).toContainText("Supported by company documents");
    await answer.getByRole("button", { name: "Show source 1" }).click();
    const panel = junior.getByRole("dialog");
    await expect(panel).toContainText("Git Workflow");
    await expect(panel).toContainText("fix/");
    await junior.keyboard.press("Escape");
    await expect(panel).toBeHidden();

    const helpful = answer.getByRole("button", { name: "Helpful", exact: true });
    await helpful.click();
    await expect(helpful).toHaveAttribute("aria-pressed", "true");
    // The rating is saved, not only shown.
    await junior.reload();
    await expect(
      junior
        .getByRole("article", { name: "AI answer" })
        .getByRole("button", { name: "Helpful", exact: true }),
    ).toHaveAttribute("aria-pressed", "true");
  });

  await test.step("an error code is found word for word", async () => {
    const answer = await ask(junior, "What does the error CI-E402 mean?");
    await expect(answer).toContainText("Supported by company documents");
    await answer.getByRole("button", { name: "Show source 1" }).click();
    const panel = junior.getByRole("dialog");
    await expect(panel).toContainText("CI-E402");
    await expect(panel.locator("mark").filter({ hasText: "CI-E402" }).first()).toBeVisible();
  });
});
