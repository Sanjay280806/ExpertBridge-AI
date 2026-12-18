import type {
  Access,
  AnswerReview,
  Article,
  ArticleFormOptions,
  ArticleListItem,
  Person,
  RelatedDocument,
  Team,
  Ticket,
} from "@/types/api";

import { answer, mentor, type mockApi, reviewer, ticket } from "./helpers";

// One resolved ticket and the article written from it, for the tests of phase 4.

export const mentorPerson: Person = { id: mentor.id, name: mentor.name, job_title: null };
export const reviewerPerson: Person = { id: reviewer.id, name: reviewer.name, job_title: null };
export const GIT = { id: "category-git", name: "Version control" };
export const PAYMENTS: Team = { id: "team-payments", name: "Payments", department: "Engineering" };
export const PLATFORM: Team = { id: "team-platform", name: "Platform", department: "Engineering" };
export const EVERYONE: Access = { scope: "organisation", teams: [], roles: [], people: 0 };
export const PAYMENTS_ONLY: Access = { ...EVERYONE, scope: "team", teams: [PAYMENTS] };
export const GUIDE: RelatedDocument = { id: "source-guide", title: "Git guide" };
export const RULES: RelatedDocument = { id: "source-rules", title: "Branch rules" };

export const OPTIONS: ArticleFormOptions = {
  categories: [GIT, { id: "category-db", name: "Databases" }],
  teams: [PAYMENTS, PLATFORM],
  roles: ["junior", "mentor", "reviewer", "admin"],
  owners: [mentorPerson, { ...reviewerPerson, job_title: "Team lead" }],
};

export const RESOLUTION = "Run `git revert <commit>`.\nThen push the branch.";
export const CORRECTION = "Never use git reset on a shared branch.";
export const SUMMARY = "How to undo a commit that colleagues already use.";

export const review: AnswerReview = {
  id: "review-1",
  message_id: answer.id,
  ticket_id: ticket.id,
  verdict: "partially_correct",
  corrected_answer: CORRECTION,
  explanation: "Arun shared the branch with Lena.",
  suitable_for_reuse: true,
  reviewer: mentorPerson,
  created_at: "2026-12-01T12:00:00Z",
  label: "human_corrected",
};

export const resolved: Ticket = {
  ...ticket,
  status: "resolved",
  assigned_to: mentorPerson,
  category: GIT,
  tags: ["git", "undo"],
  description: "Customer Northwind is waiting, please help me.",
  attempted_steps: "I tried it on the laptop of Sam.",
  resolution_summary: RESOLUTION,
  resolved_at: "2026-12-01T13:00:00Z",
  answer_reviews: [review],
  allowed_actions: ["close", "reopen", "propose_article"],
};

export const draft: Article = {
  id: "article-1",
  title: ticket.title,
  summary: SUMMARY,
  status: "draft",
  changes_requested: false,
  is_new_version: false,
  change_summary: null,
  revises: null,
  next_version: null,
  category: GIT,
  tags: [],
  author: mentorPerson,
  owner: mentorPerson,
  access: EVERYONE,
  created_at: "2026-12-02T09:00:00Z",
  updated_at: "2026-12-02T09:00:00Z",
  published_at: null,
  body_markdown: "## Solution\n\nRun `git revert`.\nThen push the branch.",
  version: 1,
  approved_by: null,
  source_ticket: { id: ticket.id, ticket_number: ticket.ticket_number },
  related_documents: [],
  related_articles: [],
  own_feedback: null,
  own_flag: null,
  reviews: [],
  search_state: null,
  open_flags: [],
  quality: null,
  allowed_actions: ["edit", "submit"],
};

export const pending: Article = {
  ...draft,
  status: "pending_review",
  updated_at: "2026-12-02T10:00:00.123456Z",
  source_ticket: null,
  allowed_actions: ["review"],
};

export const approved: Article = {
  ...pending,
  status: "approved",
  updated_at: "2026-12-02T11:00:00Z",
  published_at: "2026-12-02T11:00:00Z",
  approved_by: reviewerPerson,
  search_state: "ready",
  allowed_actions: [],
};

/** A new version of the approved article. It waits for a reviewer, and has an ID of its own. */
export const newVersion: Article = {
  ...pending,
  id: "version-2",
  version: 2,
  is_new_version: true,
  change_summary: "It says how to undo several commits.",
  revises: { id: approved.id, title: approved.title, status: "approved" },
};

/** The article in a list. */
export const row: ArticleListItem = {
  id: "article-1",
  title: "Undo a commit",
  summary: SUMMARY,
  status: "draft",
  category: GIT,
  tags: ["git"],
  author: mentorPerson,
  owner: mentorPerson,
  access: EVERYONE,
  created_at: draft.created_at,
  updated_at: draft.updated_at,
  published_at: null,
  can_review: false,
  open_flags: null,
  changes_requested: false,
  version: 1,
  is_new_version: false,
};

/** The page of articles reads its list and filters from the address, as after a link. */
export const goTo = (address: string) => window.history.replaceState(null, "", address);

/** What was sent to change something, in order. */
export const sentTo = (calls: ReturnType<typeof mockApi>) =>
  calls.filter(({ method }) => method !== "GET").map(({ method, path }) => `${method} ${path}`);
