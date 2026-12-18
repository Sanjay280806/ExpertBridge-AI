import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { vi } from "vitest";

import { SessionProvider } from "@/features/auth/session";
import type { AnswerFacts, Me, Message, Ticket } from "@/types/api";

export const junior: Me = {
  id: "junior-1",
  name: "Arun Kumar",
  email: "junior1@demo.expertbridge.example",
  job_title: "Junior developer",
  experience_level: "junior",
  roles: ["junior"],
  permissions: ["assistant.use", "tickets.create", "mentors.request"],
  onboarding_date: null,
  avatar_url: null,
  is_demo: true,
  team: { id: "team-payments", name: "Payments", department: "Engineering" },
  department: "Engineering",
  onboarding_completed: true,
};

export const mentor: Me = {
  ...junior,
  id: "mentor-1",
  name: "Meera Iyer",
  roles: ["mentor"],
  permissions: [
    "assistant.use",
    "tickets.create",
    "tickets.work",
    "learning.assign",
    "mentoring.provide",
    "articles.propose",
  ],
};

export const reviewer: Me = {
  ...junior,
  id: "reviewer-1",
  name: "Priya Nair",
  roles: ["reviewer"],
  permissions: [
    "assistant.use",
    "tickets.create",
    "knowledge.manage",
    "answers.review",
    "articles.propose",
    "articles.review",
  ],
};

export const noFacts = {
  summary: "",
  general_explanation: "",
  needs_clarification: false,
  clarifying_question: null,
  recommend_escalation: false,
  escalation_reason: null,
  escalation_reasons: [],
  risk_level: null,
  category: null,
  suggested_next_steps: [],
  no_internal_source: false,
} satisfies AnswerFacts;

export const answer: Message = {
  ...noFacts,
  id: "answer-1",
  sender_type: "assistant",
  content: "Use `git revert` [S1].",
  content_format: "markdown",
  created_at: "2026-12-01T10:00:00Z",
  evidence_status: "supported",
  model_asked: true,
  simulated: false,
  kind: null,
  question_id: "question-1",
  replaces: null,
  superseded: false,
  ticket_id: null,
  ticket_number: null,
  ticket_status: null,
  sender_name: null,
  review_label: "ai_generated",
  human_review: null,
  sources: [
    {
      citation_number: 1,
      source_title: "Git Workflow",
      page_or_section: "Undoing a commit",
      excerpt: "Run git revert to undo a shared commit.",
    },
  ],
};

export const question: Message = {
  ...answer,
  id: "question-1",
  sender_type: "user",
  content: "How do I undo a commit?",
  evidence_status: null,
  question_id: null,
  sources: [],
  review_label: null,
};

export const ticket: Ticket = {
  id: "ticket-1",
  ticket_number: "EB-000001",
  title: "Cannot undo a commit",
  priority: "normal",
  status: "open",
  created_by: { id: junior.id, name: junior.name, job_title: null },
  assigned_to: null,
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-01T10:00:00Z",
  description: "Please help",
  category: null,
  tags: [],
  attempted_steps: null,
  expected_outcome: null,
  urgent_reason: null,
  preferred_mentor: null,
  preferred_team: null,
  shared_context: {
    messages: [
      {
        id: question.id,
        sender_type: "user",
        content: question.content,
        created_at: question.created_at,
        answer: null,
        review_label: null,
      },
      {
        id: answer.id,
        sender_type: "assistant",
        content: answer.content,
        created_at: answer.created_at,
        answer,
        review_label: "ai_generated",
      },
    ],
  },
  resolution_summary: null,
  resolved_at: null,
  closed_at: null,
  routing_reason: null,
  conversation_id: null,
  first_response_at: null,
  allowed_actions: ["reply"],
  answer_reviews: [],
  article: null,
  article_owner: null,
};

/** An error as the API sends it. */
export function failure(status: number, code: string, message: string) {
  return () => ({ status, body: { error: { code, message, details: [] } } });
}

type Reply = { status?: number; body: unknown };

/** A streamed answer as the API sends it: server-sent events, one per [name, data] pair. */
export class Sse {
  constructor(readonly events: [string, unknown][]) {}
  toString() {
    return this.events
      .map(([name, data]) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`)
      .join("");
  }
}
export const sse = (...events: [string, unknown][]) => new Sse(events);
export type Call = { method: string; path: string; body: unknown; headers: Headers };

/** The bell in the app shell asks this on every page, so a test only names it when it matters. */
// Answers that most pages need and few tests care about. A test can give its own instead.
const ALWAYS: Record<string, unknown> = {
  "GET /notifications/unread-count": { unread: 0 },
  "GET /users/me/interests": { categories: [], selected: [] },
  "GET /learning/assignments/me": [],
  // Slice 5.7: no mentor to share with, no history, confidence checks off.
  "GET /learning/sharing": { mentor: null, shared: false, shared_since: null },
  "GET /learning/progress/me/history": [],
  "GET /learning/settings": { confidence_checks: false },
  "GET /learning/mentees": [],
  "GET /confidence-checks/me": [],
};

/** Answers API calls from a list such as { "GET /tickets/1": ticket }. Returns the calls made. */
export function mockApi(
  routes: Record<string, unknown | ((call: Call) => Reply | Promise<Reply>)>,
): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", async (url: string, init: RequestInit = {}) => {
    const call: Call = {
      method: init.method ?? "GET",
      path: url.replace("/api/v1", ""),
      body: typeof init.body === "string" ? JSON.parse(init.body) : init.body,
      headers: new Headers(init.headers),
    };
    calls.push(call);
    const name = `${call.method} ${call.path.split("?")[0]}`;
    const route = routes[name] ?? ALWAYS[name];
    if (route === undefined) throw new Error(`No test answer for ${call.method} ${call.path}`);
    const { status = 200, body } =
      typeof route === "function"
        ? await (route as (call: Call) => Reply | Promise<Reply>)(call)
        : { body: route };
    const value = await body;
    if (value instanceof ReadableStream) {
      return new Response(value, { status, headers: { "Content-Type": "text/event-stream" } });
    }
    if (value instanceof Sse) {
      return new Response(String(value), {
        status,
        headers: { "Content-Type": "text/event-stream" },
      });
    }
    return new Response(status === 204 ? null : JSON.stringify(value), { status });
  });
  return calls;
}

export function show(
  element: ReactNode,
  user?: Me,
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } }),
) {
  if (user) client.setQueryData(["me"], user);
  return render(
    <QueryClientProvider client={client}>
      {user ? <SessionProvider>{element}</SessionProvider> : element}
    </QueryClientProvider>,
  );
}

/**
 * Puts a whole text into a field at once. Typing waits after every key, on Windows about 15 ms, and
 * with a long text a test can run out of time on a busy computer.
 */
export async function fill(field: HTMLElement, text: string) {
  await userEvent.clear(field);
  await userEvent.paste(text);
}
