import { QueryClient } from "@tanstack/react-query";
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";

import { Toaster } from "@/components/ui/sonner";
import { AssistantView } from "@/features/assistant/assistant-view";
import { caseAsText } from "@/features/dashboard/evaluation-case";
import { HomeView } from "@/features/dashboard/home-view";
import { ReportedAnswers } from "@/features/dashboard/reported-answers";
import { NotificationRows } from "@/features/notifications/notification-list";
import type {
  AnswerReport,
  AppNotification,
  ArticleListItem,
  Dashboard,
  Message,
  Review,
} from "@/types/api";

import { pending, reviewerPerson } from "./article-fixtures";
import { answer, failure, fill, junior, mockApi, question, reviewer, show } from "./helpers";

// Slice 4.7: the reviewer's part of the home page, and reviewing reported AI answers.

const CORRECTION = "Use `git revert HEAD` on a shared branch.";
const WHY = "It did not say what to do on a shared branch.";

const report: AnswerReport = {
  id: "1a2b3c4d-0000-4000-8000-000000000001",
  reason: "inaccurate",
  details: "It lost my work.",
  status: "open",
  created_at: "2026-12-01T11:00:00Z",
  question: question.content,
  answer,
  review: null,
};

const review: Review = {
  id: "review-1",
  verdict: "incorrect",
  corrected_answer: CORRECTION,
  explanation: WHY,
  suitable_for_reuse: false,
  reviewer: reviewerPerson,
  created_at: "2026-12-01T12:00:00Z",
  label: "human_corrected",
};

const closed: AnswerReport = { ...report, status: "closed", review };

/** The reports as the API keeps them. A review closes its report, as in the backend. */
function reportServer(first: AnswerReport[], more: Parameters<typeof mockApi>[0] = {}) {
  const server = { reports: first };
  const calls = mockApi({
    "GET /reports": ({ path }: { path: string }) => {
      const status = new URLSearchParams(path.split("?")[1]).get("status");
      const items = server.reports.filter((item) => item.status === status);
      return { body: { items, total: items.length } };
    },
    [`POST /reports/${report.id}/review`]: ({ body }: { body: unknown }) => {
      const saved = { ...closed, review: { ...review, ...(body as Partial<Review>), id: "new" } };
      server.reports = server.reports.map((item) => (item.id === report.id ? saved : item));
      return { body: saved };
    },
    ...more,
  });
  const sent = () => calls.filter(({ method }) => method === "POST").map(({ body }) => body);
  return { server, calls, sent };
}

const reported = () => screen.findByRole("article", { name: "Answer reported as inaccurate" });
const press = async (name: string | RegExp) =>
  userEvent.click(await screen.findByRole("button", { name }));

async function writeReview() {
  await press("Review this answer");
  const form = await screen.findByRole("form", { name: "Your review" });
  await userEvent.click(within(form).getByRole("radio", { name: "Incorrect" }));
  await fill(within(form).getByLabelText("Corrected answer"), CORRECTION);
  await fill(within(form).getByLabelText("What was missing or wrong"), WHY);
  return form;
}

// --- The reviewer's part of the home page ----------------------------------------------------------

const waiting: ArticleListItem = { ...pending, can_review: true, open_flags: null };
const nothingToDo: NonNullable<Dashboard["reviewer"]> = {
  ratings: { helpful: 0, not_helpful: 0 },
  awaiting_review: { items: [], total: 0 },
  reported_articles: 0,
};

function home(part: NonNullable<Dashboard["reviewer"]>) {
  const dashboard: Dashboard = {
    employee: {
      recent_conversations: [],
      open_tickets: { items: [], total: 0 },
      recent_mentor_feedback: [],
      notifications: { unread: 0, latest: [] },
      learning_recommendations: [],
      learning_assignments: [],
      learning_counts: { in_progress_modules: 0, completed_modules: 0, open_assignments: 0 },
      my_mentor: null,
      mentor_request: null,
    },
    mentor: null,
    reviewer: part,
    knowledge: { in_use: 4, awaiting_approval: { items: [], total: 0 }, failed: 0 },
  };
  reportServer([report], { "GET /dashboard": dashboard });
  show(<HomeView />, reviewer);
}

const panel = (title: string) => screen.findByRole("region", { name: new RegExp(`^${title}`) });

test("a reviewer sees first what waits for them, and then the rest of the home page", async () => {
  home({
    ratings: { helpful: 7, not_helpful: 2 },
    awaiting_review: {
      items: [waiting, { ...waiting, id: "article-2", title: "My own", can_review: false }],
      total: 8,
    },
    reported_articles: 3,
  });
  const articles = await panel("Articles to review");
  expect(within(articles).getByRole("heading")).toHaveTextContent("8");
  expect(within(articles).getByRole("link", { name: /Cannot undo a commit/ })).toHaveAttribute(
    "href",
    "/articles/article-1",
  );
  expect(within(articles).getByRole("link", { name: /My own/ })).toHaveTextContent(
    "another reviewer decides",
  );
  const links = {
    "All articles to review": "review",
    "Readers reported 3 approved articles": "reported",
  };
  for (const [name, view] of Object.entries(links)) {
    const link = within(articles).getByRole("link", { name });
    expect(link).toHaveAttribute("href", `/articles?view=${view}`);
  }

  const ratings = await panel("Ratings of AI answers");
  const figures = within(ratings).getAllByRole("definition");
  expect(figures.map((figure) => figure.textContent)).toEqual(["7", "2", "78%"]);
  expect(ratings).toHaveTextContent("Nobody is named.");

  await reported();
  const titles = screen.getAllByRole("heading", { level: 2 }).map((title) => title.textContent);
  expect(titles.slice(0, 5)).toEqual([
    "Articles to review8",
    "Ratings of AI answers",
    "Reported AI answers1",
    "Company documents",
    "Your open tickets",
  ]);
});

test("a reviewer with nothing to do is told what will appear", async () => {
  home(nothingToDo);
  const articles = await panel("Articles to review");
  expect(articles).toHaveTextContent("Nothing waits for a review");
  expect(within(articles).queryByRole("link", { name: /reported/ })).toBeNull();
  const ratings = await panel("Ratings of AI answers");
  expect(ratings).toHaveTextContent("No ratings yet");
  expect(within(ratings).queryByRole("definition")).toBeNull();
});

// --- Reviewing a report ----------------------------------------------------------------------------

test("a review closes the report, and the reviewer continues with the list", async () => {
  const { sent } = reportServer([report]);
  show(
    <>
      <ReportedAnswers />
      <Toaster />
    </>,
    reviewer,
  );
  const item = await reported();
  expect(item).toHaveTextContent("It lost my work.");
  expect(item).toHaveTextContent(question.content);
  expect(screen.getByRole("button", { name: "To review" })).toHaveAttribute("aria-pressed", "true");
  const form = await writeReview();
  expect(form).toHaveTextContent("This closes the report. The AI answer itself never changes.");
  expect(form).toHaveTextContent("The employee sees it under the original answer.");
  await userEvent.click(within(form).getByRole("button", { name: "Save review" }));

  expect(await screen.findByText("No reported answers")).toBeVisible();
  expect(sent()).toEqual([
    {
      verdict: "incorrect",
      corrected_answer: CORRECTION,
      explanation: WHY,
      suitable_for_reuse: false,
      seen_review_id: null,
    },
  ]);
  expect(screen.getByText("Review saved. The employee sees it under the answer.")).toBeVisible();
  // The button that opened the form is gone, so the focus goes to the heading of the list.
  await waitFor(() =>
    expect(screen.getByRole("heading", { name: "Reported AI answers" })).toHaveFocus(),
  );
});

test("a reviewed report keeps its review, and the review can be corrected", async () => {
  const { sent } = reportServer([closed]);
  show(<ReportedAnswers />, reviewer);
  await press("Reviewed");
  const item = await reported();
  expect(within(item).getByRole("article", { name: "AI answer" })).toHaveTextContent(
    "Human-corrected",
  );
  const card = within(item).getByRole("region", { name: "Human review" });
  expect(card).toHaveTextContent("Human review · Priya Nair");
  expect(card).toHaveTextContent("Written by a reviewer, not by the AI.");
  expect(card).toHaveTextContent("Verdict: Incorrect");

  await press("Review again");
  const form = await screen.findByRole("form", { name: "Your review" });
  expect(within(form).getByRole("radio", { name: "Incorrect" })).toBeChecked();
  expect(within(form).getByLabelText("Corrected answer")).toHaveValue(CORRECTION);
  await fill(within(form).getByLabelText("What was missing or wrong"), "A better reason.");
  await userEvent.click(within(form).getByRole("button", { name: "Save review" }));
  await waitFor(() => expect(screen.queryByRole("form")).toBeNull());
  expect(sent()).toMatchObject([{ explanation: "A better reason.", seen_review_id: "review-1" }]);
  // This list keeps the report, so the focus stays with it.
  expect(await screen.findByText("A better reason.")).toBeVisible();
  expect(screen.getByRole("button", { name: "Review again" })).toHaveFocus();
});

test("the text stays when another reviewer was faster", async () => {
  const { server, sent } = reportServer([report], {
    [`POST /reports/${report.id}/review`]: failure(
      409,
      "ALREADY_REVIEWED",
      "Another reviewer has reviewed this answer in the meantime, so yours was not saved.",
    ),
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  show(<ReportedAnswers />, reviewer, client);
  const form = await writeReview();
  // The report leaves the list while the text is being written.
  server.reports = [closed];
  await act(() => client.invalidateQueries({ queryKey: ["reports"] }));
  expect(within(form).getByLabelText("Corrected answer")).toHaveValue(CORRECTION);

  await userEvent.click(within(form).getByRole("button", { name: "Save review" }));
  expect(await within(form).findByRole("alert")).toHaveTextContent("Another reviewer has reviewed");
  expect(form).toHaveTextContent("Read the other review under “Reviewed”");
  expect(within(form).getByLabelText("Corrected answer")).toHaveValue(CORRECTION);
  expect(sent()).toHaveLength(1);

  // Once the reviewer closes the form, the list is as it is on the server.
  await press("Cancel");
  expect(await screen.findByText("No reported answers")).toBeVisible();
  await press("Reviewed");
  expect(await reported()).toHaveTextContent("Human review · Priya Nair");
});

test("a review is checked before it is sent, and closing the form keeps the report", async () => {
  const { sent } = reportServer([report]);
  show(<ReportedAnswers />, reviewer);
  await press("Review this answer");
  await press("Save review");
  expect(await screen.findByText("Choose a verdict")).toBeVisible();
  expect(sent()).toEqual([]);
  await press("Cancel");
  expect(screen.queryByRole("form")).toBeNull();
  expect(screen.getByRole("button", { name: "Review this answer" })).toHaveFocus();
  expect(await reported()).toBeVisible();
});

test("only one report is reviewed at a time, and each list has its own words when empty", async () => {
  const second = { ...report, id: "another", reason: "unsafe" as const };
  const { server } = reportServer([report, second]);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  show(<ReportedAnswers />, reviewer, client);
  const items = await screen.findAllByRole("article", { name: /Answer reported as/ });
  expect(items).toHaveLength(2);
  for (const item of items) {
    await userEvent.click(within(item).getByRole("button", { name: "Review this answer" }));
    expect(screen.getAllByRole("form", { name: "Your review" })).toHaveLength(1);
    expect(within(item).getByRole("form", { name: "Your review" })).toBeVisible();
  }
  await press("Reviewed");
  expect(await screen.findByText("No reviewed reports yet")).toBeVisible();
  server.reports = [];
  await press("To review");
  await act(() => client.invalidateQueries({ queryKey: ["reports"] }));
  expect(await screen.findByText("No reported answers")).toBeVisible();
});

test("a list that cannot be loaded says so and can be tried again", async () => {
  let works = false;
  reportServer([], {
    "GET /reports": () =>
      works
        ? { body: { items: [report], total: 1 } }
        : failure(500, "INTERNAL_ERROR", "Something went wrong.")(),
  });
  show(<ReportedAnswers />, reviewer);
  expect(await screen.findByRole("alert")).toHaveTextContent("Something went wrong.");
  works = true;
  await press("Try again");
  expect(await reported()).toBeVisible();
});

// --- A reported case as a test question ------------------------------------------------------------

async function openCase() {
  reportServer([closed]);
  show(
    <>
      <ReportedAnswers />
      <Toaster />
    </>,
    reviewer,
  );
  await press("Reviewed");
  await press("Use as a test question");
  return screen.findByRole("dialog", { name: "Use as a test question" });
}

test("a reviewed case is prepared for the evaluation set, without private details", async () => {
  const user = userEvent.setup(); // with a clipboard
  const dialog = await openCase();
  expect(within(dialog).getByRole("note")).toHaveTextContent(
    "First remove names, customers and everything else that is private.",
  );
  const asked = within(dialog).getByLabelText("Question");
  expect(asked).toHaveValue(question.content);
  await fill(asked, "How do I undo a shared commit?");
  await fill(within(dialog).getByLabelText("Document with the right answer"), "git-workflow.md");
  await fill(
    within(dialog).getByLabelText("Words that the answer must contain"),
    " git revert, , shared ",
  );
  await user.click(within(dialog).getByRole("button", { name: "Copy test question" }));
  expect(await screen.findByText("Test question copied")).toBeVisible();
  const copied = await navigator.clipboard.readText();
  expect(JSON.parse(copied)).toEqual({
    id: "reported-1a2b3c4d",
    question: "How do I undo a shared commit?",
    expected: "git-workflow.md",
    must_mention: ["git revert", "shared"],
  });
  const shown = within(dialog).getByRole("region", { name: "The test question as it is copied" });
  expect(shown.textContent).toBe(copied);
});

test("a question that no document answers expects none", () => {
  const text = caseAsText({ id: "1a2b3c4d-9", question: " Why? ", file: " ", words: "," });
  expect(JSON.parse(text)).toEqual({ id: "reported-1a2b3c4d", question: "Why?", expected: null });
});

test("without access to the clipboard, the reviewer is told to copy the text", async () => {
  const dialog = await openCase();
  const write = vi.spyOn(navigator.clipboard, "writeText").mockRejectedValue(new Error("Denied"));
  try {
    await userEvent.click(within(dialog).getByRole("button", { name: "Copy test question" }));
    expect(await screen.findByText(/It could not be copied\. Select the text/)).toBeVisible();
  } finally {
    write.mockRestore();
  }
});

// --- What the employee sees --------------------------------------------------------------------------

test("the employee sees the review of their report under the answer", async () => {
  const reviewed: Message = {
    ...answer,
    report: { reason: "inaccurate", details: null, created_at: "2026-12-01T11:00:00Z" },
    review_label: "human_corrected",
    human_review: {
      verdict: "incorrect",
      corrected_answer: CORRECTION,
      explanation: WHY,
      reviewer_name: reviewer.name,
      created_at: review.created_at,
      ticket_id: null,
      ticket_number: null,
      label: "human_corrected",
    },
  };
  mockApi({
    "GET /ai/status": { mode: "live", max_question_chars: 4000 },
    "GET /conversations/c1": { id: "c1", title: "T", status: "active", tickets: [] },
    "GET /conversations/c1/messages": { items: [question, reviewed], total: 2 },
  });
  show(<AssistantView conversationId="c1" />, junior);
  const card = await screen.findByRole("region", { name: "Human review" });
  expect(card).toHaveTextContent("Human review · Priya Nair");
  expect(card).toHaveTextContent("Written by a reviewer, not by the AI.");
  expect(card).toHaveTextContent("Use git revert HEAD on a shared branch.");
  expect(within(card).queryByRole("link")).toBeNull();
  expect(screen.getByRole("article", { name: "AI answer" })).toHaveTextContent("Human-corrected");
});

test("the notification about a review opens the chat", async () => {
  const news: AppNotification = {
    id: "n1",
    type: "answer_reviewed",
    title: "An answer that you reported was reviewed",
    body: "Priya Nair reviewed it. The review is under the AI answer.",
    target_type: "conversation",
    target_id: "c1",
    read_at: null,
    created_at: "2026-12-01T12:00:00Z",
  };
  mockApi({ "POST /notifications/n1/read": { ...news, read_at: "2026-12-01T13:00:00Z" } });
  const client = new QueryClient();
  const refresh = vi.spyOn(client, "invalidateQueries");
  show(<NotificationRows notifications={[news]} />, junior, client);
  const row = screen.getByRole("link", { name: /An answer that you reported was reviewed/ });
  expect(row).toHaveAttribute("href", "/assistant/c1");
  expect(row).toHaveTextContent("AI answer reviewed");
  row.addEventListener("click", (event) => event.preventDefault());
  await userEvent.click(row);
  expect(refresh).toHaveBeenCalledWith({ queryKey: ["conversations", "c1"] });
});
