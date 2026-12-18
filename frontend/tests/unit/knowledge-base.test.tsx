import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import { ArticleListView } from "@/features/articles/article-list";
import { ArticleView } from "@/features/articles/article-view";
import type { ArticleListItem, ArticleTopics, Me } from "@/types/api";

import { approved, GIT, goTo, PAYMENTS_ONLY, row } from "./article-fixtures";
import { failure, junior, mentor, mockApi, show } from "./helpers";

// Slice 4.5: everybody can search and browse the approved articles that are open to them. Who sees
// which other list is tested in articles.test.tsx.

const TOPICS: ArticleTopics = {
  total: 45,
  categories: [
    { category: { id: "category-db", name: "Databases" }, articles: 5 },
    { category: GIT, articles: 40 },
  ],
  tags: [
    { name: "git", articles: 12 },
    { name: "undo", articles: 3 },
  ],
};
const found: ArticleListItem = {
  ...row,
  status: "approved",
  published_at: approved.published_at,
  tags: ["git", "undo"],
  access: PAYMENTS_ONLY,
};
const ONE = { items: [found], total: 1 };
const MANY = { items: [found], total: 45 };
const FIRST = { view: "published", limit: "20", offset: "0" };

type Options = { articles?: unknown; topics?: ArticleTopics; user?: Me };

/** Opens the page at an address. The answer gives what the lists asked the API for, in order. */
function browse(address: string, { articles = ONE, topics = TOPICS, user = junior }: Options = {}) {
  const calls = mockApi({
    "GET /knowledge/articles": articles,
    "GET /knowledge/articles/topics": topics,
  });
  goTo(address);
  show(<ArticleListView />, user);
  return () =>
    calls
      .map(({ path }) => path.split("?"))
      .filter(([path]) => path === "/knowledge/articles")
      .map(([, query]) => Object.fromEntries(new URLSearchParams(query)));
}

const searchField = () => screen.getByRole("searchbox", { name: "Search articles" });
const results = () => screen.findByRole("region", { name: "Articles found" });
/** Everything in one moment, so that no pause can start a search in between. */
const quick = () => userEvent.setup({ delay: null });

test("an approved article shows its topic, whom it is for and when it was approved", async () => {
  const asked = browse("/articles");
  const list = await results();
  expect(within(list).getByRole("status")).toHaveTextContent(/^1 article$/);
  const link = within(list).getByRole("link");
  expect(link).toHaveAttribute("href", "/articles/article-1");
  expect(link).toHaveTextContent(
    "Version control · #git #undo · only for the team Payments · approved 2 Dec 2026",
  );
  expect(asked()).toEqual([FIRST]);
});

test("a search starts when somebody stops typing, and is part of the address", async () => {
  const asked = browse("/articles");
  await results();
  await quick().type(searchField(), " git revert ");
  expect(asked()).toEqual([FIRST]);
  expect(await screen.findByText("1 article for “git revert”")).toBeVisible();
  expect(asked()).toEqual([FIRST, { ...FIRST, search: "git revert" }]);
  expect(window.location.search).toBe("?search=git+revert");
  // The text does not change under the hands of the person who types.
  expect(searchField()).toHaveValue(" git revert ");
});

test("a link with filters opens the same results, and shows what is chosen", async () => {
  const asked = browse("/articles?search=git&category=category-git&tag=undo&sort=title&page=2", {
    articles: MANY,
  });
  expect(await screen.findByText("21–40 of 45")).toBeVisible();
  expect(asked()).toEqual([
    {
      ...FIRST,
      offset: "20",
      search: "git",
      category_id: GIT.id,
      tag: "undo",
      sort: "title",
    },
  ]);
  expect(searchField()).toHaveValue("git");
  expect(screen.getByLabelText("Sort")).toHaveDisplayValue("Title, A to Z");
  const chosen = screen.getAllByRole("button", { pressed: true });
  expect(chosen.map((button) => button.textContent)).toEqual(["Version control (40)", "#undo (3)"]);
});

test("the same button chooses a category and clears it again", async () => {
  const asked = browse("/articles");
  const category = await screen.findByRole("button", { name: "Version control (40)" });
  const all = screen.getByRole("button", { name: "All categories (45)" });
  expect(all).toHaveAttribute("aria-pressed", "true");
  await userEvent.click(category);
  expect(category).toHaveAttribute("aria-pressed", "true");
  expect(all).toHaveAttribute("aria-pressed", "false");
  await waitFor(() => expect(asked().at(-1)).toEqual({ ...FIRST, category_id: GIT.id }));
  await userEvent.click(category);
  expect(category).toHaveAttribute("aria-pressed", "false");
  expect(window.location.search).toBe("");
});

test("a tag from a link can be cleared, also when it is not one of the most used", async () => {
  browse("/articles?tag=hotfix");
  const tag = await screen.findByRole("button", { name: "#hotfix" });
  expect(tag).toHaveAttribute("aria-pressed", "true");
  await userEvent.click(tag);
  expect(window.location.search).toBe("");
  expect(screen.queryByRole("button", { name: "#hotfix" })).toBeNull();
});

test("the next page keeps the filters, and another filter starts on the first page", async () => {
  const asked = browse("/articles?tag=git", { articles: MANY });
  await userEvent.click(await screen.findByRole("button", { name: "Next" }));
  await waitFor(() => expect(asked().at(-1)).toEqual({ ...FIRST, tag: "git", offset: "20" }));
  expect(window.location.search).toBe("?tag=git&page=2");
  await userEvent.click(screen.getByRole("button", { name: "Databases (5)" }));
  await waitFor(() =>
    expect(asked().at(-1)).toEqual({ ...FIRST, tag: "git", category_id: "category-db" }),
  );
  expect(window.location.search).toBe("?tag=git&category=category-db");
});

test("a search has the best match first, and the whole list the newest", async () => {
  browse("/articles");
  await results();
  const sort = screen.getByLabelText("Sort");
  const orders = within(sort).getAllByRole("option");
  expect(orders.map((order) => order.textContent)).toEqual(["Newest first", "Title, A to Z"]);
  expect(sort).toHaveDisplayValue("Newest first");
  act(() => goTo("/articles?search=git"));
  expect(sort).toHaveDisplayValue("Best match first");
  await userEvent.selectOptions(sort, "Newest first");
  expect(window.location.search).toBe("?search=git&sort=newest");
  // The usual order is not part of the address.
  await userEvent.selectOptions(sort, "Best match first");
  expect(window.location.search).toBe("?search=git");
});

test("the search field follows a link that changes the address", async () => {
  browse("/articles?search=git");
  await results();
  expect(searchField()).toHaveValue("git");
  act(() => goTo("/articles"));
  expect(searchField()).toHaveValue("");
});

test("clearing the filters also stops a search that was just typed", async () => {
  browse("/articles?search=git");
  await results();
  const user = quick();
  await user.type(searchField(), " revert");
  await user.click(screen.getByRole("button", { name: "Clear filters" }));
  expect(searchField()).toHaveValue("");
  // Longer than the page waits for the next letter.
  await act(() => new Promise((resolve) => setTimeout(resolve, 400)));
  expect(window.location.search).toBe("");
});

test("when no article fits, one button leads back to all articles", async () => {
  browse("/articles?search=kubernetes&category=category-git", {
    articles: ({ path }: { path: string }) => ({
      body: path.includes("search") ? { items: [], total: 0 } : ONE,
    }),
  });
  expect(await screen.findByText("No article fits")).toBeVisible();
  expect(screen.getByText("0 articles for “kubernetes”")).toBeVisible();
  expect(screen.getByText(/You can also ask the AI assistant or a senior/)).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Show all articles" }));
  expect(await screen.findByRole("link", { name: /Undo a commit/ })).toBeVisible();
  expect(searchField()).toHaveValue("");
  expect(window.location.search).toBe("");
});

test("before the first approval, the page says how articles get there", async () => {
  browse("/articles", {
    articles: { items: [], total: 0 },
    topics: { total: 0, categories: [], tags: [] },
  });
  expect(await screen.findByText("No articles yet")).toBeVisible();
  expect(screen.getByText(/that colleagues write and a reviewer approves appear/)).toBeVisible();
  expect(screen.queryByRole("group", { name: "Categories" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Clear filters" })).toBeNull();
});

test("a search that failed does not show the earlier results as its own", async () => {
  let fails = true;
  browse("/articles", {
    articles: ({ path }: { path: string }) =>
      fails && path.includes("search")
        ? failure(500, "INTERNAL_ERROR", "Something went wrong.")()
        : { body: ONE },
  });
  await results();
  await quick().type(searchField(), "branch");
  expect(await screen.findByRole("alert")).toHaveTextContent("Something went wrong.");
  expect(screen.queryByRole("link", { name: /Undo a commit/ })).toBeNull();
  fails = false;
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("1 article for “branch”")).toBeVisible();
});

test("another list opens without the filters of the approved articles", async () => {
  const asked = browse("/articles?search=git&page=2", { articles: MANY, user: mentor });
  await results();
  await userEvent.click(screen.getByRole("tab", { name: "My articles" }));
  expect(await screen.findByRole("list", { name: "My articles" })).toBeVisible();
  expect(window.location.search).toBe("?view=mine");
  expect(asked().at(-1)).toEqual({ ...FIRST, view: "mine" });
  await userEvent.click(screen.getByRole("tab", { name: "Approved articles" }));
  expect(window.location.search).toBe("");
  expect(searchField()).toHaveValue("");
});

test("a link to a list that the role does not have opens the approved articles", async () => {
  const asked = browse("/articles?view=review", { user: mentor });
  expect(await results()).toBeVisible();
  expect(screen.getByRole("tab", { name: "Approved articles" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  expect(asked()).toEqual([FIRST]);
});

test("an article leads to other articles about the same topic", async () => {
  const other = { id: "article-2", title: "Protect a branch", status: "approved" };
  mockApi({ "GET /knowledge/articles/article-1": { ...approved, related_articles: [other] } });
  show(<ArticleView id="article-1" />, junior);
  const related = await screen.findByRole("region", { name: "Related articles" });
  expect(within(related).getByRole("link", { name: "Protect a branch" })).toHaveAttribute(
    "href",
    "/articles/article-2",
  );
});
