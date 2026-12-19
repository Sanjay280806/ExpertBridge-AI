import { type Browser, expect, type Locator, type Page, test } from "@playwright/test";

import {
  answers,
  api,
  ask,
  bell,
  expectBellToRise,
  expectNoSidewaysScroll,
  expectNotReloaded,
  markPage,
  NEWS,
  signIn,
  unread,
} from "./helpers";

// Phase 3, Journeys B and E (IMPLEMENTATION_PLAN.md, "Verify Phase 3"), on the same seeded system
// as workflow.spec.ts. From Phase 4: the first part of Journey C, and the part of Journey E about
// approving articles. From Phase 5: Journey D.

const MENTOR = "Meera Iyer";
const COVERED = "How should I name a branch for a bug fix?";
// No demo document holds any of these words.
const UNCOVERED = "How do I calibrate the warehouse spectrometer?";

/** Sends the ticket from the open form to one mentor, and returns the ticket number. */
async function sendTicket(page: Page, title: string): Promise<string> {
  const form = page.getByRole("dialog");
  await form.getByLabel("Title").fill(title);
  const mentors = form.getByLabel("Preferred mentor (optional)");
  const id = await mentors.locator("option", { hasText: MENTOR }).getAttribute("value");
  await mentors.selectOption(id);
  await form.getByRole("button", { name: "Create ticket" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
  const number = await page.getByText(/^EB-\d{6}$/).textContent();
  expect(number).toBeTruthy();
  return number!;
}

async function write(page: Page, kind: "Reply to" | "Internal note", text: string) {
  const choice = page.getByRole("group", { name: "Write a reply or an internal note" });
  await choice.locator("label", { hasText: kind }).click();
  if (kind === "Internal note") {
    await page.getByLabel("Your internal note").fill(text);
    await page.getByRole("button", { name: "Add internal note" }).click();
  } else {
    await page.getByLabel("Your reply").fill(text);
    await page.getByRole("button", { name: "Send reply" }).click();
  }
  await expect(messageWith(page, text)).toBeVisible();
}

function messageWith(page: Page, text: string): Locator {
  return page.getByRole("listitem").filter({ hasText: text });
}

/** Opens the bell, and from there the ticket. */
async function openFromBell(page: Page, title: string) {
  await bell(page).click();
  const panel = page.getByRole("dialog", { name: "Newest notifications" });
  await panel.getByRole("link", { name: title }).click();
  await expect(panel).toBeHidden();
}

const idOf = (url: string) => url.split("/").at(-1)!;

test("journey B: from missing evidence to a reviewed answer and a resolution", async ({
  browser,
}) => {
  // Much of this journey waits for news that arrives by itself.
  test.setTimeout(360_000);
  const junior = await signIn(browser, "junior1");
  const mentor = await signIn(browser, "mentor1");

  const title = "Calibrate the spectrometer";
  const note = "Between mentors: the last calibration was skipped.";
  const reply = "Start with the green reference plate, please.";
  const answer = "The plate reads 0.7 instead of 1.0.";
  const request = "Which firmware version does the display show?";
  const details = "The display shows firmware 4.2.";
  const correction = "Calibrate it with the green reference plate, then restart it.";
  const missing = "The calibration guide is not among the company documents.";
  const summary = "Firmware 4.2 needs two calibration runs. The second one succeeds.";

  let number = "";
  let original: unknown;
  let conversation = "";
  const readAnswers = async () => {
    const response = await api(junior, "GET", `/conversations/${conversation}/messages`);
    expect(response.status()).toBe(200);
    const { items } = await response.json();
    return items
      .filter((item: { sender_type: string }) => item.sender_type === "assistant")
      .map(({ id, content, sources, evidence_status }: Record<string, unknown>) => ({
        id,
        content,
        sources,
        evidence_status,
      }));
  };

  await test.step("the AI says when the documents hold too little", async () => {
    await expect(await ask(junior, COVERED)).toContainText("Supported by company documents");
    await junior.getByLabel("Write your question").fill(UNCOVERED);
    await junior.getByRole("button", { name: "Ask", exact: true }).click();
    await expect(answers(junior)).toHaveCount(2, { timeout: 60_000 });
    await expect(answers(junior).last()).toContainText("Not enough evidence");
    conversation = idOf(junior.url());
    original = await readAnswers();
  });

  await test.step("the junior chooses what to share, and sends it to a mentor", async () => {
    const before = await unread(mentor);
    await markPage(mentor);
    await answers(junior).last().getByRole("button", { name: "Ask a senior employee" }).click();
    const form = junior.getByRole("dialog");
    const preview = form.getByRole("region", { name: "What will be shared" });
    const other = form.getByRole("checkbox", { name: `Your question: ${COVERED}` });
    await expect(preview).toContainText(UNCOVERED);
    await expect(preview).not.toContainText(COVERED);
    await other.check();
    await expect(preview).toContainText(COVERED);
    await other.uncheck();
    await expect(preview).not.toContainText(COVERED);
    number = await sendTicket(junior, title);

    await expectBellToRise(mentor, before);
    await expectNotReloaded(mentor);
  });

  await test.step("the mentor opens the ticket from the bell and accepts it", async () => {
    await openFromBell(mentor, `Ticket ${number} was assigned to you`);
    await expect(mentor.getByRole("heading", { level: 1 })).toHaveText(title);
    await expect(answers(mentor)).toHaveCount(1);
    await expect(mentor.getByText(COVERED)).toHaveCount(0);
    await expect(mentor.getByRole("link", { name: "Open the original conversation" })).toHaveCount(
      0,
    );
    const before = await unread(junior);
    await markPage(junior);
    await mentor.getByRole("button", { name: "Accept ticket" }).click();
    await expect(mentor.getByLabel("Your reply")).toBeVisible();
    await expectBellToRise(junior, before);
  });

  await test.step("the junior sees the reply, and no sign of the internal note", async () => {
    const before = await unread(junior);
    await write(mentor, "Internal note", note);
    await expect(messageWith(mentor, note)).toContainText("not visible to Arun Kumar");
    const count = await api(junior, "GET", "/notifications/unread-count");
    expect((await count.json()).unread, "a note notifies nobody").toBe(before);

    await write(mentor, "Reply to", reply);
    await expectBellToRise(junior, before);
    await expect(messageWith(junior, reply)).toContainText("Senior mentor", NEWS);
    await expect(junior.getByRole("heading", { name: "Replies", exact: true })).toBeVisible();
    await expect(junior.getByText(note)).toHaveCount(0);
    await expect(junior.getByText(/internal note/i)).toHaveCount(0);
    await expectNotReloaded(junior);

    await junior.getByLabel("Your reply").fill(answer);
    await junior.getByRole("button", { name: "Send reply" }).click();
    await expect(messageWith(junior, answer)).toBeVisible();
    await expect(messageWith(mentor, answer)).toBeVisible(NEWS);
  });

  await test.step("the mentor asks for information, and the answer brings it back", async () => {
    const waiting = junior.getByRole("status").filter({ hasText: "needs more information" });
    await mentor.getByRole("button", { name: "Ask for information" }).click();
    const form = mentor.getByRole("dialog");
    await form.getByLabel("What do you need to know?").fill(request);
    await form.getByRole("button", { name: "Send question" }).click();
    await expect(
      mentor.getByRole("status").filter({ hasText: "Waiting for Arun Kumar" }),
    ).toBeVisible();

    await expect(waiting).toBeVisible(NEWS);
    await expect(messageWith(junior, request)).toBeVisible(NEWS);
    await junior.getByLabel("Your reply").fill(details);
    await junior.getByRole("button", { name: "Send reply" }).click();
    await expect(waiting).toBeHidden();
    await expect(messageWith(mentor, details)).toBeVisible(NEWS);
    // Only a ticket in progress offers this, so it is back with the mentor.
    await expect(mentor.getByRole("button", { name: "Ask for information" })).toBeVisible(NEWS);
  });

  await test.step("the mentor reviews the AI answer as partially correct", async () => {
    const panel = mentor.getByRole("region", { name: "Review the AI answer" });
    await panel.getByRole("button", { name: "Start review" }).click();
    await panel.getByRole("radio", { name: "Partially correct" }).check();
    await panel.getByLabel("Corrected answer").fill(correction);
    await panel.getByLabel("What was missing or wrong").fill(missing);
    await panel.getByRole("button", { name: "Save review" }).click();
    const review = mentor.getByRole("region", { name: "Human review" });
    await expect(review).toContainText("Partially correct");
    await expect(review).toContainText(correction);
  });

  await test.step("the mentor resolves the ticket, and the junior hears of it", async () => {
    const before = await unread(junior);
    await mentor.getByRole("button", { name: "Resolve ticket" }).click();
    const form = mentor.getByRole("dialog");
    await form.getByLabel("Summary of the solution").fill(summary);
    await form.getByRole("button", { name: "Resolve ticket" }).click();
    await expect(mentor.getByRole("region", { name: "Resolution" })).toBeVisible();

    await expectBellToRise(junior, before);
    const resolution = junior.getByRole("region", { name: "Resolution" });
    await expect(resolution).toContainText(summary, NEWS);
    await expect(resolution).toContainText(MENTOR);
    await openFromBell(junior, `Ticket ${number} was resolved`);
    await expect(resolution).toBeVisible();
    await expect(junior.getByRole("region", { name: "Human review" })).toContainText(correction);
  });

  await test.step("the original chat shows the resolution and the correction", async () => {
    await junior.getByRole("link", { name: "Open the original conversation" }).click();
    await expect(junior).toHaveURL(new RegExp(`/assistant/${conversation}$`));
    const resolution = junior.getByRole("article", { name: "Answer from a senior employee" });
    await expect(resolution).toContainText(summary, NEWS);
    await expect(resolution).toContainText(MENTOR);
    await expect(resolution).toContainText("not by the AI");

    // Exactly one review, right under the answer it is about.
    await expect(junior.getByRole("region", { name: "Human review" })).toHaveCount(1);
    const reviewed = junior
      .locator("div")
      .filter({ has: junior.getByRole("article", { name: "AI assistant" }) })
      .filter({ has: junior.getByRole("region", { name: "Human review" }) })
      .last();
    await expect(reviewed).toContainText("Not enough evidence");
    await expect(reviewed).toContainText("Human-corrected");
    await expect(reviewed).toContainText(correction);
    await expect(reviewed).toContainText(missing);
    await expect(reviewed).not.toContainText(COVERED);

    await expect(junior.getByText(note)).toHaveCount(0);
    await expectNotReloaded(junior);
    expect(await readAnswers(), "the AI answers stay as they were").toEqual(original);
  });
});

test("journey E: other people cannot open a conversation, a ticket or a note", async ({
  browser,
}) => {
  test.setTimeout(180_000);
  const owner = await signIn(browser, "junior1");
  const other = await signIn(browser, "junior2");
  const mentor = await signIn(browser, "mentor1");
  const note = "Private between mentors: check the maintenance contract.";
  const reply = "I will look at it this afternoon.";

  const evidence = await ask(owner, UNCOVERED);
  const conversationUrl = owner.url();
  const conversation = `/conversations/${idOf(conversationUrl)}`;
  let ticketUrl = "";
  let ticket = "";
  let onTicket: string[] = [];
  const ofConversation = [conversation, `${conversation}/messages`];

  await test.step("a ticket with a file, a reply and an internal note", async () => {
    await evidence.getByRole("button", { name: "Ask a senior employee" }).click();
    await owner
      .getByRole("dialog")
      .getByLabel("Files (optional)")
      .setInputFiles({
        name: "readings.txt",
        mimeType: "text/plain",
        buffer: Buffer.from("Reading one: 0.7\n"),
      });
    await sendTicket(owner, "Spectrometer readings");
    ticketUrl = owner.url();
    ticket = `/tickets/${idOf(ticketUrl)}`;

    await mentor.goto(ticketUrl);
    await mentor.getByRole("button", { name: "Accept ticket" }).click();
    await write(mentor, "Internal note", note);
    await write(mentor, "Reply to", reply);

    const files = await (await api(owner, "GET", `${ticket}/attachments`)).json();
    expect(files).toHaveLength(1);
    onTicket = [
      ticket,
      `${ticket}/messages`,
      `${ticket}/events`,
      `${ticket}/attachments`,
      `${ticket}/attachments/${files[0].id}`,
    ];
  });

  await test.step("a second junior gets nothing, by address or through the API", async () => {
    await other.goto(conversationUrl);
    await expect(other.getByText("This conversation was not found")).toBeVisible();
    await other.goto(ticketUrl);
    await expect(other.getByText("This ticket was not found")).toBeVisible();
    for (const path of [...ofConversation, ...onTicket]) {
      // The owner gets it, so a 404 for the other person is a refusal and not a wrong address.
      expect((await api(owner, "GET", path)).status(), `owner ${path}`).toBe(200);
      expect((await api(other, "GET", path)).status(), `other junior ${path}`).toBe(404);
    }
    const body = { body: "Let me in" };
    expect((await api(other, "POST", `${ticket}/messages`, body)).status()).toBe(404);
  });

  await test.step("the junior who asked gets no note from the API, and cannot write one", async () => {
    const messages = await api(owner, "GET", `${ticket}/messages`);
    const page = await messages.json();
    expect(page.total).toBe(1);
    expect(page.items.map((item: { body: string }) => item.body)).toEqual([reply]);
    for (const path of [...onTicket.slice(0, 4), `${conversation}/messages`, "/notifications"]) {
      const text = await (await api(owner, "GET", path)).text();
      expect(text, path).not.toContain(note);
      expect(text, path).not.toContain('"internal"');
    }

    const refused = await api(owner, "POST", `${ticket}/internal-notes`, { body: "Mine" });
    expect(refused.status()).toBe(403);
    // Refused because of who they are: the same request as a reply is accepted.
    expect((await refused.json()).error.code).toBe("PERMISSION_DENIED");
    const accepted = await api(owner, "POST", `${ticket}/messages`, { body: "Thank you" });
    expect(accepted.status()).toBe(201);
  });

  await test.step("the mentor works on the ticket but never gets the conversation", async () => {
    const seen = await api(mentor, "GET", ticket);
    expect(seen.status()).toBe(200);
    expect(await seen.text()).not.toContain(idOf(conversationUrl));
    for (const path of ofConversation) {
      expect((await api(mentor, "GET", path)).status(), `mentor ${path}`).toBe(404);
    }
    await mentor.goto(conversationUrl);
    await expect(mentor.getByText("This conversation was not found")).toBeVisible();
  });
});

// Journey D needs a skill that the junior has not mastered yet. Security basics has no demo
// module, so the test adds this fictional one once, as an administrator, if it is missing.
const SECRETS = "Keeping secrets out of code";
const SECRET_QUIZ = [
  {
    question: "Where does a database password belong?",
    options: ["In the code", "In the secret store"],
    correct_option: 1,
    explanation: "Code is copied and shared; the secret store is not.",
  },
  {
    question: "You pushed a key by mistake. What comes first?",
    options: ["Rotate the key", "Delete the commit"],
    correct_option: 0,
    explanation: "The key stays in history and copies, so it must stop working.",
  },
];

async function secretsModule(browser: Browser): Promise<void> {
  const admin = await signIn(browser, "admin");
  const all = await (await api(admin, "GET", "/learning/manage/modules")).json();
  if (all.some((module: { title: string }) => module.title === SECRETS)) {
    await admin.context().close();
    return;
  }
  const skills: { id: string; name: string }[] = await (await api(admin, "GET", "/skills")).json();
  const skill = skills.find((item) => item.name === "Security basics")!;
  const made = await api(admin, "POST", "/learning/modules", {
    title: SECRETS,
    description: "Passwords and keys belong in the secret store.",
    skill_id: skill.id,
    difficulty: "beginner",
    estimated_minutes: 10,
  });
  expect(made.status()).toBe(201);
  const { id } = await made.json();
  for (const title of ["What counts as a secret", "When a secret leaks"]) {
    const lesson = await api(admin, "POST", `/learning/modules/${id}/lessons`, {
      title,
      content_markdown: `${title}: passwords, tokens and keys. Keep them in the secret store.`,
    });
    expect(lesson.ok()).toBe(true);
  }
  for (const question of SECRET_QUIZ) {
    expect((await api(admin, "POST", `/learning/modules/${id}/questions`, question)).ok()).toBe(
      true,
    );
  }
  expect((await api(admin, "PATCH", `/learning/modules/${id}`, { status: "published" })).ok()).toBe(
    true,
  );
  await admin.context().close();
}

test("journey D: rate a skill, follow the recommendation, pass the quiz and see progress", async ({
  browser,
}) => {
  test.setTimeout(240_000);
  await secretsModule(browser);
  const junior = await signIn(browser, "junior3");
  const skills: { name: string; current_level: number | null; target_level: number }[] = await (
    await api(junior, "GET", "/skills")
  ).json();
  const security = skills.find((item) => item.name === "Security basics")!;
  test.skip(
    (security.current_level ?? 0) >= security.target_level,
    "Sam Carter already reached the target for Security basics: run on a freshly seeded system.",
  );

  await test.step("1. the junior rates a skill", async () => {
    await junior.goto("/learning");
    await junior.getByLabel("Security basics", { exact: true }).selectOption("1");
  });

  await test.step("2. a relevant module is recommended, with the reason", async () => {
    const recommended = junior.getByRole("region", { name: "Recommended for you" });
    await expect(
      recommended.getByText(/You rated Security basics as New to it \(1\)/),
    ).toBeVisible();
    await recommended
      .getByRole("link", { name: new RegExp(SECRETS) })
      .first()
      .click();
    await expect(junior.getByRole("heading", { level: 1 })).toHaveText(SECRETS);
  });

  await test.step("3. the junior enrols and completes the lessons", async () => {
    await junior.getByRole("button", { name: "Enrol", exact: true }).click();
    for (const title of ["What counts as a secret", "When a secret leaks"]) {
      await junior.getByRole("button", { name: `Mark “${title}” as done` }).click();
      await expect(junior.getByRole("button", { name: `Mark “${title}” as done` })).toHaveCount(0);
    }
  });

  let attemptId = "";
  await test.step("4. the junior takes the quiz and passes", async () => {
    for (const { question, options, correct_option } of SECRET_QUIZ) {
      await junior
        .getByRole("group", { name: new RegExp(question.replace("?", "\\?")) })
        .getByLabel(options[correct_option])
        .check();
    }
    await junior.getByRole("button", { name: "Submit answers" }).click();
    await expect(junior.getByRole("status").filter({ hasText: "Passed" })).toContainText(
      "2 of 2 (100%)",
    );
    await expect(junior.getByText("You completed this module.")).toBeVisible();
    const href = await junior
      .getByRole("link", { name: /See answers of attempt 1/ })
      .getAttribute("href");
    attemptId = href!.split("/").pop()!;
  });

  await test.step("5. the progress page shows it", async () => {
    await junior.goto("/learning/progress");
    const completed = junior.getByText("Modules completed");
    await expect(completed.locator("xpath=following-sibling::dd")).not.toHaveText("0");
    await expect(junior.getByText(`Completed ${SECRETS}`)).toBeVisible();
    await expect(junior.getByText(/Working knowledge \(3\) · target 3/).first()).toBeVisible();
  });

  await test.step("another junior cannot see these learning records", async () => {
    const other = await signIn(browser, "junior2");
    expect((await api(other, "GET", `/learning/quiz-attempts/${attemptId}`)).status()).toBe(404);
    const me = await (await api(junior, "GET", "/users/me")).json();
    expect((await api(other, "GET", `/learning/progress/${me.id}`)).status()).toBe(404);
    const theirs = await (await api(other, "GET", "/learning/progress/me")).json();
    expect(JSON.stringify(theirs)).not.toContain(SECRETS);
  });
});

test("from a resolution to an AI answer: an article is used only once it is approved", async ({
  browser,
}) => {
  test.setTimeout(360_000);
  const junior = await signIn(browser, "junior1");
  const mentor = await signIn(browser, "mentor1");
  const other = await signIn(browser, "junior2");
  const reviewer = await signIn(browser, "reviewer");

  // No demo document holds these words, and no other test asks about them.
  const question = "How do I defrost the laboratory freezer?";
  const solution = "To defrost the laboratory freezer, switch it off for six hours.";
  const withName = `${solution} Arun has the key to the drip tray.`;
  const corrected = `## Solution\n\n${solution} The key to the drip tray is at the front desk.`;
  const title = "Remove ice from the sample freezer";
  const reason = "Please take out the name of the employee.";
  const approved = "Knowledge-base approved";

  let ticketUrl = "";
  let number = "";
  let article = "";
  const statusOf = (page: Page) => page.getByRole("status", { name: "Status of the article" });
  const ofTicket = (page: Page) => page.getByRole("region", { name: "Knowledge article" });
  const openArticles = async (page: Page) => {
    const menu = page.getByRole("navigation", { name: "Main" });
    await menu.getByRole("link", { name: "Knowledge base", exact: true }).click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Knowledge base");
  };
  const openForReview = async () => {
    await openArticles(reviewer);
    // Since slice 4.5 the page opens with the approved articles, for reviewers too.
    await reviewer.getByRole("tab", { name: "To review" }).click();
    await expect(reviewer.getByRole("tab", { name: "To review" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    const waiting = reviewer.getByRole("list", { name: "Articles to review" });
    // The list asks for new articles every 30 seconds.
    await waiting.getByRole("link", { name: title }).click(NEWS);
    await expect(reviewer.getByRole("heading", { level: 1 })).toHaveText(title);
  };
  /** Neither the AI nor the two juniors get the article, also not the one whose ticket it is from. */
  const expectUnused = async (state: string) => {
    const answer = await ask(other, question);
    await expect(answer, state).toContainText("Not enough evidence");
    await expect(answer, state).not.toContainText(solution);
    expect((await api(mentor, "GET", article)).status(), `author, ${state}`).toBe(200);
    for (const page of [junior, other]) {
      expect((await api(page, "GET", article)).status(), `junior, ${state}`).toBe(404);
    }
  };

  await test.step("a question without evidence becomes a ticket, and a mentor solves it", async () => {
    const answer = await ask(junior, question);
    await expect(answer).toContainText("Not enough evidence");
    await answer.getByRole("button", { name: "Ask a senior employee" }).click();
    number = await sendTicket(junior, "Freezer full of ice");
    ticketUrl = junior.url();

    await mentor.goto(ticketUrl);
    await mentor.getByRole("button", { name: "Accept ticket" }).click();
    await expect(mentor.getByLabel("Your reply")).toBeVisible();
    await expect(ofTicket(mentor), "only a resolved ticket offers it").toHaveCount(0);
    await mentor.getByRole("button", { name: "Resolve ticket" }).click();
    const form = mentor.getByRole("dialog");
    await form.getByLabel("Summary of the solution").fill(withName);
    await form.getByRole("button", { name: "Resolve ticket" }).click();
    await expect(mentor.getByRole("region", { name: "Resolution" })).toContainText(withName);
  });

  await test.step("the mentor proposes an article, which starts from the resolution", async () => {
    await ofTicket(mentor).getByRole("link", { name: "Propose article" }).click();
    await expect(mentor.getByRole("heading", { level: 1 })).toHaveText("Propose an article");
    const form = mentor.getByRole("form", { name: "Article" });
    const text = form.getByLabel("Article text", { exact: true });
    await expect(form.getByRole("note")).toContainText("Remove names");
    await expect(form.getByLabel("Title", { exact: true })).toHaveValue("Freezer full of ice");
    await expect(text).toHaveValue(`## Solution\n\n${withName}`);

    await form.getByLabel("Title", { exact: true }).fill(title);
    await form.getByLabel("Summary", { exact: true }).fill("For ice on the walls of the freezer.");
    await form.getByRole("tab", { name: "Preview" }).click();
    const preview = form.getByRole("tabpanel", { name: "Preview" });
    await expect(preview.getByRole("heading", { name: "Solution" })).toBeVisible();
    await form.getByRole("button", { name: "Save draft" }).click();
    await expect(mentor).toHaveURL(/\/articles\/[0-9a-f-]{36}$/);
    await expect(statusOf(mentor)).toContainText("This is a draft");
    article = `/knowledge/articles/${idOf(mentor.url())}`;

    await mentor.getByRole("button", { name: "Submit for review" }).click();
    await expect(statusOf(mentor)).toContainText("A reviewer other than you reads it now");
  });

  await test.step("while it waits, nobody else gets it and only a reviewer can approve", async () => {
    await expectUnused("waiting");
    await junior.reload();
    await expect(junior.getByRole("region", { name: "Resolution" })).toBeVisible();
    await expect(ofTicket(junior)).toHaveCount(0);

    await expect(mentor.getByRole("button", { name: "Approve" })).toHaveCount(0);
    const { updated_at } = await (await api(mentor, "GET", article)).json();
    const decision = { decision: "approved", comments: null, seen_updated_at: updated_at };
    for (const page of [mentor, junior, other]) {
      const refused = await api(page, "POST", `${article}/review`, decision);
      expect(refused.status()).toBe(403);
      expect((await refused.json()).error.code).toBe("PERMISSION_DENIED");
    }
  });

  await test.step("the reviewer rejects it with a reason", async () => {
    await openForReview();
    await expect(reviewer.getByRole("article")).toContainText(withName);
    await reviewer.getByRole("button", { name: "Reject", exact: true }).click();
    const form = reviewer.getByRole("dialog");
    await form.getByRole("button", { name: "Reject article" }).click();
    await expect(
      form.getByText("Say what has to change, so that the author can improve it"),
    ).toBeVisible();
    await form.getByLabel("Reason").fill(reason);
    await form.getByRole("button", { name: "Reject article" }).click();
    await expect(form).toBeHidden();
    await expect(reviewer.getByRole("region", { name: "Review history" })).toContainText(reason);
    await expectUnused("rejected");
  });

  await test.step("the mentor reads the reason, corrects the text and submits it again", async () => {
    await openArticles(mentor);
    await mentor.getByRole("tab", { name: "My articles" }).click();
    const row = mentor
      .getByRole("list", { name: "My articles" })
      .getByRole("link", { name: title });
    await expect(row).toContainText("Rejected");
    await row.click();
    await expect(statusOf(mentor)).toContainText("A reviewer rejected this article");
    const history = mentor.getByRole("region", { name: "Review history" });
    await expect(history).toContainText("Rejected by Daniel Okafor");
    await expect(history).toContainText(reason);

    await mentor.getByRole("link", { name: "Edit", exact: true }).click();
    const form = mentor.getByRole("form", { name: "Article" });
    await form.getByLabel("Article text", { exact: true }).fill(corrected);
    await form.getByRole("button", { name: "Save and submit for review" }).click();
    await expect(statusOf(mentor)).toContainText("A reviewer other than you reads it now");
    await expect(history).toContainText(reason);
  });

  await test.step("the reviewer approves it, and it becomes ready for the AI", async () => {
    await openForReview();
    await expect(reviewer.getByRole("article")).toContainText("at the front desk");
    await expect(reviewer.getByRole("article")).not.toContainText("Arun");
    await markPage(reviewer);
    await reviewer.getByRole("button", { name: "Approve", exact: true }).click();
    const form = reviewer.getByRole("dialog");
    await expect(form).toContainText("Everyone in the company can then read");
    await form.getByRole("button", { name: "Approve article" }).click();
    await expect(form).toBeHidden();
    await expect(reviewer.getByRole("article").getByText(approved)).toBeVisible();
    await expect(statusOf(reviewer)).toContainText("The AI can use this article", {
      timeout: 60_000,
    });
    await expectNotReloaded(reviewer);
  });

  await test.step("the second junior gets an answer that cites the article", async () => {
    const answer = await ask(other, question);
    await expect(answer).toContainText(solution);
    await expect(answer).toContainText("at the front desk");
    await expect(answer).not.toContainText("Arun");
    await expect(answer).toContainText("Supported by company sources");
    const sources = answer.getByRole("region", { name: "Sources" });
    await expect(sources).toContainText(title);
    await expect(sources).toContainText(approved);

    await answer.getByRole("button", { name: "Show source 1" }).click();
    const panel = other.getByRole("dialog");
    await expect(panel).toContainText(solution);
    await expect(panel).toContainText(approved);
    await panel.getByRole("link", { name: `Open the article ${title}` }).click();
  });

  await test.step("the article shows neither the ticket nor the reviews to that junior", async () => {
    await expect(other.getByRole("heading", { level: 1 })).toHaveText(title);
    const shown = other.getByRole("article", { name: title });
    await expect(shown).toContainText(corrected.split("\n").at(-1)!);
    await expect(shown).toContainText(approved);
    await expect(other.getByRole("region", { name: "Review history" })).toHaveCount(0);
    await expect(statusOf(other)).toHaveCount(0);
    for (const hidden of [number, "Written from", reason]) {
      await expect(other.getByRole("main")).not.toContainText(hidden);
    }
    const read = await (await api(other, "GET", article)).json();
    expect(read).toMatchObject({ source_ticket: null, reviews: [] });
    // Since slice 4.6 a reader may rate and report an article, and do nothing else with it.
    expect([...read.allowed_actions].sort()).toEqual(["flag", "rate"]);

    // The employee who asked can open the ticket, and finds the article there.
    await junior.goto(ticketUrl);
    await expect(ofTicket(junior).getByRole("link", { name: title })).toBeVisible();
    await expect(ofTicket(junior)).toContainText(approved);
  });

  await test.step("the new parts fit on a phone", async () => {
    for (const page of [junior, reviewer, other]) {
      await page.setViewportSize({ width: 360, height: 740 });
      await expect(page.getByText(approved).first()).toBeVisible();
      await expectNoSidewaysScroll(page);
    }
  });
});
