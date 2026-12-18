import { QueryClient } from "@tanstack/react-query";
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";

import { AppShell } from "@/components/app-shell";
import { Toaster } from "@/components/ui/sonner";
import { ArticleListView } from "@/features/articles/article-list";
import { ArticleView } from "@/features/articles/article-view";
import { forReaders } from "@/features/articles/readers";
import { AIAnswer, answerAsText } from "@/features/assistant/ai-answer";
import { TicketView } from "@/features/tickets/ticket-view";
import type {
  Access,
  Article,
  ArticleSubmission,
  ArticleTopics,
  Me,
  Message,
  Ticket,
} from "@/types/api";

import {
  approved,
  draft,
  EVERYONE,
  goTo,
  GUIDE,
  mentorPerson,
  PAYMENTS,
  PAYMENTS_ONLY,
  pending,
  PLATFORM,
  resolved,
  reviewerPerson,
  row,
  RULES,
  sentTo,
  SUMMARY,
} from "./article-fixtures";
import { answer, failure, fill, junior, mentor, mockApi, reviewer, show, ticket } from "./helpers";

// Slices 4.1 and 4.2: a reviewer decides about an article, the AI can cite it, and everybody sees
// whom it is for. Writing one is tested in article-editor.test.tsx.

const REJECTION = {
  id: "decision-1",
  decision: "rejected" as const,
  comments: "Remove the name of the customer.",
  reviewer: reviewerPerson,
  created_at: "2026-12-02T10:30:00Z",
};

// --- The ticket page -----------------------------------------------------------------------------

function ticketPage(changes: Partial<Ticket>) {
  return mockApi({
    "GET /tickets/ticket-1": { ...resolved, ...changes },
    "GET /tickets/ticket-1/messages": { items: [], total: 0 },
    "GET /tickets/ticket-1/events": [],
    "GET /tickets/ticket-1/attachments": [],
  });
}

test("the mentor of a resolved ticket can propose an article from it", async () => {
  ticketPage({});
  show(<TicketView id="ticket-1" />, mentor);
  expect(await screen.findByRole("link", { name: "Propose article" })).toHaveAttribute(
    "href",
    "/articles/new?ticket=ticket-1",
  );
});

test("once there is an article, the ticket shows it with its status instead", async () => {
  ticketPage({
    allowed_actions: ["close", "reopen"],
    article: { id: "article-1", title: "Undo a commit", status: "pending_review" },
  });
  const { unmount } = show(<TicketView id="ticket-1" />, mentor);
  const part = await screen.findByRole("region", { name: "Knowledge article" });
  expect(within(part).getByRole("link", { name: "Undo a commit" })).toHaveAttribute(
    "href",
    "/articles/article-1",
  );
  expect(part).toHaveTextContent("Waiting for review");
  expect(screen.queryByRole("link", { name: "Propose article" })).toBeNull();
  unmount();

  ticketPage({
    allowed_actions: [],
    article: { id: "article-1", title: "Undo a commit", status: "approved" },
  });
  show(<TicketView id="ticket-1" />, junior);
  expect(await screen.findByRole("region", { name: "Knowledge article" })).toHaveTextContent(
    "Knowledge-base approved",
  );
});

test("without an article or the right to write one, the ticket says nothing about it", async () => {
  ticketPage({ allowed_actions: ["close", "reopen"] });
  show(<TicketView id="ticket-1" />, junior);
  expect(await screen.findByRole("heading", { name: "Resolution" })).toBeInTheDocument();
  expect(screen.queryByRole("region", { name: "Knowledge article" })).toBeNull();
});

test("the mentor of a ticket whose article is somebody else's learns whom to ask", async () => {
  ticketPage({ allowed_actions: ["close", "reopen"], article_owner: reviewerPerson });
  show(<TicketView id="ticket-1" />, mentor);
  const part = await screen.findByRole("region", { name: "Knowledge article" });
  expect(part).toHaveTextContent(
    "There is already an article from this ticket, but it is not open to you. Ask Priya Nair about it. While it is a draft, or after it was rejected, its owner can pass it on to you.",
  );
  expect(within(part).queryByRole("link")).toBeNull();
});

// --- Whom an article is for ----------------------------------------------------------------------

/** The only chosen team does not exist any more. */
const NOBODY: Access = { ...PAYMENTS_ONLY, teams: [] };

test.each([
  [EVERYONE, "EVERYONE"],
  [NOBODY, "NOBODY"],
  [PAYMENTS_ONLY, "the team Payments"],
  [{ ...PAYMENTS_ONLY, teams: [PAYMENTS, PLATFORM] }, "the teams Payments and Platform"],
  [
    { ...EVERYONE, scope: "restricted" as const, teams: [PAYMENTS], roles: ["mentor"] },
    "the team Payments and people with the role Senior mentor",
  ],
  [
    { ...EVERYONE, scope: "restricted" as const, roles: ["mentor", "admin"] },
    "people with the role Senior mentor or Administrator",
  ],
  // Single people can be chosen in the database. "Only the team" would not be true then.
  [{ ...PAYMENTS_ONLY, people: 1 }, "the team Payments and 1 chosen person"],
  [{ ...NOBODY, people: 2 }, "2 chosen people"],
])("the readers of an article are named in words (%#)", (access, words) => {
  const sentences = { everyone: "EVERYONE", nobody: "NOBODY", some: (names: string) => names };
  expect(forReaders(access, sentences)).toBe(words);
});

// --- The article page ----------------------------------------------------------------------------

test("a reader sees who approved the article, and nothing about how it was reviewed", async () => {
  mockApi({ "GET /knowledge/articles/article-1": { ...approved, search_state: null } });
  show(<ArticleView id="article-1" />, junior);
  const page = await screen.findByRole("article", { name: ticket.title });
  expect(page).toHaveTextContent(/Knowledge-base approved2 Dec 2026, .* by Priya Nair/);
  expect(page).toHaveTextContent(SUMMARY);
  expect(within(page).getByRole("heading", { name: "Solution" })).toBeInTheDocument();
  expect(screen.getByText("Version control")).toBeVisible();
  expect(screen.getByText("Meera Iyer")).toBeVisible();
  expect(screen.getByText("Everyone in the company")).toBeVisible();
  // No controls, no process and no ticket that the reader may not open. The only link leads to the
  // other articles of the same category.
  expect(screen.queryByRole("status")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
  expect(screen.getByRole("link")).toHaveAttribute("href", "/articles?category=category-git");
});

/** What the page says under a label, such as "Owner". */
const fact = (label: string) => screen.getByText(label).nextElementSibling;

test("the page shows whom a team article is for, its owner, its tags and its documents", async () => {
  const calls = mockApi({
    "GET /knowledge/articles/article-1": {
      ...approved,
      search_state: null,
      tags: ["git", "undo"],
      owner: reviewerPerson,
      access: PAYMENTS_ONLY,
      related_documents: [GUIDE, RULES],
    },
    "GET /knowledge/sources/source-guide/file": "The guide",
  });
  const createObjectURL = vi.fn(() => "blob:guide");
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL, revokeObjectURL: vi.fn() }));
  const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  show(<ArticleView id="article-1" />, junior);
  const documents = await screen.findByRole("region", { name: "Related documents" });
  expect(fact("Who it is for")).toHaveTextContent("Only the team Payments");
  expect(screen.queryByText(/[Ee]veryone in the company/)).toBeNull();
  expect(fact("Author")).toHaveTextContent("Meera Iyer");
  expect(fact("Owner")).toHaveTextContent("Priya Nair");
  const tags = within(fact("Tags") as HTMLElement).getAllByRole("link");
  expect(tags.map((tag) => [tag.textContent, tag.getAttribute("href")])).toEqual([
    ["#git", "/articles?tag=git"],
    ["#undo", "/articles?tag=undo"],
  ]);
  expect(screen.queryByText("Written from")).toBeNull();

  expect(within(documents).getAllByRole("listitem")).toHaveLength(2);
  await userEvent.click(
    within(documents).getByRole("button", { name: "Open the document Git guide" }),
  );
  await waitFor(() => expect(click).toHaveBeenCalled());
  expect(calls.at(-1)?.path).toBe("/knowledge/sources/source-guide/file");
});

test("a document that is not shared any more gives a message, and the page stays", async () => {
  mockApi({
    "GET /knowledge/articles/article-1": { ...approved, related_documents: [GUIDE] },
    "GET /knowledge/sources/source-guide/file": failure(404, "NOT_FOUND", "It is not available."),
  });
  show(
    <>
      <ArticleView id="article-1" />
      <Toaster />
    </>,
    junior,
  );
  await userEvent.click(await screen.findByRole("button", { name: "Open the document Git guide" }));
  expect(await screen.findByText("It is not available.")).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: ticket.title })).toBeVisible();
});

test.each([
  [EVERYONE, "Everyone in the company can read this article."],
  [
    PAYMENTS_ONLY,
    "This article is for the team Payments. The AI uses it only in answers for them. Its author, its owner and reviewers can open it too.",
  ],
  [
    NOBODY,
    "Nobody is chosen to read this article, so the AI does not use it. Only its author, its owner and reviewers can open it.",
  ],
])("the status says who can use an approved article (%#)", async (access, text) => {
  mockApi({ "GET /knowledge/articles/article-1": { ...approved, access } });
  show(<ArticleView id="article-1" />, reviewer);
  expect(await screen.findByRole("status", { name: "Status of the article" })).toHaveTextContent(
    text,
  );
});

test("the page speaks to the owner as to the author", async () => {
  const owned = { ...draft, author: reviewerPerson, owner: mentorPerson };
  mockApi({ "GET /knowledge/articles/article-1": owned });
  const first = show(<ArticleView id="article-1" />, mentor);
  expect(
    await screen.findByText(/^This is a draft\. .* Submit it when it is ready\./),
  ).toBeVisible();
  expect(screen.getByRole("button", { name: "Submit for review" })).toBeEnabled();
  expect(screen.getByRole("link", { name: "Edit" })).toBeVisible();
  first.unmount();

  mockApi({
    "GET /knowledge/articles/article-1": {
      ...owned,
      status: "rejected",
      reviews: [REJECTION],
      allowed_actions: ["edit"],
    },
  });
  show(<ArticleView id="article-1" />, mentor);
  expect(await screen.findByText(/change the article and submit it again/)).toBeVisible();
});

test("the author reads why it was rejected, and can edit a draft and submit it", async () => {
  mockApi({
    "GET /knowledge/articles/article-1": {
      ...draft,
      status: "rejected",
      reviews: [REJECTION],
      allowed_actions: ["edit"],
    },
  });
  const { unmount } = show(<ArticleView id="article-1" />, mentor);
  const reviews = await screen.findByRole("region", { name: "Review history" });
  expect(reviews).toHaveTextContent("Rejected by Priya Nair");
  expect(reviews).toHaveTextContent("Remove the name of the customer.");
  expect(screen.getByRole("status")).toHaveTextContent("change the article and submit it again");
  expect(screen.getByRole("link", { name: "Edit" })).toHaveAttribute(
    "href",
    "/articles/article-1/edit",
  );
  expect(screen.getByRole("link", { name: "Ticket EB-000001" })).toHaveAttribute(
    "href",
    "/tickets/ticket-1",
  );
  expect(screen.queryByRole("button", { name: "Submit for review" })).toBeNull();
  unmount();

  let current = draft;
  const calls = mockApi({
    "GET /knowledge/articles/article-1": () => ({ body: current }),
    "POST /knowledge/articles/article-1/submit-review": () => {
      current = { ...pending, allowed_actions: [] };
      return { body: current };
    },
  });
  show(<ArticleView id="article-1" />, mentor);
  await userEvent.click(await screen.findByRole("button", { name: "Submit for review" }));
  expect(await screen.findByText("Waiting for review")).toBeVisible();
  expect(screen.getByRole("status")).toHaveTextContent("A reviewer other than you reads it now.");
  expect(screen.queryByRole("button")).toBeNull();
  expect(calls.find(({ method }) => method === "POST")?.body).toEqual({
    seen_updated_at: draft.updated_at,
  });
});

test("a draft that the owner changed is shown to the author before it can be sent", async () => {
  const changed = { ...draft, title: "Undo it safely", updated_at: "2026-12-02T09:30:00Z" };
  let current: Article = draft;
  const calls = mockApi({
    "GET /knowledge/articles/article-1": () => ({ body: current }),
    "POST /knowledge/articles/article-1/submit-review": ({ body }: { body: unknown }) => {
      if ((body as ArticleSubmission).seen_updated_at === changed.updated_at) {
        current = { ...changed, status: "pending_review", allowed_actions: [] };
        return { body: current };
      }
      current = changed;
      return failure(409, "ARTICLE_CHANGED", "This article has changed. Read it again first.")();
    },
  });
  show(<ArticleView id="article-1" />, mentor);
  await userEvent.click(await screen.findByRole("button", { name: "Submit for review" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Read it again first.");
  expect(await screen.findByRole("heading", { name: changed.title })).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Submit for review" }));
  expect(await screen.findByText("Waiting for review")).toBeVisible();
  expect(sentTo(calls)).toHaveLength(2);
});

test.each([
  ["wrote", { author: reviewerPerson }],
  ["owns", { owner: reviewerPerson }],
  // The page does not know who changed it, only that the API offers no decision.
  ["changed", {}],
])("a reviewer who %s the article cannot decide about it", async (_, people) => {
  mockApi({
    "GET /knowledge/articles/article-1": { ...pending, ...people, allowed_actions: [] },
  });
  show(<ArticleView id="article-1" />, reviewer);
  expect(await screen.findByText(/A reviewer other than you reads it now/)).toBeVisible();
  expect(screen.queryByRole("button", { name: /Approve|Request changes|Reject/ })).toBeNull();
});

test("approving needs a confirmation that says what it means", async () => {
  let current = pending;
  const calls = mockApi({
    "GET /knowledge/articles/article-1": () => ({ body: current }),
    "POST /knowledge/articles/article-1/review": () => {
      current = { ...approved, search_state: "preparing" };
      return { body: current };
    },
  });
  show(
    <>
      <ArticleView id="article-1" />
      <Toaster />
    </>,
    reviewer,
  );
  const card = await screen.findByRole("region", { name: "Your review" });
  expect(within(card).getByRole("note")).toHaveTextContent("no names, customer data, passwords");
  await userEvent.click(within(card).getByRole("button", { name: "Approve" }));
  const dialog = await screen.findByRole("dialog", { name: "Approve this article?" });
  expect(dialog).toHaveAccessibleDescription(
    /Everyone in the company can then read .*, and the AI will use it in its answers\./,
  );
  expect(sentTo(calls)).toEqual([]);
  await userEvent.click(within(dialog).getByRole("button", { name: "Approve article" }));
  expect(await screen.findByText("Article approved")).toBeInTheDocument();
  expect(calls.find(({ method }) => method === "POST")?.body).toEqual({
    decision: "approved",
    comments: null,
    seen_updated_at: pending.updated_at,
  });
  expect(await screen.findByText("Being prepared for the AI")).toBeVisible();
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(screen.queryByRole("region", { name: "Your review" })).toBeNull();
});

test.each([
  [
    PAYMENTS_ONLY,
    // It is not open to them yet, so the page does not say that it is.
    "Only the team Payments, once it is approved",
    `“${ticket.title}” is for the team Payments. When you approve it, they can read it, and the AI will use it only in answers for them. Its author, its owner and reviewers can open it too.`,
  ],
  [
    NOBODY,
    "Nobody is chosen",
    `Nobody is chosen to read “${ticket.title}”, so the AI will not use it. Only its author, its owner and reviewers can open it.`,
  ],
])("the confirmation says whom an article is for (%#)", async (access, readers, meaning) => {
  mockApi({ "GET /knowledge/articles/article-1": { ...pending, access } });
  show(<ArticleView id="article-1" />, reviewer);
  await userEvent.click(await screen.findByRole("button", { name: "Approve" }));
  const dialog = await screen.findByRole("dialog", { name: "Approve this article?" });
  expect(dialog).toHaveAccessibleDescription(meaning);
  expect(fact("Who it is for")).toHaveTextContent(readers);
});

test("a rejection reaches the author and the owner", async () => {
  mockApi({ "GET /knowledge/articles/article-1": pending });
  const first = show(<ArticleView id="article-1" />, reviewer);
  await userEvent.click(await screen.findByRole("button", { name: "Reject" }));
  expect(await screen.findByLabelText("Reason")).toHaveAccessibleDescription(
    "Meera Iyer will see it. Say what has to change.",
  );
  first.unmount();

  const ana = { id: "ana-1", name: "Ana Silva", job_title: null };
  mockApi({ "GET /knowledge/articles/article-1": { ...pending, owner: ana } });
  show(<ArticleView id="article-1" />, reviewer);
  await userEvent.click(await screen.findByRole("button", { name: "Reject" }));
  expect(await screen.findByRole("dialog")).toHaveAccessibleDescription(
    /Meera Iyer and Ana Silva can still change it and submit it again\./,
  );
  expect(screen.getByLabelText("Reason")).toHaveAccessibleDescription(
    "Meera Iyer and Ana Silva will see it. Say what has to change.",
  );
});

test("rejecting needs a reason, and another problem keeps the dialog open", async () => {
  let fails = true;
  const calls = mockApi({
    "GET /knowledge/articles/article-1": pending,
    "POST /knowledge/articles/article-1/review": () =>
      fails
        ? failure(503, "UNAVAILABLE", "The database is not available.")()
        : { body: { ...pending, status: "rejected", reviews: [REJECTION], allowed_actions: [] } },
  });
  show(<ArticleView id="article-1" />, reviewer);
  await userEvent.click(await screen.findByRole("button", { name: "Reject" }));
  const dialog = await screen.findByRole("dialog", { name: "Reject this article" });
  const send = within(dialog).getByRole("button", { name: "Reject article" });
  await userEvent.click(send);
  expect(
    await within(dialog).findByText("Say what has to change, so that the author can improve it"),
  ).toBeVisible();
  expect(sentTo(calls)).toEqual([]);

  await fill(within(dialog).getByLabelText("Reason"), `  ${REJECTION.comments} `);
  await userEvent.click(send);
  expect(await within(dialog).findByRole("alert")).toHaveTextContent(
    "The database is not available.",
  );
  fails = false;
  await userEvent.click(send);
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(calls.findLast(({ method }) => method === "POST")?.body).toEqual({
    decision: "rejected",
    comments: REJECTION.comments,
    seen_updated_at: pending.updated_at,
  });
});

test("when the article changed, the reviewer is told, reads it again and then decides", async () => {
  const changed: Article = {
    ...pending,
    updated_at: "2026-12-02T10:45:00Z",
    body_markdown: "## Solution\n\nA safer way.",
  };
  let current = pending;
  const calls = mockApi({
    "GET /knowledge/articles/article-1": () => ({ body: current }),
    "POST /knowledge/articles/article-1/review": ({ body }: { body: unknown }) => {
      if ((body as { seen_updated_at: string }).seen_updated_at === changed.updated_at) {
        current = { ...approved, updated_at: "2026-12-02T11:00:00Z" };
        return { body: current };
      }
      current = changed;
      return failure(409, "ARTICLE_CHANGED", "This article has changed since you opened it.")();
    },
  });
  show(<ArticleView id="article-1" />, reviewer);
  await userEvent.click(await screen.findByRole("button", { name: "Reject" }));
  await userEvent.type(await screen.findByLabelText("Reason"), "Not safe.");
  await userEvent.click(screen.getByRole("button", { name: "Reject article" }));

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Your decision was not saved. This article has changed since you opened it.",
  );
  expect(await screen.findByText("A safer way.")).toBeVisible();
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(screen.getByRole("button", { name: "Approve" })).toBeDisabled();

  await userEvent.click(screen.getByRole("button", { name: "I have read it again" }));
  // The typed reason is still there, if the reviewer needs it.
  await userEvent.click(screen.getByRole("button", { name: "Reject" }));
  expect(await screen.findByLabelText("Reason")).toHaveValue("Not safe.");
  await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
  await userEvent.click(screen.getByRole("button", { name: "Approve" }));
  await userEvent.click(await screen.findByRole("button", { name: "Approve article" }));
  expect(await screen.findByText("The AI can use this article")).toBeVisible();
  expect(screen.queryByRole("alert")).toBeNull();
  expect(calls.filter(({ method }) => method === "POST")).toHaveLength(2);
});

test("when another reviewer was first, the page says so and shows the decision", async () => {
  let current = pending;
  mockApi({
    "GET /knowledge/articles/article-1": () => ({ body: current }),
    "POST /knowledge/articles/article-1/review": () => {
      current = approved;
      return failure(409, "INVALID_ARTICLE_STATUS", "This article is approved already.")();
    },
  });
  show(<ArticleView id="article-1" />, reviewer);
  await userEvent.click(await screen.findByRole("button", { name: "Approve" }));
  await userEvent.click(await screen.findByRole("button", { name: "Approve article" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("This article is approved already.");
  expect(screen.getByText("Knowledge-base approved")).toBeVisible();
  expect(screen.queryByRole("region", { name: "Your review" })).toBeNull();
});

test("a message about a refused decision gets the focus, so it is not missed", async () => {
  let current = pending;
  mockApi({
    "GET /knowledge/articles/article-1": () => ({ body: current }),
    "POST /knowledge/articles/article-1/review": () =>
      failure(409, "TICKET_REOPENED", "The ticket behind this article was reopened.")(),
  });
  const { unmount } = show(<ArticleView id="article-1" />, reviewer);
  await userEvent.click(await screen.findByRole("button", { name: "Approve" }));
  await userEvent.click(await screen.findByRole("button", { name: "Approve article" }));
  const stays = await screen.findByRole("alert");
  expect(stays).toHaveTextContent("The ticket behind this article was reopened.");
  await waitFor(() => expect(stays).toHaveFocus());
  expect(screen.getByRole("button", { name: "Reject" })).toBeEnabled();
  unmount();

  // Also when the buttons are gone, because someone else has decided.
  mockApi({
    "GET /knowledge/articles/article-1": () => ({ body: current }),
    "POST /knowledge/articles/article-1/review": () => {
      current = approved;
      return failure(409, "INVALID_ARTICLE_STATUS", "This article is approved already.")();
    },
  });
  show(<ArticleView id="article-1" />, reviewer);
  await userEvent.click(await screen.findByRole("button", { name: "Approve" }));
  await userEvent.click(await screen.findByRole("button", { name: "Approve article" }));
  const alone = await screen.findByRole("alert");
  await waitFor(() => expect(alone).toHaveFocus());
});

const REASON = "Explain which cache, and name the command.";

test.each([
  ["another reviewer approved it", { body: approved }],
  ["it is a draft again", failure(404, "NOT_FOUND", "Not found.")()],
])("a typed reason stays on the page when %s", async (_, later) => {
  let current: { status?: number; body: unknown } = { body: pending };
  mockApi({ "GET /knowledge/articles/article-1": () => current });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  show(<ArticleView id="article-1" />, reviewer, client);
  await userEvent.click(await screen.findByRole("button", { name: "Reject" }));
  await fill(await screen.findByLabelText("Reason"), REASON);
  // The page reads the article again by itself.
  current = later;
  await act(() => client.invalidateQueries());
  const unsent = await screen.findByLabelText("Your reason was not sent");
  expect(unsent).toHaveValue(REASON);
  expect(unsent).toHaveAttribute("readonly");
  expect(screen.getByRole("alert")).toHaveTextContent("no longer waits for your decision");
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("a reason that was refused stays, and one that was sent does not", async () => {
  let current: Article = pending;
  let isFirst = false;
  mockApi({
    "GET /knowledge/articles/article-1": () => ({ body: current }),
    "POST /knowledge/articles/article-1/review": () => {
      current = isFirst
        ? { ...pending, status: "rejected", reviews: [REJECTION], allowed_actions: [] }
        : approved;
      return isFirst
        ? { body: current }
        : failure(409, "INVALID_ARTICLE_STATUS", "This article is approved already.")();
    },
  });
  const reject = async () => {
    await userEvent.click(await screen.findByRole("button", { name: "Reject" }));
    await fill(await screen.findByLabelText("Reason"), REASON);
    await userEvent.click(screen.getByRole("button", { name: "Reject article" }));
  };
  const { unmount } = show(<ArticleView id="article-1" />, reviewer);
  await reject();
  expect(await screen.findByLabelText("Your reason was not sent")).toHaveValue(REASON);
  expect(screen.getByText(/Your decision was not saved/)).toBeVisible();
  unmount();

  current = pending;
  isFirst = true;
  show(<ArticleView id="article-1" />, reviewer);
  await reject();
  expect(await screen.findByRole("region", { name: "Review history" })).toBeVisible();
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(screen.queryByLabelText("Your reason was not sent")).toBeNull();
});

test("a reviewer can read the text exactly as the AI gets it, and readers see no such part", async () => {
  const body = "See [the wiki](https://wiki.example/jane-doe).\n\n```bash token=1234\nls\n```";
  mockApi({ "GET /knowledge/articles/article-1": { ...pending, body_markdown: body } });
  const { unmount } = show(<ArticleView id="article-1" />, reviewer);
  expect(await screen.findByRole("note")).toHaveTextContent("Open “Text as written”");
  const part = screen.getByText("Text as written").closest("details")!;
  expect(part).not.toHaveAttribute("open");
  expect(part.querySelector("pre")?.textContent).toBe(body);
  unmount();

  mockApi({ "GET /knowledge/articles/article-1": { ...approved, search_state: null } });
  show(<ArticleView id="article-1" />, junior);
  await screen.findByRole("article");
  expect(screen.queryByText("Text as written")).toBeNull();
});

test("the author's open page shows the decision without loading it again", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    let current: Article = { ...pending, allowed_actions: [] };
    mockApi({ "GET /knowledge/articles/article-1": () => ({ body: current }) });
    show(<ArticleView id="article-1" />, mentor);
    expect(await screen.findByText("Waiting for review")).toBeVisible();
    current = { ...pending, status: "rejected", reviews: [REJECTION], allowed_actions: ["edit"] };
    await vi.advanceTimersByTimeAsync(15_100);
    expect(await screen.findByText("Remove the name of the customer.")).toBeVisible();
    expect(screen.getByRole("link", { name: "Edit" })).toBeVisible();
  } finally {
    vi.useRealTimers();
  }
});

test("the page follows an article until the AI can use it", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    let current: Article = { ...approved, search_state: "preparing" };
    const calls = mockApi({ "GET /knowledge/articles/article-1": () => ({ body: current }) });
    show(<ArticleView id="article-1" />, mentor);
    expect(await screen.findByText("Being prepared for the AI")).toBeVisible();
    current = approved;
    await vi.advanceTimersByTimeAsync(3_100);
    expect(await screen.findByText("The AI can use this article")).toBeVisible();
    const asked = calls.length;
    await vi.advanceTimersByTimeAsync(10_000);
    expect(calls).toHaveLength(asked);
  } finally {
    vi.useRealTimers();
  }
});

test("only a reviewer can try a failed preparation again", async () => {
  const failed: Article = { ...approved, search_state: "failed" };
  mockApi({ "GET /knowledge/articles/article-1": failed });
  const { unmount } = show(<ArticleView id="article-1" />, mentor);
  expect(await screen.findByText("Could not be prepared")).toBeVisible();
  expect(screen.getByRole("status")).toHaveTextContent("A reviewer can try it again.");
  expect(screen.queryByRole("button")).toBeNull();
  unmount();

  let current: Article = { ...failed, allowed_actions: ["retry_indexing"] };
  mockApi({
    "GET /knowledge/articles/article-1": () => ({ body: current }),
    "POST /knowledge/articles/article-1/retry-indexing": () => {
      current = { ...approved, search_state: "preparing" };
      return { body: current };
    },
  });
  show(<ArticleView id="article-1" />, reviewer);
  await userEvent.click(await screen.findByRole("button", { name: "Try again" }));
  expect(await screen.findByText("Being prepared for the AI")).toBeVisible();
});

test("loading, a problem and a closed article each have their own state", async () => {
  mockApi({ "GET /knowledge/articles/article-1": failure(404, "NOT_FOUND", "Not found.") });
  const first = show(<ArticleView id="article-1" />, junior);
  expect(screen.getByRole("status")).toHaveTextContent("Loading");
  expect(await screen.findByText("This article is not available to you")).toBeVisible();
  expect(
    screen.getByText("It does not exist, is no longer in use, or is not shared with you."),
  ).toBeVisible();
  expect(screen.getByRole("link", { name: "Go to the knowledge base" })).toHaveAttribute(
    "href",
    "/articles",
  );
  first.unmount();

  let works = false;
  mockApi({
    "GET /knowledge/articles/article-1": () =>
      works ? { body: approved } : failure(500, "INTERNAL_ERROR", "Something went wrong.")(),
  });
  show(<ArticleView id="article-1" />, junior);
  expect(await screen.findByRole("alert")).toHaveTextContent("Something went wrong.");
  works = true;
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("heading", { name: ticket.title })).toBeVisible();
});

test("an article that was open a moment ago is read again, so its new status shows", async () => {
  // Found in the browser: the author sent it again within the 5 seconds that a copy counts as new.
  const client = new QueryClient({ defaultOptions: { queries: { staleTime: 5_000 } } });
  const rejected: Article = {
    ...pending,
    status: "rejected",
    reviews: [REJECTION],
    allowed_actions: [],
  };
  client.setQueryData(["articles", "one", draft.id], rejected);
  mockApi({ "GET /knowledge/articles/article-1": pending });
  show(<ArticleView id={draft.id} />, reviewer, client);
  expect(await screen.findByRole("button", { name: "Approve" })).toBeEnabled();
});

// --- The list ------------------------------------------------------------------------------------

const NO_TOPICS: ArticleTopics = { total: 0, categories: [], tags: [] };

/** Opens the page at one of the lists, as a link from another page does. */
function showList(view: "mine" | "review", user: Me) {
  goTo(`/articles?view=${view}`);
  return show(<ArticleListView />, user);
}

test("a mentor sees their own articles in every status", async () => {
  const calls = mockApi({
    "GET /knowledge/articles": {
      items: [row, { ...row, id: "article-2", title: "Protect a branch", status: "rejected" }],
      total: 2,
    },
  });
  showList("mine", mentor);
  const list = await screen.findByRole("list", { name: "My articles" });
  const [first, second] = within(list).getAllByRole("link");
  expect(first).toHaveAttribute("href", "/articles/article-1");
  expect(first).toHaveTextContent("Undo a commit");
  expect(first).toHaveTextContent("Draft");
  // Nothing is said about the owner and the readers while these are the author and everyone.
  expect(first).toHaveTextContent("by Meera Iyer · Version control · created 2 Dec 2026");
  expect(second).toHaveTextContent("Rejected");
  expect(screen.getByRole("tab", { name: "My articles" })).toHaveAttribute("aria-selected", "true");
  expect(calls[0].path).toBe("/knowledge/articles?view=mine&limit=20&offset=0");
});

test("a row names the owner and the readers when these are not the author and everyone", async () => {
  mockApi({
    "GET /knowledge/articles": {
      items: [
        { ...row, owner: reviewerPerson, access: PAYMENTS_ONLY },
        { ...row, id: "article-2", title: "Protect a branch", access: NOBODY },
      ],
      total: 2,
    },
  });
  showList("mine", mentor);
  expect(await screen.findByRole("link", { name: /Undo a commit/ })).toHaveTextContent(
    "by Meera Iyer · owner Priya Nair · Version control · only for the team Payments · created",
  );
  expect(screen.getByRole("link", { name: /Protect a branch/ })).toHaveTextContent(
    "by Meera Iyer · Version control · for nobody yet · created",
  );
});

test("a reviewer sees how many articles wait, and opens them one page at a time", async () => {
  const calls = mockApi({
    "GET /knowledge/articles": ({ path }: { path: string }) => ({
      body: path.includes("view=review")
        ? { items: [{ ...row, status: "pending_review" }], total: 21 }
        : { items: [], total: 0 },
    }),
    "GET /knowledge/articles/topics": NO_TOPICS,
  });
  show(<ArticleListView />, reviewer);
  const tab = await screen.findByRole("tab", { name: "To review (21)" });
  await userEvent.click(tab);
  const list = await screen.findByRole("list", { name: "Articles to review" });
  expect(list).toHaveTextContent("Waiting for review");
  expect(tab).toHaveAttribute("aria-selected", "true");
  await userEvent.click(screen.getByRole("button", { name: "Next" }));
  await waitFor(() =>
    expect(calls.map(({ path }) => path)).toContain(
      "/knowledge/articles?view=review&limit=20&offset=20",
    ),
  );
  await userEvent.click(screen.getByRole("tab", { name: "My articles" }));
  // Reviewers write articles too, only not from tickets.
  expect(await screen.findByText("You have no articles yet")).toBeVisible();
  expect(screen.getByText(/Choose “New article” to write one\./)).toBeVisible();
  expect(screen.queryByRole("link", { name: "Go to the mentor queue" })).toBeNull();
  expect(screen.getByRole("link", { name: "New article" })).toHaveAttribute(
    "href",
    "/articles/new",
  );
});

test("the lists say what to do when they are empty or cannot be loaded", async () => {
  mockApi({ "GET /knowledge/articles": { items: [], total: 0 } });
  const first = showList("mine", mentor);
  expect(await screen.findByText("You have no articles yet")).toBeVisible();
  expect(
    screen.getByText(/Open a ticket that you resolved .* Or choose “New article”/),
  ).toBeVisible();
  expect(screen.getByRole("link", { name: "Go to the mentor queue" })).toBeVisible();
  expect(screen.getByRole("link", { name: "New article" })).toBeVisible();
  first.unmount();
  const second = showList("review", reviewer);
  expect(await screen.findByText("Nothing waits for a review")).toBeVisible();
  second.unmount();

  mockApi({ "GET /knowledge/articles": failure(500, "INTERNAL_ERROR", "Something went wrong.") });
  showList("mine", mentor);
  expect(await screen.findByRole("alert")).toHaveTextContent("Something went wrong.");
  expect(screen.getByRole("button", { name: "Try again" })).toBeVisible();
});

test("everyone finds the page in the menu, and each role sees only its own lists", () => {
  mockApi({
    "GET /ai/status": { mode: "live" },
    "GET /knowledge/articles": { items: [], total: 0 },
    "GET /knowledge/articles/topics": NO_TOPICS,
  });
  const admin: Me = { ...mentor, permissions: ["articles.propose", "knowledge.manage"] };
  const all = ["Approved articles", "My articles", "To review", "Reported", "Archived"];
  for (const [user, tabs] of [
    [junior, []],
    [mentor, ["Approved articles", "My articles"]],
    [admin, ["Approved articles", "My articles", "Archived"]],
    [reviewer, all],
  ] as const) {
    const { unmount } = show(
      <AppShell>
        <ArticleListView />
      </AppShell>,
      user,
    );
    const menu = screen.getByRole("navigation", { name: "Main" });
    expect(within(menu).getByRole("link", { name: "Knowledge base" })).toHaveAttribute(
      "href",
      "/articles",
    );
    expect(screen.getByRole("heading", { name: "Knowledge base", level: 1 })).toBeVisible();
    expect(screen.queryAllByRole("tab").map((tab) => tab.textContent)).toEqual(tabs);
    // Only who may write an article is offered to write one.
    expect(screen.queryByRole("link", { name: "New article" }) !== null).toBe(user !== junior);
    unmount();
  }
});

// --- Sources of an AI answer ---------------------------------------------------------------------

const fromArticle = {
  citation_number: 2,
  article_id: "article-1",
  source_title: "Undo a commit",
  page_or_section: "Solution",
  excerpt: "Run git revert.",
};
const fromDocument = { ...answer.sources[0], source_id: "source-1" };

function showAnswer(sources: Message["sources"]) {
  return show(<AIAnswer answer={{ ...answer, sources }} />);
}

test("a source that is an approved article says so and opens the article", async () => {
  showAnswer([fromDocument, fromArticle]);
  const chips = within(screen.getByRole("region", { name: "Sources" })).getAllByRole("button");
  expect(chips[0]).not.toHaveTextContent("Knowledge-base approved");
  expect(chips[1]).toHaveTextContent("Knowledge-base approved");

  await userEvent.click(chips[1]);
  const panel = await screen.findByRole("dialog", { name: "Sources for this answer" });
  expect(panel).toHaveAccessibleDescription(
    "The passages from company documents and approved articles that the AI used, word for word.",
  );
  const [document, article] = within(panel).getAllByRole("listitem");
  expect(document).not.toHaveTextContent("Knowledge-base approved");
  expect(
    within(document).getByRole("button", { name: "Open the document Git Workflow" }),
  ).toBeVisible();
  expect(article).toHaveTextContent("Knowledge-base approved");
  expect(
    within(article).getByRole("link", { name: "Open the article Undo a commit" }),
  ).toHaveAttribute("href", "/articles/article-1");
  expect(within(article).queryByRole("button")).toBeNull();
});

test("the source panel names only the kinds of sources it holds", async () => {
  const { unmount } = showAnswer([fromArticle]);
  await userEvent.click(screen.getByRole("button", { name: /Undo a commit/ }));
  expect(await screen.findByRole("dialog")).toHaveAccessibleDescription(
    "The passages from approved articles that the AI used, word for word.",
  );
  unmount();
  showAnswer([fromDocument]);
  await userEvent.click(screen.getByRole("button", { name: /Git Workflow/ }));
  expect(await screen.findByRole("dialog")).toHaveAccessibleDescription(
    "The passages from company documents that the AI used, word for word.",
  );
});

test("an answer that used an article is not called supported by documents", () => {
  const { unmount } = showAnswer([fromArticle]);
  expect(screen.getByRole("article")).toHaveTextContent("Supported by company sources");
  expect(screen.getByRole("article")).not.toHaveTextContent("Supported by company documents");
  unmount();
  showAnswer([fromDocument]);
  expect(screen.getByRole("article")).toHaveTextContent("Supported by company documents");
});

test("a copied answer also names the approved article", () => {
  expect(answerAsText({ ...answer, sources: [fromDocument, fromArticle] })).toContain(
    "[S1] Git Workflow, Undoing a commit\n[S2] Undo a commit (Knowledge-base approved), Solution",
  );
});

test("the mentor sees the label when comparing the AI answer with the resolution", async () => {
  const [asked, replied] = ticket.shared_context!.messages;
  ticketPage({
    allowed_actions: ["review_answer"],
    answer_reviews: [],
    shared_context: {
      messages: [
        asked,
        { ...replied, answer: { ...answer, sources: [fromDocument, fromArticle] } },
      ],
    },
  });
  show(<TicketView id="ticket-1" />, mentor);
  await userEvent.click(await screen.findByRole("button", { name: "Start review" }));
  const compared = screen.getByRole("region", { name: "AI answer and its sources" });
  const [first, second] = within(compared).getAllByRole("listitem");
  expect(first).not.toHaveTextContent("Knowledge-base approved");
  expect(second).toHaveTextContent("Knowledge-base approved");
});
