import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactNode } from "react";
import { vi } from "vitest";

import { SessionProvider } from "@/features/auth/session";
import type { Me, Message, Ticket } from "@/types/api";

export const junior: Me = {
  id: "junior-1",
  name: "Arun Kumar",
  email: "junior1@demo.expertbridge.example",
  job_title: "Junior developer",
  experience_level: "junior",
  roles: ["junior"],
  permissions: ["assistant.use", "tickets.create"],
  is_demo: true,
};

export const mentor: Me = {
  ...junior,
  id: "mentor-1",
  name: "Meera Iyer",
  roles: ["mentor"],
  permissions: ["assistant.use", "tickets.create", "tickets.work"],
};

export const answer: Message = {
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
  shared_context: { question: question.content, answer },
  resolution_summary: null,
  resolved_at: null,
  allowed_actions: ["reply"],
};

/** An error as the API sends it. */
export function failure(status: number, code: string, message: string) {
  return () => ({ status, body: { error: { code, message, details: [] } } });
}

type Reply = { status?: number; body: unknown };
type Call = { method: string; path: string; body: unknown; headers: Headers };

/** Answers API calls from a list such as { "GET /tickets/1": ticket }. Returns the calls made. */
export function mockApi(routes: Record<string, unknown | ((call: Call) => Reply)>): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", async (url: string, init: RequestInit = {}) => {
    const call: Call = {
      method: init.method ?? "GET",
      path: url.replace("/api/v1", ""),
      body: typeof init.body === "string" ? JSON.parse(init.body) : init.body,
      headers: new Headers(init.headers),
    };
    calls.push(call);
    const route = routes[`${call.method} ${call.path.split("?")[0]}`];
    if (route === undefined) throw new Error(`No test answer for ${call.method} ${call.path}`);
    const { status = 200, body } =
      typeof route === "function" ? (route as (call: Call) => Reply)(call) : { body: route };
    return new Response(status === 204 ? null : JSON.stringify(await body), { status });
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
