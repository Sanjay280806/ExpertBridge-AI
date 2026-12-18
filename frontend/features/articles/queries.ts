import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { toast } from "sonner";

import { api, ApiError, nextOffset } from "@/lib/api";
import { pollEvery } from "@/lib/polling";
import type {
  Article,
  ArticleChange,
  ArticleDecision,
  ArticleFeedback,
  ArticleFormOptions,
  ArticleInput,
  ArticleListItem,
  ArticleSubmission,
  ArticleTopics,
  ArticleVersion,
  NewArticleFlag,
  NewArticleInput,
  Page,
  RelatedDocument,
  Ticket,
} from "@/types/api";

import { isSaved } from "./article-form";

/**
 * "mine": the articles that you wrote or own, in every status. "review": those that wait for a
 * reviewer. "reported": those that readers reported as wrong. "archived": those out of use.
 */
export type ArticleListName = "mine" | "review" | "reported" | "archived";
export const ARTICLES_PER_PAGE = 20;

const ARTICLES = ["articles"];
const articleKey = (id: string) => [...ARTICLES, "one", id];

export function useArticles(view: ArticleListName, offset: number, enabled = true) {
  return useQuery({
    enabled,
    queryKey: [...ARTICLES, "list", view, offset],
    queryFn: () =>
      api<Page<ArticleListItem>>(
        `/knowledge/articles?view=${view}&limit=${ARTICLES_PER_PAGE}&offset=${offset}`,
      ),
    placeholderData: keepPreviousData,
    // Also for people who switched these notifications off.
    refetchInterval: pollEvery(() => 30_000),
  });
}

export type KnowledgeFilters = {
  search: string;
  category: string;
  tag: string;
  /** Empty for the best match of a search first, or without a search for the newest first. */
  sort: string;
  page: number;
};

/** The approved articles that the user may open. */
export function useKnowledgeBase({ search, category, tag, sort, page }: KnowledgeFilters) {
  const query = new URLSearchParams({
    view: "published",
    limit: String(ARTICLES_PER_PAGE),
    offset: String((page - 1) * ARTICLES_PER_PAGE),
  });
  if (search) query.set("search", search);
  if (category) query.set("category_id", category);
  if (tag) query.set("tag", tag);
  if (sort) query.set("sort", sort);
  return useQuery({
    queryKey: [...ARTICLES, "list", "published", query.toString()],
    queryFn: () => api<Page<ArticleListItem>>(`/knowledge/articles?${query}`),
    placeholderData: keepPreviousData,
  });
}

/** The categories and tags of the approved articles that the user may open. */
export function useArticleTopics() {
  return useQuery({
    queryKey: [...ARTICLES, "topics"],
    queryFn: () => api<ArticleTopics>("/knowledge/articles/topics"),
  });
}

export function useArticle(id: string) {
  return useQuery({
    queryKey: articleKey(id),
    queryFn: () => api<Article>(`/knowledge/articles/${id}`),
    // Also when a copy is in memory: an author or reviewer can have changed it a second ago.
    refetchOnMount: "always",
    // Follows an article until a reviewer has decided, and then until the AI can use it.
    refetchInterval: pollEvery<Article>((article) => {
      if (article?.search_state === "preparing") return 3_000;
      return article?.status === "pending_review" ? 15_000 : false;
    }),
  });
}

/**
 * Counts that a reader opened the article: once for each time the page is opened. Nothing is saved
 * about who it was, and nobody has to wait for it or hear that it failed.
 */
export function useCountView(article: Article | undefined) {
  const id = article?.allowed_actions.includes("rate") ? article.id : undefined;
  useEffect(() => {
    if (id) api(`/knowledge/articles/${id}/views`, { method: "POST" }).catch(() => {});
  }, [id]);
}

/** The approved versions. Not read before somebody opens the history. */
export function useArticleVersions(id: string) {
  return useQuery({
    queryKey: [...articleKey(id), "versions"],
    queryFn: () => api<ArticleVersion[]>(`/knowledge/articles/${id}/versions`),
  });
}

/** The ticket that a new article starts from. Always read again: it may have an article by now. */
export function useSourceTicket(id: string | undefined) {
  return useQuery({
    queryKey: ["tickets", id],
    queryFn: () => api<Ticket>(`/tickets/${id}`),
    enabled: Boolean(id),
    refetchOnMount: "always",
  });
}

/** The categories, teams, roles and people to choose from. Only for people who write articles. */
export function useArticleFormOptions() {
  return useQuery({
    queryKey: ["article-form-options"],
    queryFn: () => api<ArticleFormOptions>("/knowledge/articles/form-options"),
    staleTime: 5 * 60_000,
  });
}

/** The documents that the writer may use, and so may add to an article. */
export function useArticleDocuments(search: string) {
  return useInfiniteQuery({
    queryKey: ["article-documents", search],
    queryFn: ({ pageParam }) => {
      const query = new URLSearchParams({ limit: "10", offset: String(pageParam) });
      if (search) query.set("search", search);
      return api<Page<RelatedDocument>>(`/knowledge/articles/documents?${query}`);
    },
    initialPageParam: 0,
    getNextPageParam: nextOffset,
    placeholderData: keepPreviousData,
  });
}

/** Lists, the article itself and its ticket, which shows the status of the article. */
function useRefreshArticles() {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ARTICLES }),
      queryClient.invalidateQueries({ queryKey: ["tickets"] }),
    ]);
}

/** Every change answers with the whole article, so the page shows it at once. */
function useStoreArticle() {
  const queryClient = useQueryClient();
  return (article: Article) => queryClient.setQueryData(articleKey(article.id), article);
}

type SaveArticle = {
  input: ArticleInput;
  /** The copy that the form started from. Without it, something new is written. */
  saved?: Article;
  /** The approved article that a new version is written for. */
  versionOf?: Article;
  /** The ticket that a new article is written from. */
  ticketId: string | null;
};

/** The whole form, with what its writer saw of the article. */
function changeOf(seen: Article, input: ArticleInput): ArticleChange {
  return {
    ...input,
    seen_updated_at: seen.updated_at,
    seen_source_ids: seen.related_documents.map(({ id }) => id),
  };
}

export function useSaveArticle() {
  // Changes that got no answer. The API may have saved them all the same.
  const unanswered = useRef<ArticleInput[]>([]);

  async function change(seen: Article, input: ArticleInput) {
    const body = changeOf(seen, input);
    try {
      return await api<Article>(`/knowledge/articles/${seen.id}`, { method: "PATCH", body });
    } catch (error) {
      const isUnknown =
        error instanceof ApiError && (error.code === "UNREACHABLE" || error.status >= 500);
      if (isUnknown) unanswered.current.push(input);
      throw error;
    }
  }

  return useMutation({
    mutationFn: async ({ input, saved, versionOf, ticketId }: SaveArticle) => {
      if (!saved && versionOf) {
        const path = `/knowledge/articles/${versionOf.id}/versions`;
        return api<Article>(path, { method: "POST", body: changeOf(versionOf, input) });
      }
      if (!saved) {
        const body: NewArticleInput = { ...input, source_ticket_id: ticketId };
        return api<Article>("/knowledge/articles", { method: "POST", body });
      }
      try {
        return await change(saved, input);
      } catch (error) {
        // The API refuses when somebody else changed the article since, instead of undoing that.
        // But after a lost answer, this "somebody" can be the same person on this page.
        const isConflict = error instanceof ApiError && error.code === "ARTICLE_CHANGED";
        if (!isConflict || unanswered.current.length === 0) throw error;
        const now = await api<Article>(`/knowledge/articles/${saved.id}`);
        if (!unanswered.current.some((tried) => isSaved(tried, now))) throw error;
        return change(now, input);
      }
    },
    meta: { showsOwnError: true },
    onSuccess: useStoreArticle(),
    onSettled: useRefreshArticles(),
  });
}

export function useSubmitArticle() {
  const store = useStoreArticle();
  return useMutation({
    /** Sends the article as the writer saw it. The API refuses when it changed since. */
    mutationFn: ({ id, updated_at }: Article) => {
      const body: ArticleSubmission = { seen_updated_at: updated_at };
      return api<Article>(`/knowledge/articles/${id}/submit-review`, { method: "POST", body });
    },
    meta: { showsOwnError: true },
    onSuccess: (article) => {
      store(article);
      toast.success("Article sent for review");
    },
    onSettled: useRefreshArticles(),
  });
}

export type NewArticleReview = {
  decision: ArticleDecision;
  comments: string | null;
  /** The version that the reviewer read. The API refuses when the article changed since. */
  seen_updated_at: string;
};

const DECIDED: Record<ArticleDecision, string> = {
  approved: "Article approved",
  changes_requested: "Changes requested",
  rejected: "Article rejected",
};

export function useReviewArticle(id: string) {
  const store = useStoreArticle();
  return useMutation({
    mutationFn: (review: NewArticleReview) =>
      api<Article>(`/knowledge/articles/${id}/review`, { method: "POST", body: review }),
    meta: { showsOwnError: true },
    onSuccess: (article, { decision }) => {
      // A draft again, which the reviewer cannot open any more.
      if (decision !== "changes_requested") store(article);
      toast.success(DECIDED[decision]);
    },
    onSettled: useRefreshArticles(),
  });
}

/** A change of one article that shows a problem where it was made. */
function useArticleAction<Body>(id: string, action: string, done: string) {
  const store = useStoreArticle();
  return useMutation({
    mutationFn: (body: Body) =>
      api<Article>(`/knowledge/articles/${id}/${action}`, { method: "POST", body }),
    meta: { showsOwnError: true },
    onSuccess: (article) => {
      store(article);
      toast.success(done);
    },
    onSettled: useRefreshArticles(),
  });
}

export const useRateArticle = (id: string) =>
  useArticleAction<ArticleFeedback>(id, "feedback", "Thank you for your feedback");

export const useReportArticle = (id: string) =>
  useArticleAction<NewArticleFlag>(id, "flag", "Thank you. Your report was sent.");

export const useCloseReports = (id: string) =>
  useArticleAction<{ flag_ids: string[] }>(id, "close-flags", "Reports closed");

export const useArchiveArticle = (id: string) =>
  useArticleAction<{ reason: string; seen_updated_at: string }>(id, "archive", "Article archived");

export const useRestoreArticle = (id: string) =>
  useArticleAction<undefined>(id, "restore", "Article restored");

export function useRetryIndexing(id: string) {
  const store = useStoreArticle();
  return useMutation({
    mutationFn: () => api<Article>(`/knowledge/articles/${id}/retry-indexing`, { method: "POST" }),
    onSuccess: (article) => {
      store(article);
      toast.success("The article is being prepared again");
    },
    onSettled: useRefreshArticles(),
  });
}
