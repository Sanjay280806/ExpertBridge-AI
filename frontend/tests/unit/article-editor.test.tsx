import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test } from "vitest";

import { Toaster } from "@/components/ui/sonner";
import { EMPTY } from "@/features/articles/article-form";
import { EditArticleView, NewArticleView } from "@/features/articles/editor-pages";
import { articleFromTicket } from "@/features/articles/from-ticket";
import type { Article, ArticleChange, Me } from "@/types/api";

import {
  approved,
  CORRECTION,
  draft,
  GIT,
  GUIDE,
  mentorPerson,
  OPTIONS,
  PAYMENTS,
  PAYMENTS_ONLY,
  pending,
  PLATFORM,
  RESOLUTION,
  resolved,
  review,
  reviewerPerson,
  RULES,
  sentTo,
  SUMMARY,
} from "./article-fixtures";
import { answer, failure, fill, mentor, mockApi, reviewer, show, ticket } from "./helpers";
import { routerPush } from "./setup";

// Slices 4.1 and 4.2: writing an article, from a resolved ticket or without one.

beforeEach(() => routerPush.mockClear());

const everyone = { scope: "organisation", team_ids: [], roles: [] };

// --- The first text of an article ----------------------------------------------------------------

test("the article starts from the resolution and the latest correction of each answer", () => {
  const started = articleFromTicket({
    ...resolved,
    answer_reviews: [
      review,
      { ...review, id: "older", corrected_answer: "An older correction." },
      { ...review, id: "other", message_id: "answer-2", corrected_answer: "Protect the branch." },
      // The latest verdict on this answer is "correct", so the earlier correction is out of date.
      { ...review, id: "good", message_id: "answer-3", verdict: "correct", corrected_answer: null },
      { ...review, id: "bad", message_id: "answer-3", corrected_answer: "Out of date." },
    ],
  });
  expect(started).toEqual({
    title: "Cannot undo a commit",
    summary: "",
    category_id: GIT.id,
    tags: "git, undo",
    // The author looks after it, everyone can read it, and no document is added by itself.
    owner_user_id: "",
    access: everyone,
    related_documents: [],
    change_summary: "",
    body_markdown: [
      `## Solution\n\n${RESOLUTION}`,
      `## Corrected answer 1\n\n${CORRECTION}`,
      "## Corrected answer 2\n\nProtect the branch.",
    ].join("\n\n"),
  });
});

test("nothing private from the ticket is copied into the article", () => {
  const text = JSON.stringify(articleFromTicket(resolved));
  expect(text).toContain(CORRECTION);
  for (const secret of [
    "Northwind",
    "laptop",
    "Arun",
    "Lena",
    "Sam",
    "Meera",
    ticket.ticket_number,
    answer.content,
  ]) {
    expect(text).not.toContain(secret);
  }
});

test("commands and paths from the resolution look the same in the article", async () => {
  const written = [
    "[ERROR]: E1234",
    String.raw`Open \\files01\share\tools.`,
    "Delete src/*.ts and test/*.ts.",
  ];
  newArticle({ "GET /tickets/ticket-1": { ...resolved, resolution_summary: written.join("\n") } });
  await userEvent.click(await screen.findByRole("tab", { name: "Preview" }));
  const preview = screen.getByRole("tabpanel", { name: "Preview" });
  for (const line of written) expect(preview.textContent).toContain(line);
});

test("a ticket without corrections or category gives only the solution", () => {
  expect(
    articleFromTicket({
      ...resolved,
      category: null,
      tags: [],
      answer_reviews: [{ ...review, corrected_answer: RESOLUTION }],
    }),
  ).toEqual({ ...EMPTY, title: ticket.title, body_markdown: `## Solution\n\n${RESOLUTION}` });
  expect(articleFromTicket({ ...resolved, resolution_summary: null, answer_reviews: [] })).toEqual({
    ...EMPTY,
    title: ticket.title,
    category_id: GIT.id,
    tags: "git, undo",
  });
});

// --- The editor, from a ticket -------------------------------------------------------------------

type Routes = Parameters<typeof mockApi>[0];

/** The editor for the resolved ticket, or with `ticketId: undefined` an empty one. */
function newArticle(more: Routes = {}, user: Me = mentor, ticketId?: string | null) {
  const calls = mockApi({
    "GET /tickets/ticket-1": resolved,
    "GET /knowledge/articles/form-options": OPTIONS,
    "POST /knowledge/articles": () => ({ status: 201, body: draft }),
    ...more,
  });
  show(
    <>
      <NewArticleView ticketId={ticketId === null ? undefined : "ticket-1"} />
      <Toaster />
    </>,
    user,
  );
  return calls;
}

/** The editor for an article that exists. It answers every save with `saved`. */
function editArticle(article: Article, more: Routes = {}, user: Me = mentor) {
  const calls = mockApi({
    "GET /knowledge/articles/article-1": article,
    "GET /knowledge/articles/form-options": OPTIONS,
    "PATCH /knowledge/articles/article-1": draft,
    ...more,
  });
  show(<EditArticleView id="article-1" />, user);
  return calls;
}

const bodyOf = (calls: ReturnType<typeof mockApi>, method: string) =>
  calls.findLast((call) => call.method === method)?.body as Record<string, unknown> | undefined;
const save = () => userEvent.click(screen.getByRole("button", { name: "Save draft" }));
const submit = () =>
  userEvent.click(screen.getByRole("button", { name: "Save and submit for review" }));
const SUBMIT = "POST /knowledge/articles/article-1/submit-review";

test("the editor is filled in from the ticket and reminds to remove private details", async () => {
  newArticle();
  const form = await screen.findByRole("form", { name: "Article" });
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Propose an article");
  expect(within(form).getByRole("note")).toHaveTextContent(
    "Remove names, customer data, passwords and other confidential details. Everyone in the company can read an approved article.",
  );
  // The title and the tags are the employee's own words, so the mentor is told to check them.
  expect(
    screen.getByText(
      /The title and the tags are in the employee’s own words, .* names and customers/,
    ),
  ).toBeVisible();
  expect(within(form).getByLabelText("Title")).toHaveValue(ticket.title);
  expect(within(form).getByLabelText("Tags (optional)")).toHaveValue("git, undo");
  expect(within(form).getByLabelText("Summary")).toHaveValue("");
  expect(within(form).getByLabelText("Summary")).toHaveAccessibleDescription(/One or two sentence/);
  expect(within(form).getByLabelText("Article text")).toHaveValue(
    `## Solution\n\n${RESOLUTION}\n\n## Corrected answer\n\n${CORRECTION}`,
  );
  const category = within(form).getByLabelText("Category (optional)");
  await waitFor(() => expect(within(category).getAllByRole("option")).toHaveLength(3));
  expect(category).toHaveValue(GIT.id);
  expect(within(form).getByLabelText("Who can read it")).toHaveDisplayValue(
    "Everyone in the organisation",
  );
  expect(within(form).getByLabelText("Owner")).toHaveDisplayValue("Meera Iyer (author)");
  // A new tab, because this one holds the text.
  const source = within(form).getByRole("link", { name: /^Ticket EB-000001/ });
  expect(source).toHaveAttribute("href", "/tickets/ticket-1");
  expect(source).toHaveAttribute("target", "_blank");
  expect(within(form).getByRole("link", { name: "Cancel" })).toHaveAttribute(
    "href",
    "/tickets/ticket-1",
  );
});

test("a ticket without tags is not said to have some", async () => {
  newArticle({ "GET /tickets/ticket-1": { ...resolved, tags: [] } });
  expect(await screen.findByText(/^The title is in the employee’s own words/)).toBeVisible();
  expect(screen.getByLabelText("Tags (optional)")).toHaveValue("");
});

test("the preview shows headings, and every line of the text", async () => {
  newArticle();
  await userEvent.click(await screen.findByRole("tab", { name: "Preview" }));
  const preview = screen.getByRole("tabpanel", { name: "Preview" });
  expect(within(preview).getByRole("heading", { name: "Solution" })).toBeInTheDocument();
  expect(within(preview).getByText("git revert <commit>").tagName).toBe("CODE");
  expect(within(preview).getByText(/Then push the branch/).textContent).toContain("\n");
  await userEvent.click(screen.getByRole("tab", { name: "Write" }));
  expect(screen.getByLabelText("Article text")).toBeVisible();
});

test("the limits are checked at each field before anything is sent", async () => {
  const calls = newArticle();
  const form = await screen.findByRole("form", { name: "Article" });
  const title = within(form).getByLabelText("Title");
  const summary = within(form).getByLabelText("Summary");
  const body = within(form).getByLabelText("Article text");
  await userEvent.clear(title);
  await userEvent.type(title, "  ab ");
  await userEvent.type(summary, "Too short");
  await userEvent.clear(body);
  // A problem in the text opens the text again, where it can be fixed.
  await userEvent.click(within(form).getByRole("tab", { name: "Preview" }));
  expect(within(form).getByText("Nothing to show yet. Write the article first.")).toBeVisible();
  await save();
  expect(await within(form).findByText("Write a title of at least 3 characters")).toBeVisible();
  expect(within(form).getByText("Write a summary of at least 10 characters")).toBeVisible();
  expect(within(form).getByText("Write an article of at least 20 characters")).toBeVisible();
  expect(title).toHaveAttribute("aria-invalid", "true");
  expect(body).toBeVisible();

  for (const [field, length, message] of [
    [title, 201, "Keep the title within 200 characters"],
    [summary, 501, "Keep the summary within 500 characters"],
    [body, 20_001, "Keep the article within 20,000 characters"],
  ] as const) {
    await fill(field, "x".repeat(length));
    expect(await within(form).findByText(message)).toBeVisible();
  }
  await submit();
  expect(sentTo(calls)).toEqual([]);
});

test("the first field with a problem gets the focus, in the order of the page", async () => {
  newArticle();
  const title = await screen.findByLabelText("Title");
  await userEvent.clear(title);
  await userEvent.type(screen.getByLabelText("Tags (optional)"), ", a, b, c, d");
  await save();
  expect(await screen.findByText("Use at most 5 tags")).toBeVisible();
  expect(title).toHaveFocus();
});

test("tags have the same limits as on a ticket", async () => {
  const calls = newArticle();
  await fill(await screen.findByLabelText("Summary"), SUMMARY);
  const tags = screen.getByLabelText("Tags (optional)");
  expect(tags).toHaveAccessibleDescription("Up to 5 words, separated by commas.");
  const write = async (text: string) => {
    await fill(tags, text);
    await save();
  };
  await write("a, b, c, d, e, f");
  expect(await screen.findByText("Use at most 5 tags")).toBeVisible();
  expect(tags).toHaveAttribute("aria-invalid", "true");
  await write(`git, ${"x".repeat(31)}`);
  expect(await screen.findByText("Keep each tag within 30 characters")).toBeVisible();
  expect(sentTo(calls)).toEqual([]);

  await write(`Docker, #CI, docker, ${"x".repeat(30)}`);
  await waitFor(() => expect(bodyOf(calls, "POST")).toBeDefined());
  expect(bodyOf(calls, "POST")?.tags).toEqual(["docker", "ci", "x".repeat(30)]);
});

test("a draft is saved with trimmed text, and the article opens", async () => {
  const calls = newArticle();
  await fill(await screen.findByLabelText("Summary"), `  ${SUMMARY}  `);
  await screen.findByRole("option", { name: "Databases" });
  await userEvent.selectOptions(screen.getByLabelText("Category (optional)"), "No category");
  await save();
  await waitFor(() => expect(routerPush).toHaveBeenCalledWith("/articles/article-1"));
  expect(await screen.findByText("Draft saved")).toBeInTheDocument();
  expect(sentTo(calls)).toEqual(["POST /knowledge/articles"]);
  expect(bodyOf(calls, "POST")).toEqual({
    source_ticket_id: "ticket-1",
    title: ticket.title,
    summary: SUMMARY,
    category_id: null,
    tags: ["git", "undo"],
    body_markdown: articleFromTicket(resolved).body_markdown,
    owner_user_id: null,
    related_source_ids: [],
    access: everyone,
    change_summary: null,
  });
});

test("save and submit sends the saved article for review", async () => {
  const calls = newArticle({
    "POST /knowledge/articles/article-1/submit-review": { ...pending, allowed_actions: [] },
  });
  await fill(await screen.findByLabelText("Summary"), SUMMARY);
  await submit();
  await waitFor(() => expect(routerPush).toHaveBeenCalledWith("/articles/article-1"));
  expect(await screen.findByText("Article sent for review")).toBeInTheDocument();
  expect(sentTo(calls)).toEqual([
    "POST /knowledge/articles",
    "POST /knowledge/articles/article-1/submit-review",
  ]);
  // Exactly the article that was saved, in case somebody changes it in between.
  expect(bodyOf(calls, "POST")).toEqual({ seen_updated_at: draft.updated_at });
});

test("when only submitting fails, the draft stays and no second article is written", async () => {
  const first: Article = {
    ...draft,
    tags: ["git", "undo"],
    owner: reviewerPerson,
    access: PAYMENTS_ONLY,
    body_markdown: articleFromTicket(resolved).body_markdown,
  };
  let created = false;
  let fails = true;
  const calls = newArticle({
    // As in the real app: after the first save, the ticket has an article.
    "GET /tickets/ticket-1": () => ({
      body: created
        ? { ...resolved, allowed_actions: [], article: { ...draft, status: "draft" } }
        : resolved,
    }),
    "POST /knowledge/articles": () => {
      created = true;
      return { status: 201, body: first };
    },
    "PATCH /knowledge/articles/article-1": first,
    "POST /knowledge/articles/article-1/submit-review": () =>
      fails
        ? failure(503, "UNAVAILABLE", "The database is not available.")()
        : { body: { ...pending, allowed_actions: [] } },
  });
  await fill(await screen.findByLabelText("Summary"), SUMMARY);
  await userEvent.selectOptions(screen.getByLabelText("Who can read it"), "Selected teams");
  await userEvent.click(await screen.findByRole("checkbox", { name: /^Payments/ }));
  await userEvent.selectOptions(screen.getByLabelText("Owner"), "Priya Nair, Team lead");
  await submit();

  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("Your draft is saved, but it was not sent for review.");
  expect(alert).toHaveTextContent("The database is not available.");
  expect(within(alert).getByRole("link", { name: "open the saved article" })).toHaveAttribute(
    "href",
    "/articles/article-1",
  );
  expect(routerPush).not.toHaveBeenCalled();
  // The ticket was read again and has an article now, but the editor and everything in it stay.
  expect(screen.getByLabelText("Summary")).toHaveValue(SUMMARY);
  expect(screen.getByLabelText("Tags (optional)")).toHaveValue("git, undo");
  expect(screen.getByLabelText("Who can read it")).toHaveDisplayValue("Selected teams");
  expect(screen.getByRole("checkbox", { name: /^Payments/ })).toBeChecked();
  expect(screen.getByLabelText("Owner")).toHaveDisplayValue("Priya Nair, Team lead");

  // Trying again without a change only submits; a change is saved into the same article first.
  await submit();
  await waitFor(() => expect(sentTo(calls)).toHaveLength(3));
  await screen.findByRole("alert");
  fails = false;
  await userEvent.type(screen.getByLabelText("Title"), " safely");
  await submit();
  await waitFor(() => expect(routerPush).toHaveBeenCalledWith("/articles/article-1"));
  expect(screen.queryByRole("alert")).toBeNull();
  const submitted = "POST /knowledge/articles/article-1/submit-review";
  expect(sentTo(calls)).toEqual([
    "POST /knowledge/articles",
    submitted,
    submitted,
    "PATCH /knowledge/articles/article-1",
    submitted,
  ]);
  expect(bodyOf(calls, "PATCH")).toEqual({
    title: `${ticket.title} safely`,
    summary: SUMMARY,
    category_id: GIT.id,
    tags: ["git", "undo"],
    body_markdown: articleFromTicket(resolved).body_markdown,
    owner_user_id: reviewer.id,
    related_source_ids: [],
    access: { scope: "team", team_ids: [PAYMENTS.id], roles: [] },
    change_summary: null,
    // Of the copy that the first save answered with.
    seen_updated_at: draft.updated_at,
    seen_source_ids: [],
  });
});

test("a refused save keeps the text, and shows a problem at its field", async () => {
  const message = "Choose one of the listed categories.";
  newArticle({
    "POST /knowledge/articles": () => ({
      status: 422,
      body: {
        error: {
          code: "UNKNOWN_CATEGORY",
          message,
          details: [{ field: "category_id", message: "This category is not offered any more." }],
        },
      },
    }),
  });
  await fill(await screen.findByLabelText("Summary"), SUMMARY);
  await save();
  expect(await screen.findByText(message)).toBeVisible();
  expect(screen.getByLabelText("Category (optional)")).toHaveAccessibleDescription(
    "This category is not offered any more.",
  );
  expect(screen.getByLabelText("Summary")).toHaveValue(SUMMARY);
  expect(routerPush).not.toHaveBeenCalled();

  // Another choice answers the problem.
  await screen.findByRole("option", { name: "Databases" });
  await userEvent.selectOptions(screen.getByLabelText("Category (optional)"), "Databases");
  await waitFor(() =>
    expect(screen.queryByText("This category is not offered any more.")).toBeNull(),
  );
});

test("the API names a part of a field, and the problem is shown at the whole field", async () => {
  newArticle({
    "POST /knowledge/articles": () => ({
      status: 422,
      body: {
        error: {
          code: "VALIDATION_ERROR",
          message: "Please check the marked fields.",
          details: [
            { field: "body_markdown", message: "About the text." },
            { field: "tags.0", message: "About the tags." },
            { field: "owner_user_id", message: "About the owner." },
            { field: "related_source_ids.1", message: "About the documents." },
            { field: "access.team_ids", message: "About the readers." },
            { field: "toString", message: "About nothing in this form." },
          ],
        },
      },
    }),
  });
  await fill(await screen.findByLabelText("Summary"), SUMMARY);
  await userEvent.click(screen.getByRole("tab", { name: "Preview" }));
  await save();
  expect(await screen.findByText("Please check the marked fields.")).toBeVisible();
  const text = screen.getByLabelText("Article text");
  expect(text).toBeVisible();
  for (const [field, problem] of [
    [text, "About the text."],
    [screen.getByLabelText("Tags (optional)"), "About the tags."],
    [screen.getByLabelText("Owner"), "About the owner."],
    [screen.getByRole("group", { name: "Related documents (optional)" }), "About the documents."],
    [screen.getByLabelText("Who can read it"), "About the readers."],
  ] as const) {
    expect(field).toHaveAccessibleDescription(expect.stringContaining(problem));
  }
  expect(screen.queryByText("About nothing in this form.")).toBeNull();
});

test("when the ticket has an article by now, the text stays and the article can be opened", async () => {
  // For example after a save whose answer was lost, or one in another tab.
  let exists = false;
  const calls = newArticle({
    "GET /tickets/ticket-1": () => ({
      body: exists
        ? {
            ...resolved,
            allowed_actions: [],
            article: { id: "article-1", title: "Undo a commit", status: "draft" },
          }
        : resolved,
    }),
    "POST /knowledge/articles": () => {
      exists = true;
      return failure(409, "ARTICLE_EXISTS", "There is already an article from this ticket.")();
    },
  });
  await fill(await screen.findByLabelText("Summary"), SUMMARY);
  await save();
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("This ticket already has an article");
  const link = await within(alert).findByRole("link", { name: /^Undo a commit/ });
  expect(link).toHaveAttribute("href", "/articles/article-1");
  expect(link).toHaveAttribute("target", "_blank");
  expect(screen.getByLabelText("Summary")).toHaveValue(SUMMARY);
  expect(sentTo(calls)).toEqual(["POST /knowledge/articles"]);
});

test("when the article of the ticket is somebody else's, the page names whom to ask", async () => {
  let exists = false;
  const taken = { ...resolved, allowed_actions: [], article_owner: reviewerPerson };
  newArticle({
    "GET /tickets/ticket-1": () => ({ body: exists ? taken : resolved }),
    "POST /knowledge/articles": () => {
      exists = true;
      return failure(409, "ARTICLE_EXISTS", "There is already an article from this ticket.")();
    },
  });
  await fill(await screen.findByLabelText("Summary"), SUMMARY);
  await save();
  await waitFor(() =>
    expect(screen.getByRole("alert")).toHaveTextContent(
      "It is not open to you. Ask Priya Nair about it, and copy your text if you still need it.",
    ),
  );
  expect(screen.getByLabelText("Summary")).toHaveValue(SUMMARY);
});

test("leaving with unsaved changes warns, and not after saving", async () => {
  newArticle({
    "POST /knowledge/articles/article-1/submit-review": failure(503, "UNAVAILABLE", "Not now."),
  });
  const leaves = () => window.dispatchEvent(new Event("beforeunload", { cancelable: true }));
  const summary = await screen.findByLabelText("Summary");
  expect(leaves()).toBe(true);
  await fill(summary, SUMMARY);
  expect(leaves()).toBe(false);
  await submit();
  await screen.findByRole("alert");
  expect(leaves()).toBe(true);
  // A choice counts as a change too.
  await userEvent.selectOptions(screen.getByLabelText("Who can read it"), "Selected teams");
  expect(leaves()).toBe(false);
});

test("without a usable ticket there is a clear message and a way back", async () => {
  mockApi({ "GET /tickets/ticket-1": failure(404, "NOT_FOUND", "We could not find it.") });
  const first = show(<NewArticleView ticketId="ticket-1" />, mentor);
  expect(await screen.findByText("This ticket was not found")).toBeVisible();
  expect(screen.getByRole("link", { name: "Go to the knowledge base" })).toHaveAttribute(
    "href",
    "/articles",
  );
  first.unmount();

  mockApi({
    "GET /tickets/ticket-1": {
      ...resolved,
      allowed_actions: [],
      article: { id: "article-1", title: "Undo a commit", status: "draft" },
    },
  });
  const second = show(<NewArticleView ticketId="ticket-1" />, mentor);
  expect(await screen.findByText("This ticket already has an article")).toBeVisible();
  expect(screen.getByRole("link", { name: "Open the article" })).toHaveAttribute(
    "href",
    "/articles/article-1",
  );
  second.unmount();

  mockApi({
    "GET /tickets/ticket-1": { ...resolved, allowed_actions: [], article_owner: reviewerPerson },
  });
  const third = show(<NewArticleView ticketId="ticket-1" />, mentor);
  expect(await screen.findByText("This ticket already has an article")).toBeVisible();
  expect(
    screen.getByText(
      /Ask Priya Nair about it\. While it is a draft, or after it was rejected, its/,
    ),
  ).toBeVisible();
  expect(screen.queryByRole("link", { name: "Open the article" })).toBeNull();
  third.unmount();

  mockApi({ "GET /tickets/ticket-1": { ...resolved, allowed_actions: ["close"] } });
  show(<NewArticleView ticketId="ticket-1" />, mentor);
  expect(await screen.findByText("You cannot write an article from this ticket")).toBeVisible();
  expect(screen.getByRole("link", { name: "Back to the ticket" })).toHaveAttribute(
    "href",
    "/tickets/ticket-1",
  );
  expect(screen.queryByRole("form")).toBeNull();
});

// --- An article without a ticket -----------------------------------------------------------------

const BODY = "## When to use it\n\nBefore every release.";

async function writeText() {
  await fill(await screen.findByLabelText("Title"), "Check a release");
  await fill(screen.getByLabelText("Summary"), SUMMARY);
  await fill(screen.getByLabelText("Article text"), BODY);
}

test.each([
  ["a mentor", mentor, true],
  ["a reviewer", reviewer, false],
])("%s can start with an empty page", async (_, user, hasTickets) => {
  const calls = newArticle({}, user, null);
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("New article");
  // Only mentors have tickets that they resolved.
  expect(screen.queryByText(/open the ticket and choose “Propose article”/) !== null).toBe(
    hasTickets,
  );
  for (const name of ["Title", "Summary", "Article text", "Tags (optional)"]) {
    expect(screen.getByLabelText(name)).toHaveValue("");
  }
  expect(screen.getByLabelText("Owner")).toHaveDisplayValue(`${user.name} (author)`);
  expect(screen.queryByText("Written from")).toBeNull();
  expect(screen.getByRole("link", { name: "Cancel" })).toHaveAttribute("href", "/articles");

  await writeText();
  await save();
  await waitFor(() => expect(routerPush).toHaveBeenCalledWith("/articles/article-1"));
  expect(bodyOf(calls, "POST")).toEqual({
    source_ticket_id: null,
    title: "Check a release",
    summary: SUMMARY,
    category_id: null,
    tags: [],
    body_markdown: BODY,
    owner_user_id: null,
    related_source_ids: [],
    access: everyone,
    change_summary: null,
  });
  // No ticket was asked for.
  expect(calls.filter(({ path }) => path.startsWith("/tickets"))).toEqual([]);
});

test("a lost connection can hide a saved article, so the page says where to look", async () => {
  const calls = newArticle(
    { "POST /knowledge/articles": () => Promise.reject(new TypeError("Failed to fetch")) },
    mentor,
    null,
  );
  await writeText();
  await save();
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("The server could not be reached.");
  expect(alert).toHaveTextContent("so that you do not write it twice");
  const link = within(alert).getByRole("link", { name: /^your articles/ });
  // The page itself opens with the approved articles, and this one would be a draft.
  expect(link).toHaveAttribute("href", "/articles?view=mine");
  expect(link).toHaveAttribute("target", "_blank");
  expect(screen.getByLabelText("Article text")).toHaveValue(BODY);
  expect(sentTo(calls)).toEqual(["POST /knowledge/articles"]);
});

// --- Who can read it -----------------------------------------------------------------------------

test("an article can be for chosen teams, and the reminder follows the choice", async () => {
  const calls = newArticle();
  await fill(await screen.findByLabelText("Summary"), SUMMARY);
  const scope = screen.getByLabelText("Who can read it");
  expect(screen.queryByRole("group", { name: "Teams" })).toBeNull();

  await userEvent.selectOptions(scope, "Selected teams");
  expect(screen.getByRole("note")).toHaveTextContent(
    "The chosen teams can read an approved article. So can its author, its owner and reviewers.",
  );
  expect(screen.getByRole("note")).not.toHaveTextContent("Everyone");
  expect(scope).toHaveAccessibleDescription(
    /Only members of the chosen teams can read it and get answers from it\. .* Its author, its owner and reviewers can open it as well\./,
  );
  const teams = screen.getByRole("group", { name: "Teams" });
  expect(await within(teams).findAllByRole("checkbox")).toHaveLength(2);
  expect(screen.queryByRole("group", { name: "Roles" })).toBeNull();

  // Without a team it would be for nobody, so nothing is sent.
  await save();
  expect(await screen.findByRole("alert")).toHaveTextContent("Choose at least one team.");
  expect(scope).toHaveAttribute("aria-invalid", "true");
  expect(scope).toHaveFocus();
  expect(sentTo(calls)).toEqual([]);

  await userEvent.click(within(teams).getByRole("checkbox", { name: "Platform (Engineering)" }));
  await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  await save();
  await waitFor(() => expect(routerPush).toHaveBeenCalled());
  expect(bodyOf(calls, "POST")?.access).toEqual({
    scope: "team",
    team_ids: [PLATFORM.id],
    roles: [],
  });
});

test("Enter on a tick box does not save the article and leave the page", async () => {
  const calls = newArticle();
  await fill(await screen.findByLabelText("Summary"), SUMMARY);
  await userEvent.selectOptions(screen.getByLabelText("Who can read it"), "Selected teams");
  const team = await screen.findByRole("checkbox", { name: /^Payments/ });
  team.focus();
  await userEvent.keyboard(" {Enter}");
  expect(team).toBeChecked();
  // In a line of text it saves, as in every form. The tick box would have saved the old title.
  await userEvent.type(screen.getByLabelText("Title"), " safely{Enter}");
  await waitFor(() => expect(routerPush).toHaveBeenCalled());
  expect(sentTo(calls)).toEqual(["POST /knowledge/articles"]);
  expect(bodyOf(calls, "POST")?.title).toBe(`${ticket.title} safely`);
});

test.each([
  ["single people only", { ...PAYMENTS_ONLY, teams: [], people: 2 }],
  ["a team that does not exist any more", { ...PAYMENTS_ONLY, teams: [] }],
])("an article for %s can be changed as it is", async (_, access) => {
  const calls = editArticle({ ...draft, access });
  const scope = await screen.findByLabelText("Who can read it");
  expect(scope).toHaveDisplayValue("Selected teams");
  await userEvent.type(screen.getByLabelText("Summary"), " Safely.");
  // Another choice needs somebody, as always.
  await userEvent.selectOptions(scope, "Restricted group");
  await save();
  expect(await screen.findByRole("alert")).toHaveTextContent("Choose at least one team or role.");
  expect(sentTo(calls)).toEqual([]);

  await userEvent.selectOptions(scope, "Selected teams");
  await save();
  await waitFor(() => expect(routerPush).toHaveBeenCalled());
  expect(bodyOf(calls, "PATCH")?.access).toEqual({ scope: "team", team_ids: [], roles: [] });
});

test("a restricted group takes teams, roles or both", async () => {
  const calls = newArticle();
  await fill(await screen.findByLabelText("Summary"), SUMMARY);
  const scope = screen.getByLabelText("Who can read it");
  await userEvent.selectOptions(scope, "Restricted group");
  expect(screen.getByRole("note")).toHaveTextContent(
    "The chosen teams and roles can read an approved article. So can its author, its owner and reviewers.",
  );
  await save();
  expect(await screen.findByRole("alert")).toHaveTextContent("Choose at least one team or role.");

  await userEvent.click(await screen.findByRole("checkbox", { name: "Senior mentor" }));
  await userEvent.click(screen.getByRole("checkbox", { name: /^Payments/ }));
  // Another scope keeps what still fits: "Selected teams" has no roles.
  await userEvent.selectOptions(scope, "Selected teams");
  expect(screen.getByRole("checkbox", { name: /^Payments/ })).toBeChecked();
  await userEvent.selectOptions(scope, "Restricted group");
  expect(screen.getByRole("checkbox", { name: "Senior mentor" })).not.toBeChecked();
  await userEvent.click(screen.getByRole("checkbox", { name: "Senior mentor" }));
  await save();
  await waitFor(() => expect(routerPush).toHaveBeenCalled());
  expect(bodyOf(calls, "POST")?.access).toEqual({
    scope: "restricted",
    team_ids: [PAYMENTS.id],
    roles: ["mentor"],
  });
});

test("when the lists cannot be loaded, trying again loads them and saves nothing", async () => {
  let works = false;
  const calls = editArticle(
    { ...draft, access: { scope: "team", teams: [PAYMENTS], roles: [], people: 0 } },
    {
      "GET /knowledge/articles/form-options": () =>
        works ? { body: OPTIONS } : failure(500, "INTERNAL_ERROR", "Something went wrong.")(),
    },
  );
  expect(
    await screen.findByText("The lists of categories, teams and people could not be loaded."),
  ).toBeVisible();
  expect(screen.getByText("The teams could not be loaded.")).toBeVisible();
  // What the article has now is kept.
  expect(screen.getByLabelText("Category (optional)")).toHaveDisplayValue("Version control");
  works = true;
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("checkbox", { name: /^Payments/ })).toBeChecked();
  expect(screen.queryByText(/could not be loaded/)).toBeNull();
  expect(sentTo(calls)).toEqual([]);
});

// --- Related documents ---------------------------------------------------------------------------

const documentsOf = (calls: ReturnType<typeof mockApi>) =>
  calls.filter(({ path }) => path.startsWith("/knowledge/articles/documents"));
const openDocuments = async () =>
  userEvent.click(await screen.findByRole("button", { name: "Add documents" }));

test("documents are searched, added and removed, also with the keyboard", async () => {
  const calls = newArticle({
    "GET /knowledge/articles/documents": ({ path }: { path: string }) => ({
      body: path.includes("search=rules")
        ? { items: [RULES], total: 1 }
        : { items: [GUIDE, RULES], total: 2 },
    }),
  });
  await fill(await screen.findByLabelText("Summary"), SUMMARY);
  // Nothing is asked for until the writer wants it.
  expect(documentsOf(calls)).toEqual([]);
  const open = screen.getByRole("button", { name: "Add documents" });
  expect(open).toHaveAttribute("aria-expanded", "false");
  await userEvent.click(open);
  expect(open).toHaveAttribute("aria-expanded", "true");
  const found = await screen.findByRole("list", { name: "Documents found" });
  expect(screen.getByRole("status")).toHaveTextContent("2 documents found.");
  await userEvent.click(within(found).getByRole("checkbox", { name: "Git guide" }));

  // Enter in the search must not save the article.
  await userEvent.type(screen.getByLabelText("Search documents"), "rules{Enter}");
  await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("1 document found."));
  expect(documentsOf(calls).at(-1)?.path).toContain("search=rules");
  expect(sentTo(calls)).toEqual([]);
  await userEvent.tab();
  expect(screen.getByRole("checkbox", { name: "Branch rules" })).toHaveFocus();
  await userEvent.keyboard(" ");

  const chosen = screen.getByRole("list", { name: "Chosen documents" });
  expect(within(chosen).getAllByRole("listitem")).toHaveLength(2);
  // Removing one moves the focus on: to the next one, and at last to the button that adds some.
  within(chosen).getByRole("button", { name: "Remove Git guide" }).focus();
  await userEvent.keyboard("{Enter}");
  expect(within(chosen).getByRole("button", { name: "Remove Branch rules" })).toHaveFocus();
  await userEvent.keyboard("{Enter}");
  expect(screen.queryByRole("list", { name: "Chosen documents" })).toBeNull();
  expect(open).toHaveFocus();
  expect(sentTo(calls)).toEqual([]);

  await userEvent.click(screen.getByRole("checkbox", { name: "Branch rules" }));
  await save();
  await waitFor(() => expect(routerPush).toHaveBeenCalled());
  expect(bodyOf(calls, "POST")?.related_source_ids).toEqual([RULES.id]);
});

test("an article has at most ten documents", async () => {
  const many = Array.from({ length: 11 }, (_, index) => ({
    id: `source-${index}`,
    title: `Guide ${index}`,
  }));
  editArticle(
    { ...draft, related_documents: many.slice(0, 9) },
    { "GET /knowledge/articles/documents": { items: many, total: 11 } },
  );
  await openDocuments();
  const last = await screen.findByRole("checkbox", { name: "Guide 10" });
  expect(last).toBeEnabled();
  await userEvent.click(screen.getByRole("checkbox", { name: "Guide 9" }));
  expect(last).toBeDisabled();
  expect(screen.getByRole("status")).toHaveTextContent(
    "An article can have up to 10 documents. Remove one to add another.",
  );
  // Those that are chosen can be taken out, here or in the list above.
  await userEvent.click(screen.getByRole("checkbox", { name: "Guide 0" }));
  expect(last).toBeEnabled();
});

test("the API hears which documents the form showed, also after a first save", async () => {
  // The second one was out of use when the form was opened, and is back with the first save.
  const calls = editArticle(
    { ...draft, related_documents: [GUIDE] },
    {
      "PATCH /knowledge/articles/article-1": { ...draft, related_documents: [GUIDE, RULES] },
      [SUBMIT]: failure(503, "UNAVAILABLE", "Not now."),
    },
  );
  await userEvent.type(await screen.findByLabelText("Summary"), " Safely.");
  await submit();
  await screen.findByRole("alert");
  expect(bodyOf(calls, "PATCH")).toMatchObject({
    related_source_ids: [GUIDE.id],
    seen_source_ids: [GUIDE.id],
  });
  // From now on it is in the form, where the writer can keep it or take it out.
  await userEvent.click(screen.getByRole("button", { name: "Remove Git guide" }));
  await save();
  await waitFor(() => expect(routerPush).toHaveBeenCalled());
  expect(bodyOf(calls, "PATCH")).toMatchObject({
    related_source_ids: [RULES.id],
    seen_source_ids: [GUIDE.id, RULES.id],
  });
});

test("the search for documents has its own states, and shows more on demand", async () => {
  let reply: () => unknown = () => new Promise(() => {});
  const calls = newArticle({ "GET /knowledge/articles/documents": () => reply() });
  await openDocuments();
  expect(screen.getByRole("status")).toHaveTextContent("Loading the documents…");

  const search = screen.getByLabelText("Search documents");
  reply = failure(500, "INTERNAL_ERROR", "Something went wrong.");
  await userEvent.type(search, "x");
  expect(await screen.findByRole("alert")).toHaveTextContent("Something went wrong.");
  reply = () => ({ body: { items: [], total: 0 } });
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  await waitFor(() =>
    expect(screen.getByRole("status")).toHaveTextContent("No document matches “x”."),
  );

  reply = () => ({ body: { items: [GUIDE], total: 2 } });
  await userEvent.type(search, "y");
  const more = await screen.findByRole("button", { name: "Show more documents" });
  reply = () => ({ body: { items: [RULES], total: 2 } });
  await userEvent.click(more);
  expect(await screen.findByRole("checkbox", { name: "Branch rules" })).toBeVisible();
  expect(screen.getByRole("checkbox", { name: "Git guide" })).toBeVisible();
  expect(documentsOf(calls).at(-1)?.path).toContain("offset=1");
  expect(screen.queryByRole("button", { name: "Show more documents" })).toBeNull();
  // None of these buttons saves the article.
  expect(sentTo(calls)).toEqual([]);
});

test("a writer who may use no document is told so", async () => {
  newArticle({ "GET /knowledge/articles/documents": { items: [], total: 0 } });
  await openDocuments();
  await waitFor(() =>
    expect(screen.getByRole("status")).toHaveTextContent(
      "There are no documents that you may use yet.",
    ),
  );
});

// --- Changing an article -------------------------------------------------------------------------

test("every part of an article is in the editor, and is sent back as it was", async () => {
  const ana = { id: "ana-1", name: "Ana Silva", job_title: null };
  const calls = editArticle({
    ...draft,
    tags: ["git", "undo"],
    // Not among the offered owners any more, and still the owner until somebody else is chosen.
    owner: ana,
    related_documents: [GUIDE, RULES],
    access: { scope: "restricted", teams: [PLATFORM], roles: ["mentor"], people: 1 },
  });
  expect(await screen.findByLabelText("Title")).toHaveValue(draft.title);
  expect(screen.getByLabelText("Tags (optional)")).toHaveValue("git, undo");
  const owner = screen.getByLabelText("Owner");
  await within(owner).findByRole("option", { name: "Priya Nair, Team lead" });
  expect(owner).toHaveDisplayValue("Ana Silva");
  expect(screen.getByLabelText("Who can read it")).toHaveDisplayValue("Restricted group");
  expect(screen.getByRole("checkbox", { name: /^Platform/ })).toBeChecked();
  expect(screen.getByRole("checkbox", { name: "Senior mentor" })).toBeChecked();
  expect(screen.getByText(/^Also shared with 1 single person\. Choosing other/)).toBeVisible();
  const chosen = screen.getByRole("list", { name: "Chosen documents" });
  expect(chosen).toHaveTextContent("Git guide");
  expect(screen.getByRole("link", { name: /^Ticket EB-000001/ })).toBeVisible();

  await userEvent.type(screen.getByLabelText("Summary"), " Safely.");
  await save();
  await waitFor(() => expect(routerPush).toHaveBeenCalledWith("/articles/article-1"));
  expect(bodyOf(calls, "PATCH")).toEqual({
    title: draft.title,
    summary: `${SUMMARY} Safely.`,
    category_id: GIT.id,
    tags: ["git", "undo"],
    body_markdown: draft.body_markdown,
    owner_user_id: ana.id,
    related_source_ids: [GUIDE.id, RULES.id],
    access: { scope: "restricted", team_ids: [PLATFORM.id], roles: ["mentor"] },
    change_summary: null,
    seen_updated_at: draft.updated_at,
    seen_source_ids: [GUIDE.id, RULES.id],
  });
});

test("the author stays the author when somebody else becomes the owner", async () => {
  const calls = editArticle(draft);
  const owner = await screen.findByLabelText("Owner");
  expect(owner).toHaveAccessibleDescription(/Neither of them can approve it/);
  await screen.findByRole("option", { name: "Priya Nair, Team lead" });
  // The author is in the list once, not again as one of the people to choose from.
  expect(
    within(owner)
      .getAllByRole("option")
      .map((option) => option.textContent),
  ).toEqual(["Meera Iyer (author)", "Priya Nair, Team lead"]);
  await userEvent.selectOptions(owner, "Priya Nair, Team lead");
  expect(screen.getByRole("button", { name: "Save and submit for review" })).toBeEnabled();
  await save();
  await waitFor(() => expect(routerPush).toHaveBeenCalledWith("/articles/article-1"));
  expect(bodyOf(calls, "PATCH")?.owner_user_id).toBe(reviewer.id);
});

test("an owner who gives the article away is told what that means, and then sees the list", async () => {
  const calls = editArticle({ ...draft, author: reviewerPerson, owner: mentorPerson });
  const owner = await screen.findByLabelText("Owner");
  expect(owner).toHaveDisplayValue("Meera Iyer");
  expect(screen.getByRole("button", { name: "Save and submit for review" })).toBeVisible();
  await userEvent.selectOptions(owner, "Priya Nair (author)");
  expect(owner).toHaveAccessibleDescription(/you can no longer open the article/);
  // It could not be sent any more after this save.
  expect(screen.queryByRole("button", { name: "Save and submit for review" })).toBeNull();
  await save();
  await waitFor(() => expect(routerPush).toHaveBeenCalledWith("/articles"));
  expect(bodyOf(calls, "PATCH")?.owner_user_id).toBeNull();
});

test("when somebody else changed the article, the text stays and is not saved over it", async () => {
  const calls = editArticle(
    { ...draft, owner: reviewerPerson },
    {
      "PATCH /knowledge/articles/article-1": failure(
        409,
        "ARTICLE_CHANGED",
        "This article has changed since you opened it.",
      ),
    },
  );
  const summary = await screen.findByLabelText("Summary");
  await userEvent.type(summary, " Safely.");
  await submit();
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent(
    "Somebody changed this article after you opened it, so your text was not saved.",
  );
  const link = within(alert).getByRole("link", { name: /^the article as it is now/ });
  expect(link).toHaveAttribute("href", "/articles/article-1");
  expect(link).toHaveAttribute("target", "_blank");
  expect(summary).toHaveValue(`${SUMMARY} Safely.`);
  expect(routerPush).not.toHaveBeenCalled();
  expect(sentTo(calls)).toEqual(["PATCH /knowledge/articles/article-1"]);
  expect(bodyOf(calls, "PATCH")?.seen_updated_at).toBe(draft.updated_at);
});

/** The API keeps the article, but its answer to the first change gets lost on the way. */
function losesFirstAnswer() {
  const server: { article: Article } = { article: { ...draft, owner: reviewerPerson } };
  let wasLost = false;
  const calls = editArticle(server.article, {
    "GET /knowledge/articles/documents": { items: [GUIDE, RULES], total: 2 },
    "GET /knowledge/articles/article-1": () => ({ body: server.article }),
    "PATCH /knowledge/articles/article-1": ({ body }: { body: unknown }) => {
      const { title, summary, tags, related_source_ids, ...seen } = body as ArticleChange;
      if (seen.seen_updated_at !== server.article.updated_at) {
        return failure(409, "ARTICLE_CHANGED", "This article has changed since you opened it.")();
      }
      server.article = {
        ...server.article,
        // As the API does: one line, the tags in its own order, and it keeps every document that
        // the form did not show.
        title: title.replace(/\s+/g, " "),
        summary,
        tags: tags.toSorted(),
        related_documents: [GUIDE, RULES].filter(
          ({ id }) =>
            related_source_ids.includes(id) ||
            (server.article.related_documents.some((item) => item.id === id) &&
              !seen.seen_source_ids.includes(id)),
        ),
        updated_at: new Date(Date.parse(seen.seen_updated_at) + 60_000).toISOString(),
      };
      if (wasLost) return { body: server.article };
      wasLost = true;
      throw new TypeError("Failed to fetch");
    },
  });
  return { calls, server };
}

test("after a lost answer, the writer is not taken for somebody else", async () => {
  const { calls, server } = losesFirstAnswer();
  await userEvent.type(await screen.findByLabelText("Title"), "  on  main");
  await userEvent.type(screen.getByLabelText("Tags (optional)"), "undo, git");
  await openDocuments();
  await userEvent.click(await screen.findByRole("checkbox", { name: "Branch rules" }));
  await userEvent.click(screen.getByRole("checkbox", { name: "Git guide" }));
  await save();
  expect(await screen.findByRole("alert")).toHaveTextContent("The server could not be reached.");
  // The change was saved all the same, and the writer goes on.
  expect(server.article.title).toBe(`${ticket.title} on main`);
  expect(server.article.related_documents).toEqual([GUIDE, RULES]);
  await userEvent.click(screen.getByRole("button", { name: "Remove Git guide" }));
  await userEvent.type(screen.getByLabelText("Summary"), " Safely.");
  await save();
  await waitFor(() => expect(routerPush).toHaveBeenCalledWith("/articles/article-1"));
  expect(screen.queryByRole("alert")).toBeNull();
  expect(server.article.summary).toBe(`${SUMMARY} Safely.`);
  expect(server.article.related_documents).toEqual([RULES]);
  // Refused once, and then sent again for the copy with the writer's own change.
  expect(sentTo(calls)).toEqual(Array(3).fill("PATCH /knowledge/articles/article-1"));
});

test("after a lost answer, a change by somebody else is still noticed", async () => {
  const { server } = losesFirstAnswer();
  const summary = await screen.findByLabelText("Summary");
  await userEvent.type(summary, " Safely.");
  await save();
  await screen.findByRole("alert");
  const theirs = { summary: "Written by the owner.", updated_at: "2026-12-02T12:00:00Z" };
  server.article = { ...server.article, ...theirs };
  await save();
  await waitFor(() =>
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Somebody changed this article after you opened it, so your text was not saved.",
    ),
  );
  expect(server.article.summary).toBe(theirs.summary);
  expect(summary).toHaveValue(`${SUMMARY} Safely.`);
  expect(routerPush).not.toHaveBeenCalled();
});

test.each([
  [
    "the answer was lost",
    draft,
    () => Promise.reject(new TypeError("Failed to fetch")),
    "Your draft is saved, but we do not know whether it was sent for review. The server could not be reached.",
  ],
  [
    "the reviewers have it already",
    draft,
    failure(409, "INVALID_ARTICLE_STATUS", "This article is waiting for a reviewer."),
    "This article is no longer a draft, so it was not sent again. This article is waiting for a reviewer.",
  ],
  [
    "a rejected article was not changed",
    { ...draft, status: "rejected" as const },
    failure(409, "INVALID_ARTICLE_STATUS", "Change the article before you send it again."),
    "The article was not sent for review. Change the article before you send it again.",
  ],
])("a submission that failed says only what is known: %s", async (_, article, reply, text) => {
  const calls = editArticle(article, { [SUBMIT]: reply });
  await screen.findByRole("form", { name: "Article" });
  await submit();
  const alert = await screen.findByRole("alert");
  // The title and the reason are two lines.
  expect(alert.textContent?.replace(/\.(?=[A-Z])/g, ". ")).toContain(text);
  expect(within(alert).getByRole("link", { name: "open the saved article" })).toBeVisible();
  expect(sentTo(calls)).toEqual([SUBMIT]);
  expect(screen.getByRole("button", { name: "Save and submit for review" })).toBeEnabled();
});

test("an article that somebody else changed is not sent for review unread", async () => {
  const calls = editArticle(draft, {
    [SUBMIT]: failure(409, "ARTICLE_CHANGED", "This article has changed since you opened it."),
  });
  await screen.findByRole("form", { name: "Article" });
  await submit();
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent(
    "Somebody changed this article after you opened it, so it was not sent for review.",
  );
  const link = within(alert).getByRole("link", { name: /^the article as it is now/ });
  expect(link).toHaveAttribute("href", "/articles/article-1");
  expect(link).toHaveAttribute("target", "_blank");
  expect(sentTo(calls)).toEqual([SUBMIT]);
  expect(bodyOf(calls, "POST")).toEqual({ seen_updated_at: draft.updated_at });
});

test("what a save has given up is not offered any more", async () => {
  const ana = { id: "ana-1", name: "Ana Silva", job_title: null };
  editArticle(
    {
      ...draft,
      category: { id: "category-old", name: "Old tools" },
      owner: ana,
      access: { ...PAYMENTS_ONLY, people: 1 },
    },
    {
      "PATCH /knowledge/articles/article-1": {
        ...draft,
        access: { ...PAYMENTS_ONLY, teams: [PAYMENTS, PLATFORM] },
      },
      [SUBMIT]: failure(503, "UNAVAILABLE", "Not now."),
    },
  );
  await screen.findByRole("option", { name: "Databases" });
  expect(screen.getByText(/^Also shared with 1 single person\./)).toBeVisible();
  await userEvent.selectOptions(screen.getByLabelText("Category (optional)"), "Version control");
  await userEvent.selectOptions(screen.getByLabelText("Owner"), "Meera Iyer (author)");
  await userEvent.click(screen.getByRole("checkbox", { name: /^Platform/ }));
  await submit();
  await screen.findByRole("alert");
  // The API would refuse the closed category and the former owner now.
  expect(screen.queryByRole("option", { name: "Old tools" })).toBeNull();
  expect(screen.queryByRole("option", { name: "Ana Silva" })).toBeNull();
  expect(screen.queryByText(/^Also shared with/)).toBeNull();
});

test("a later save names the copy that the earlier save answered with", async () => {
  const later = "2026-12-02T09:30:00.654321Z";
  const calls = editArticle(draft, {
    "PATCH /knowledge/articles/article-1": { ...draft, updated_at: later },
    "POST /knowledge/articles/article-1/submit-review": failure(503, "UNAVAILABLE", "Not now."),
  });
  const summary = await screen.findByLabelText("Summary");
  await userEvent.type(summary, " Safely.");
  await submit();
  await screen.findByRole("alert");
  expect(bodyOf(calls, "PATCH")?.seen_updated_at).toBe(draft.updated_at);
  expect(bodyOf(calls, "POST")?.seen_updated_at).toBe(later);
  await userEvent.type(summary, " Quickly.");
  await submit();
  await waitFor(() => expect(sentTo(calls)).toHaveLength(4));
  expect(bodyOf(calls, "PATCH")?.seen_updated_at).toBe(later);
  await screen.findByRole("alert");
});

test("a rejected article is changed and sent again from the editor", async () => {
  const calls = editArticle(
    {
      ...draft,
      status: "rejected",
      allowed_actions: ["edit"],
      // No longer offered, but it stays chosen until the author changes it.
      category: { id: "category-old", name: "Old tools" },
    },
    { "POST /knowledge/articles/article-1/submit-review": pending },
  );
  const body = await screen.findByLabelText("Article text");
  expect(body).toHaveValue(draft.body_markdown);
  await screen.findByRole("option", { name: "Databases" });
  expect(screen.getByLabelText("Category (optional)")).toHaveDisplayValue("Old tools");
  await userEvent.type(body, " Done.");
  await submit();
  await waitFor(() => expect(routerPush).toHaveBeenCalledWith("/articles/article-1"));
  expect(sentTo(calls)).toEqual([
    "PATCH /knowledge/articles/article-1",
    "POST /knowledge/articles/article-1/submit-review",
  ]);
});

test("an article that cannot be changed has no editor", async () => {
  mockApi({ "GET /knowledge/articles/article-1": approved });
  const { unmount } = show(<EditArticleView id="article-1" />, mentor);
  expect(await screen.findByText("You cannot change this article now")).toBeVisible();
  expect(screen.getByText(/Only its author and its owner can change it/)).toBeVisible();
  expect(screen.getByText(/at most one new version at a time/)).toBeVisible();
  expect(screen.queryByRole("form")).toBeNull();
  unmount();

  mockApi({ "GET /knowledge/articles/article-1": failure(404, "NOT_FOUND", "Not found.") });
  show(<EditArticleView id="article-1" />, mentor);
  expect(await screen.findByText("This article is not available to you")).toBeVisible();
});

test("nothing can be changed from the save until the next page opens", async () => {
  const answers: ((reply: unknown) => void)[] = [];
  const waits = () => new Promise((resolve) => answers.push(resolve));
  const calls = newArticle({ "POST /knowledge/articles": waits, [SUBMIT]: waits });
  const expectLocked = () => {
    for (const name of ["Title", "Summary", "Article text", "Tags (optional)"]) {
      expect(screen.getByLabelText(name)).toHaveAttribute("readonly");
    }
    for (const name of ["Category (optional)", "Who can read it", "Owner"]) {
      expect(screen.getByLabelText(name)).toBeDisabled();
    }
    for (const name of ["Add documents", /^(Save draft|Saving…)$/, /^(Sending…|Save and submit)/]) {
      expect(screen.getByRole("button", { name })).toBeDisabled();
    }
  };
  await fill(await screen.findByLabelText("Summary"), SUMMARY);
  await submit();
  await screen.findByRole("button", { name: "Saving…" });
  expectLocked();
  // Saved, and now on its way to the reviewers.
  await act(async () => answers[0]({ status: 201, body: draft }));
  await screen.findByRole("button", { name: "Sending…" });
  expectLocked();
  // They have it, and the next page can take a moment.
  await act(async () => answers[1]({ body: pending }));
  await waitFor(() => expect(routerPush).toHaveBeenCalledWith("/articles/article-1"));
  expectLocked();
  expect(sentTo(calls)).toEqual(["POST /knowledge/articles", SUBMIT]);
});
