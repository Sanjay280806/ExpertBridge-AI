import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test } from "vitest";

import { ArticleListView } from "@/features/articles/article-list";
import { ArticleView } from "@/features/articles/article-view";
import { EditArticleView } from "@/features/articles/editor-pages";
import type { Article, ArticleReview, ArticleVersion } from "@/types/api";

import {
  approved,
  draft,
  EVERYONE,
  GIT,
  goTo,
  GUIDE,
  mentorPerson,
  newVersion,
  OPTIONS,
  pending,
  reviewerPerson,
  row,
  sentTo,
  SUMMARY,
} from "./article-fixtures";
import { failure, fill, junior, mentor, mockApi, reviewer, show } from "./helpers";
import { routerPush } from "./setup";

// Slices 4.3 and 4.4: a reviewer can ask for changes, and an approved article gets new versions.

beforeEach(() => routerPush.mockClear());

const notFound = failure(404, "NOT_FOUND", "We could not find it.");

// --- A reviewer asks for changes -----------------------------------------------------------------

const COMMENTS = "Say which branch the command changes.";
const request: ArticleReview = {
  id: "decision-2",
  decision: "changes_requested",
  comments: COMMENTS,
  reviewer: reviewerPerson,
  created_at: "2026-12-02T12:00:00Z",
};
/** A draft again. An earlier text of it was rejected. */
const sentBack: Article = {
  ...draft,
  changes_requested: true,
  reviews: [
    request,
    { ...request, id: "decision-1", decision: "rejected", comments: "It is too short." },
  ],
};

test("a reviewer asks for changes, and then reads who has the article now", async () => {
  let isWaiting = true;
  const calls = mockApi({
    // As in the real app: a draft is closed for the reviewer.
    "GET /knowledge/articles/article-1": () => (isWaiting ? { body: pending } : notFound()),
    "POST /knowledge/articles/article-1/review": () => {
      isWaiting = false;
      return { body: sentBack };
    },
  });
  show(<ArticleView id="article-1" />, reviewer);
  await userEvent.click(await screen.findByRole("button", { name: "Request changes" }));
  const dialog = await screen.findByRole("dialog", { name: "Ask for changes" });
  expect(dialog).toHaveAccessibleDescription(
    "The article becomes a draft again. Meera Iyer can change it and submit it again. Until then you cannot open it.",
  );
  await fill(within(dialog).getByLabelText("What has to change"), `  ${COMMENTS} `);
  await userEvent.click(within(dialog).getByRole("button", { name: "Request changes" }));

  expect(await screen.findByText("You asked for changes")).toBeVisible();
  expect(screen.getByText(/^Meera Iyer can read your comments and change the/)).toBeVisible();
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Changes requested");
  expect(screen.getByRole("link", { name: "Go to the knowledge base" })).toBeVisible();
  expect(calls.find(({ method }) => method === "POST")?.body).toEqual({
    decision: "changes_requested",
    comments: COMMENTS,
    seen_updated_at: pending.updated_at,
  });
});

test("comments that were typed for one decision are still there for the other", async () => {
  mockApi({ "GET /knowledge/articles/article-1": pending });
  show(<ArticleView id="article-1" />, reviewer);
  await userEvent.click(await screen.findByRole("button", { name: "Request changes" }));
  await fill(await screen.findByLabelText("What has to change"), COMMENTS);
  await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
  await userEvent.click(await screen.findByRole("button", { name: "Reject" }));
  expect(await screen.findByLabelText("Reason")).toHaveValue(COMMENTS);
});

test("the writer of an article that was sent back reads what to do, and every decision", async () => {
  mockApi({ "GET /knowledge/articles/article-1": sentBack });
  show(<ArticleView id="article-1" />, mentor);
  expect(await screen.findByRole("status", { name: "Status of the article" })).toHaveTextContent(
    "A reviewer asked for changes. Read the comments below, change the article and submit it again.",
  );
  expect(screen.getByText("Changes requested")).toBeVisible();
  expect(screen.queryByText("Draft")).toBeNull();
  const history = screen.getByRole("region", { name: "Review history" });
  const [latest, earlier] = within(history).getAllByRole("listitem");
  expect(latest).toHaveTextContent("Changes requested by Priya Nair");
  expect(latest).toHaveTextContent(COMMENTS);
  expect(earlier).toHaveTextContent("Rejected by Priya Nair");
});

test("the editor shows the latest comments, until the article was changed", async () => {
  const routes = { "GET /knowledge/articles/form-options": OPTIONS };
  mockApi({ ...routes, "GET /knowledge/articles/article-1": sentBack });
  const { unmount } = show(<EditArticleView id="article-1" />, mentor);
  const comments = await screen.findByRole("region", { name: "What the reviewer wrote" });
  expect(comments).toHaveTextContent(COMMENTS);
  expect(comments).not.toHaveTextContent("It is too short.");
  unmount();

  const changed = { ...sentBack, changes_requested: false };
  mockApi({ ...routes, "GET /knowledge/articles/article-1": changed });
  show(<EditArticleView id="article-1" />, mentor);
  expect(await screen.findByRole("form", { name: "Article" })).toBeVisible();
  expect(screen.queryByRole("region", { name: "What the reviewer wrote" })).toBeNull();
});

test("in the list, an article that was sent back or is a new version says so", async () => {
  mockApi({
    "GET /knowledge/articles": {
      items: [
        { ...row, changes_requested: true },
        { ...row, id: "version-2", title: "Protect a branch", version: 2, is_new_version: true },
      ],
      total: 2,
    },
  });
  goTo("/articles?view=mine");
  show(<ArticleListView />, mentor);
  const first = await screen.findByRole("link", { name: /Undo a commit/ });
  expect(first).toHaveTextContent("Changes requested");
  expect(first).not.toHaveTextContent("Draft");
  expect(first).not.toHaveTextContent("New version");
  const second = screen.getByRole("link", { name: /Protect a branch/ });
  expect(second).toHaveTextContent("New version 2 of an approved article · by Meera Iyer");
  expect(second).toHaveTextContent("Draft");
});

test("the queue says how long an article waits, and which ones another reviewer decides", async () => {
  const waiting = { ...row, status: "pending_review" };
  mockApi({
    "GET /knowledge/articles": {
      items: [
        { ...waiting, can_review: true },
        { ...waiting, id: "article-2", title: "Protect a branch", author: reviewerPerson },
      ],
      total: 2,
    },
  });
  goTo("/articles?view=review");
  show(<ArticleListView />, reviewer);
  const open = await screen.findByRole("link", { name: /Undo a commit/ });
  expect(open).toHaveTextContent("waiting since 2 Dec 2026");
  expect(open).not.toHaveTextContent("another reviewer decides");
  expect(screen.getByRole("link", { name: /Protect a branch/ })).toHaveTextContent(
    "You wrote, own or changed this article, so another reviewer decides.",
  );
});

// --- Writing a new version -----------------------------------------------------------------------

const CHANGE = "What is different in this version";
const nextDraft: Article = {
  ...newVersion,
  status: "draft",
  allowed_actions: ["edit", "submit"],
};

/** The editor of an approved article. Its first save writes a new version. */
function writeVersion(more: Parameters<typeof mockApi>[0] = {}) {
  const calls = mockApi({
    "GET /knowledge/articles/article-1": {
      ...approved,
      related_documents: [GUIDE],
      allowed_actions: ["new_version"],
    },
    "GET /knowledge/articles/form-options": OPTIONS,
    "POST /knowledge/articles/article-1/versions": () => ({ status: 201, body: nextDraft }),
    ...more,
  });
  show(<EditArticleView id="article-1" />, mentor);
  return calls;
}

test("an approved article is not edited itself, but gets a new version", async () => {
  mockApi({
    "GET /knowledge/articles/article-1": { ...approved, allowed_actions: ["new_version"] },
  });
  show(<ArticleView id="article-1" />, mentor);
  expect(await screen.findByRole("link", { name: "Write a new version" })).toHaveAttribute(
    "href",
    "/articles/article-1/edit",
  );
  expect(screen.queryByRole("link", { name: "Edit" })).toBeNull();
});

test("a new version starts from the approved text, and has to say what is different", async () => {
  const calls = writeVersion();
  const change = await screen.findByLabelText(CHANGE);
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("New version");
  expect(screen.getByText(/^Readers and the AI keep the approved text until a/)).toBeVisible();
  expect(screen.getByLabelText("Article text")).toHaveValue(approved.body_markdown);
  const save = screen.getByRole("button", { name: "Save draft" });
  await userEvent.click(save);
  await waitFor(() => expect(change).toHaveFocus());
  expect(change).toHaveAccessibleDescription(/Say in a few words what is different$/);
  expect(sentTo(calls)).toEqual([]);

  await fill(change, "  A new command. ");
  await userEvent.click(save);
  await waitFor(() => expect(routerPush).toHaveBeenCalledWith("/articles/version-2"));
  expect(sentTo(calls)).toEqual(["POST /knowledge/articles/article-1/versions"]);
  expect(calls.find(({ method }) => method === "POST")?.body).toEqual({
    title: approved.title,
    summary: SUMMARY,
    category_id: GIT.id,
    tags: [],
    body_markdown: approved.body_markdown,
    owner_user_id: null,
    related_source_ids: [GUIDE.id],
    access: { scope: EVERYONE.scope, team_ids: [], roles: [] },
    change_summary: "A new command.",
    seen_updated_at: approved.updated_at,
    seen_source_ids: [GUIDE.id],
  });
});

test("a later save changes the same new version, and does not write another one", async () => {
  const calls = writeVersion({
    "PATCH /knowledge/articles/version-2": nextDraft,
    "POST /knowledge/articles/version-2/submit-review": failure(503, "UNAVAILABLE", "Not now."),
  });
  await fill(await screen.findByLabelText(CHANGE), "A new command.");
  const send = screen.getByRole("button", { name: "Save and submit for review" });
  await userEvent.click(send);
  await screen.findByRole("alert");
  await userEvent.type(screen.getByLabelText("Title"), " safely");
  await userEvent.click(send);
  await waitFor(() => expect(sentTo(calls)).toHaveLength(4));
  expect(sentTo(calls)).toEqual([
    "POST /knowledge/articles/article-1/versions",
    "POST /knowledge/articles/version-2/submit-review",
    "PATCH /knowledge/articles/version-2",
    "POST /knowledge/articles/version-2/submit-review",
  ]);
  await screen.findByRole("alert");
});

test.each([
  [
    "somebody was first",
    failure(409, "VERSION_EXISTS", "There is already a new version. Ana Silva looks after it."),
    /^This text was not saved\..*Ana Silva looks after it\./,
    /^the approved article/,
  ],
  [
    "the article changed",
    failure(409, "ARTICLE_CHANGED", "This article has changed since you opened it."),
    /^Somebody changed this article after you opened it, so your text was not saved\./,
    /^the article as it is now/,
  ],
])("when %s, the text stays and the page says where to look", async (_, reply, text, name) => {
  writeVersion({ "POST /knowledge/articles/article-1/versions": reply });
  const change = await screen.findByLabelText(CHANGE);
  await fill(change, "A new command.");
  await userEvent.click(screen.getByRole("button", { name: "Save draft" }));
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent(text);
  // In a new tab, because this one holds the text.
  const link = within(alert).getByRole("link", { name });
  expect(link).toHaveAttribute("href", "/articles/article-1");
  expect(link).toHaveAttribute("target", "_blank");
  expect(change).toHaveValue("A new command.");
});

// --- Reading and approving a new version ---------------------------------------------------------

test("a new version says what is different, and that the approved text stays in use", async () => {
  mockApi({ "GET /knowledge/articles/version-2": newVersion });
  show(<ArticleView id="version-2" />, reviewer);
  const note = await screen.findByRole("region", { name: "About this version" });
  expect(note).toHaveTextContent(
    "Readers and the AI keep the approved article until a reviewer approves this one.",
  );
  expect(note).toHaveTextContent("What is different: It says how to undo several commits.");
  expect(note).not.toHaveTextContent("archived");
  expect(within(note).getByRole("link", { name: "the approved article" })).toHaveAttribute(
    "href",
    "/articles/article-1",
  );
  expect(screen.getByText("Knowledge article, version 2")).toBeVisible();
});

test("a new version of an archived article says that it cannot be used yet", async () => {
  const revises = { id: approved.id, title: approved.title, status: "archived" as const };
  mockApi({ "GET /knowledge/articles/version-2": { ...newVersion, revises } });
  show(<ArticleView id="version-2" />, reviewer);
  expect(await screen.findByRole("region", { name: "About this version" })).toHaveTextContent(
    "That article is archived now, so it has to be restored before this version can be used.",
  );
});

test("approving a new version replaces the text in use, and the page goes to it", async () => {
  const replaced: Article = { ...approved, version: 2, body_markdown: "Run the new command." };
  let isWaiting = true;
  mockApi({
    // As in the real app: the new version becomes the article, and has no page of its own any more.
    "GET /knowledge/articles/version-2": () => (isWaiting ? { body: newVersion } : notFound()),
    "GET /knowledge/articles/article-1": replaced,
    "POST /knowledge/articles/version-2/review": () => {
      isWaiting = false;
      return { body: replaced };
    },
  });
  show(<ArticleView id="version-2" />, reviewer);
  await userEvent.click(await screen.findByRole("button", { name: "Approve" }));
  const dialog = await screen.findByRole("dialog", { name: "Approve this article?" });
  expect(dialog).toHaveAccessibleDescription(
    /^This text replaces the version that is in use now\. Everyone in the company can then read/,
  );
  await userEvent.click(within(dialog).getByRole("button", { name: "Approve article" }));
  // Reviewers also have the text as it was written, so this is the one that readers see.
  expect(await screen.findByText("Run the new command.", { selector: "p" })).toBeVisible();
  expect(screen.getByText("Knowledge-base approved")).toBeVisible();
  expect(routerPush).toHaveBeenCalledWith("/articles/article-1");
});

test("an approved article leads to its new version, and says how far that is", async () => {
  mockApi({
    "GET /knowledge/articles/article-1": {
      ...approved,
      next_version: {
        id: "version-2",
        title: approved.title,
        status: "draft",
        version: 2,
        changes_requested: true,
      },
    },
  });
  show(<ArticleView id="article-1" />, mentor);
  const next = await screen.findByRole("region", { name: "New version" });
  expect(next).toHaveTextContent("Changes requested");
  expect(within(next).getByRole("link", { name: "Open version 2" })).toHaveAttribute(
    "href",
    "/articles/version-2",
  );
});

// --- The version history -------------------------------------------------------------------------

const VERSIONS: ArticleVersion[] = [
  {
    version: 2,
    title: approved.title,
    change_summary: "A new command.",
    changed_by: mentorPerson,
    approved_by: reviewerPerson,
    approved_at: "2026-12-10T09:00:00Z",
    summary: SUMMARY,
    body_markdown: "Run the new command.",
  },
  {
    version: 1,
    title: "Undo a commit",
    change_summary: null,
    changed_by: mentorPerson,
    approved_by: reviewerPerson,
    approved_at: approved.updated_at,
    summary: "The first summary.",
    body_markdown: "Run the **old** command.",
  },
];

test("the version history is only read when somebody opens it, with the earlier texts", async () => {
  const calls = mockApi({
    "GET /knowledge/articles/article-1": { ...approved, version: 2 },
    "GET /knowledge/articles/article-1/versions": VERSIONS,
  });
  show(<ArticleView id="article-1" />, mentor);
  const history = await screen.findByText("Version history");
  expect(calls.map(({ path }) => path)).toEqual(["/knowledge/articles/article-1"]);
  await userEvent.click(history);
  const list = await screen.findByRole("list", { name: "Versions" });
  const [current, first] = within(list).getAllByRole("listitem");
  expect(current).toHaveTextContent(/^Version 2The current one.*A new command\./);
  expect(current).toHaveTextContent("Changed by Meera Iyer, approved by Priya Nair");
  expect(first).toHaveTextContent("The first approved version");
  // The current text is on the page already.
  expect(within(current).queryByText(/^Read version/)).toBeNull();
  const old = within(first).getByText("Run the **old** command.");
  expect(old).not.toBeVisible();
  await userEvent.click(within(first).getByText("Read version 1"));
  expect(old).toBeVisible();
});

test("readers see what changed, but no earlier text", async () => {
  mockApi({
    "GET /knowledge/articles/article-1": { ...approved, version: 2, search_state: null },
    "GET /knowledge/articles/article-1/versions": VERSIONS.map((version) => ({
      ...version,
      summary: null,
      body_markdown: null,
    })),
  });
  show(<ArticleView id="article-1" />, junior);
  await userEvent.click(await screen.findByText("Version history"));
  expect(await screen.findByRole("list", { name: "Versions" })).toHaveTextContent("A new command.");
  expect(screen.queryByText(/^Read version/)).toBeNull();
});
