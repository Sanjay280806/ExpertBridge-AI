import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";

import { createQueryClient } from "@/app/providers";
import { AppShell } from "@/components/app-shell";
import { Toaster } from "@/components/ui/sonner";
import { AIHealthView } from "@/features/admin/ai-health-view";
import { StatusView } from "@/features/admin/status-view";
import { AssistantView } from "@/features/assistant/assistant-view";
import { LoginForm } from "@/features/auth/login-form";
import { RequirePermission } from "@/features/auth/session";
import { HomeView } from "@/features/dashboard/home-view";
import { KnowledgeView } from "@/features/knowledge/knowledge-view";
import { SourceDetailView } from "@/features/knowledge/source-detail-view";
import { TicketView } from "@/features/tickets/ticket-view";
import type { AIHealth, IngestionHealth, KnowledgeSource, Me, Message } from "@/types/api";

import { answer, failure, junior, mentor, mockApi, question, show, sse, ticket } from "./helpers";
import { routerPush } from "./setup";

beforeEach(() => routerPush.mockClear());

// --- Signing in and navigation -------------------------------------------------------------------

test("the login form checks its fields before sending", async () => {
  const calls = mockApi({});
  show(<LoginForm />);
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByText("Enter your work email address")).toBeInTheDocument();
  expect(screen.getByText("Enter your password")).toBeInTheDocument();
  expect(calls).toHaveLength(0);
});

test("a refused login is explained", async () => {
  mockApi({
    "POST /auth/login": failure(401, "INVALID_CREDENTIALS", "Email or password is incorrect."),
  });
  show(<LoginForm />);
  await userEvent.type(screen.getByLabelText("Work email"), "a@b.co");
  await userEvent.type(screen.getByLabelText("Password"), "wrong");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Email or password is incorrect.");
  expect(routerPush).not.toHaveBeenCalled();
});

const admin: Me = {
  ...junior,
  roles: ["admin"],
  permissions: ["assistant.use", "tickets.create", "knowledge.manage", "system.view"],
};

test.each([
  ["a junior", junior, ["Home", "AI assistant", "My tickets"]],
  ["a mentor", mentor, ["Home", "AI assistant", "My tickets", "Mentor queue"]],
  [
    "an admin",
    admin,
    ["Home", "AI assistant", "My tickets", "Company documents", "AI health", "System status"],
  ],
])("the menu shows %s only their pages", (_, user, expected) => {
  mockApi({ "GET /ai/status": { mode: "live" } });
  show(<AppShell>Page</AppShell>, user);
  const menu = screen.getByRole("navigation", { name: "Main" });
  const labels = within(menu)
    .getAllByRole("link")
    .map((link) => link.textContent);
  expect(labels).toEqual(expected);
});

test.each([
  ["simulated", /answers are simulated/],
  ["not_configured", /no AI model is connected/],
])("the %s mode is always visible", async (mode, text) => {
  mockApi({ "GET /ai/status": { mode } });
  show(<AppShell>Page</AppShell>, junior);
  expect(await screen.findByText(text)).toBeInTheDocument();
});

test.each([
  ["the session is open", { status: 204, body: undefined }, true],
  ["the session has ended", failure(401, "NOT_AUTHENTICATED", "Please sign in.")(), true],
  ["the server does not answer", failure(503, "X", "Try again in a moment.")(), false],
])("signing out when %s", async (_, reply, leaves) => {
  const assign = vi.fn();
  vi.stubGlobal("location", { ...window.location, assign });
  mockApi({ "GET /ai/status": { mode: "live" }, "POST /auth/logout": () => reply });
  show(
    <>
      <AppShell>Page</AppShell>
      <Toaster />
    </>,
    junior,
    createQueryClient(),
  );
  await userEvent.click(screen.getByRole("button", { name: "Sign out" }));
  if (leaves) {
    await waitFor(() => expect(assign).toHaveBeenCalledWith("/login"));
    expect(screen.queryByText("Your session has ended")).not.toBeInTheDocument();
  } else {
    expect(await screen.findByText("Try again in a moment.")).toBeInTheDocument();
    expect(assign).not.toHaveBeenCalled();
  }
});

test("a page without permission explains why", () => {
  show(<RequirePermission permission="knowledge.manage">Secret</RequirePermission>, junior);
  expect(screen.queryByText("Secret")).not.toBeInTheDocument();
  expect(screen.getByText("You do not have access to this page")).toBeInTheDocument();
});

// --- Conversation --------------------------------------------------------------------------------

function conversationApi(items: Message[], more: Parameters<typeof mockApi>[0] = {}) {
  const conversation = { id: "c1", title: "Undo a commit", status: "active" };
  return mockApi({
    "GET /ai/status": { mode: "live" },
    "GET /conversations": { items: [], total: 0 },
    "GET /conversations/c1": conversation,
    "GET /conversations/c1/messages": { items, total: items.length },
    ...more,
  });
}

test("an answer shows its source, and the passage opens from the citation", async () => {
  conversationApi([question, answer]);
  show(<AssistantView conversationId="c1" />, junior);
  const card = await screen.findByRole("article", { name: "AI answer" });
  expect(card).toHaveTextContent("AI-generated; verify important guidance.");
  expect(card).toHaveTextContent("Git Workflow · Undoing a commit");
  await userEvent.click(within(card).getByRole("button", { name: "Show source 1" }));
  const panel = await screen.findByRole("dialog");
  expect(panel).toHaveTextContent("Run git revert to undo a shared commit.");
  await userEvent.keyboard("{Escape}");
  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  expect(within(card).getByRole("button", { name: "Show source 1" })).toHaveFocus();
});

test("the source panel shows a passage word for word", async () => {
  const excerpt = "Step 1: stop\nStep 2: copy\n# only on Mondays\ncp /etc/*.conf /backup/*.conf";
  const source = { ...answer.sources[0], excerpt };
  conversationApi([question, { ...answer, sources: [source] }]);
  show(<AssistantView conversationId="c1" />, junior);
  await userEvent.click(await screen.findByRole("button", { name: "Show source 1" }));
  const passage = within(await screen.findByRole("dialog")).getByText(/Step 1/);
  expect(passage.textContent).toBe(excerpt);
  expect(passage).toHaveClass("whitespace-pre-wrap");
});

test.each([
  [false, "No approved document fits this question, so the AI model was not asked."],
  [true, "The AI model read the closest passages but gave no answer with a valid source."],
])("a fixed text is not presented as AI-generated (model asked: %s)", async (asked, reason) => {
  const reply = { ...answer, content: "I do not know.", model_asked: asked, sources: [] };
  conversationApi([question, { ...reply, evidence_status: "insufficient" }]);
  show(<AssistantView conversationId="c1" />, junior);
  const card = await screen.findByRole("article", { name: "AI assistant" });
  expect(card).toHaveTextContent("Not enough evidence");
  expect(card).toHaveTextContent(`Standard text, not written by the AI. ${reason}`);
  expect(card).not.toHaveTextContent("AI-generated");
});

test.each([
  ["supported", "AI answer", "Supported by company documents"],
  ["partially_supported", "AI answer", "Partly supported"],
  ["conflicting", "AI answer", "Sources disagree"],
  ["general_knowledge_only", "AI answer", "General knowledge only"],
  ["insufficient", "AI assistant", "Not enough evidence"],
] as const)("evidence status %s has its own label", async (status, name, label) => {
  conversationApi([question, { ...answer, evidence_status: status }]);
  show(<AssistantView conversationId="c1" />, junior);
  const card = await screen.findByRole("article", { name });
  expect(card).toHaveTextContent(label);
  expect(card).not.toHaveTextContent("No relevant internal source found");
});

test("general knowledge is kept apart from company facts", async () => {
  const reply = {
    ...answer,
    summary: "Undo with git revert.",
    general_explanation: "A revert adds a new commit.",
    suggested_next_steps: ["Run git log", "Ask your mentor"],
  };
  conversationApi([question, reply]);
  show(<AssistantView conversationId="c1" />, junior);
  const card = await screen.findByRole("article", { name: "AI answer" });
  expect(card).toHaveTextContent("Undo with git revert.");
  const general = within(card).getByRole("region", { name: "General explanation" });
  expect(general).toHaveTextContent("not from company documents");
  expect(general).toHaveTextContent("A revert adds a new commit.");
  expect(general).not.toHaveTextContent("git revert [");
  const steps = within(card).getByRole("region", { name: "Suggested next steps" });
  expect(
    within(steps)
      .getAllByRole("listitem")
      .map((item) => item.textContent),
  ).toEqual(["Run git log", "Ask your mentor"]);
});

test("an answer from general knowledge says that no internal source was found", async () => {
  const reply = {
    ...answer,
    evidence_status: "general_knowledge_only" as const,
    content: "A thread runs inside a process.",
    sources: [],
    no_internal_source: true,
  };
  conversationApi([question, reply]);
  show(<AssistantView conversationId="c1" />, junior);
  const card = await screen.findByRole("article", { name: "AI answer" });
  expect(card).toHaveTextContent("No relevant internal source found");
  expect(within(card).getByRole("region", { name: "General explanation" })).toHaveTextContent(
    "A thread runs inside a process.",
  );
  expect(card).toHaveTextContent("It is not company policy");
});

test("a clarifying question is shown to the junior", async () => {
  const reply = {
    ...answer,
    evidence_status: "insufficient" as const,
    content: "I need a little more detail before I can answer this reliably.",
    sources: [],
    needs_clarification: true,
    clarifying_question: "Which database do you mean?",
  };
  conversationApi([question, reply]);
  show(<AssistantView conversationId="c1" />, junior);
  const card = await screen.findByRole("article", { name: "AI assistant" });
  expect(within(card).getByRole("region", { name: "Question for you" })).toHaveTextContent(
    "Which database do you mean?",
  );
});

test("a risky answer recommends a mentor, with reasons and a high-priority ticket", async () => {
  const reply = {
    ...answer,
    risk_level: "high" as const,
    recommend_escalation: true,
    escalation_reasons: ["It concerns production or customer data."],
  };
  conversationApi([question, reply]);
  show(<AssistantView conversationId="c1" />, junior);
  const card = await screen.findByRole("article", { name: "AI answer" });
  expect(within(card).getByRole("note")).toHaveTextContent("High risk.");
  const advice = within(card).getByRole("region", { name: "Mentor recommendation" });
  expect(advice).toHaveTextContent("We recommend asking a mentor");
  expect(advice).toHaveTextContent("It concerns production or customer data.");
  // One button only, beside the reasons.
  expect(screen.getAllByRole("button", { name: "Ask a senior employee" })).toHaveLength(1);
  await userEvent.click(within(advice).getByRole("button", { name: "Ask a senior employee" }));
  const dialog = await screen.findByRole("dialog");
  expect(within(dialog).getByLabelText("Priority")).toHaveValue("high");
  const description = within(dialog).getByLabelText("What do you need help with?");
  expect((description as HTMLTextAreaElement).value).toContain(
    "- It concerns production or customer data.",
  );
});

test("a low-risk supported answer shows no recommendation, but a mentor can still be asked", async () => {
  conversationApi([question, answer]);
  show(<AssistantView conversationId="c1" />, junior);
  const card = await screen.findByRole("article", { name: "AI answer" });
  expect(within(card).queryByRole("region", { name: "Mentor recommendation" })).toBeNull();
  expect(within(card).queryByRole("note")).toBeNull();
  expect(within(card).getByRole("button", { name: "Ask a senior employee" })).toBeVisible();
});

test("the latest question can be edited, and the edit replaces it", async () => {
  const calls = conversationApi([question, answer], {
    "POST /conversations/c1/messages/stream": () => ({
      status: 503,
      body: { error: { code: "X", message: "Busy.", details: [] } },
    }),
  });
  show(<AssistantView conversationId="c1" />, junior);
  await userEvent.click(await screen.findByRole("button", { name: "Edit" }));
  const box = screen.getByLabelText("Your question");
  await userEvent.clear(box);
  await userEvent.type(box, "How do I undo a pushed commit?");
  await userEvent.click(screen.getByRole("button", { name: "Ask this instead" }));
  await waitFor(() =>
    expect(calls.find((call) => call.method === "POST")?.body).toEqual({
      content: "How do I undo a pushed commit?",
      replaces: "question-1",
    }),
  );
});

test("an earlier version of a question is labelled and cannot be edited", async () => {
  const old = { ...question, superseded: true };
  const newer = {
    ...question,
    id: "question-2",
    content: "Better question?",
    replaces: "question-1",
  };
  conversationApi([old, answer, newer, { ...answer, id: "answer-2", question_id: "question-2" }]);
  show(<AssistantView conversationId="c1" />, junior);
  const questions = await screen.findAllByRole("region", { name: "Your question" });
  expect(questions[0]).toHaveTextContent("Earlier version");
  expect(questions[1]).toHaveTextContent("Edited");
  expect(screen.getAllByRole("button", { name: "Edit" })).toHaveLength(1);
});

test("an archived conversation can be restored, but not asked in", async () => {
  const calls = conversationApi([question, answer], {
    "GET /conversations/c1": {
      id: "c1",
      title: "Undo a commit",
      status: "archived",
      escalated: false,
    },
    "PATCH /conversations/c1": {
      id: "c1",
      title: "Undo a commit",
      status: "active",
      escalated: false,
    },
  });
  show(<AssistantView conversationId="c1" />, junior);
  expect(await screen.findByText(/This conversation is archived/)).toBeVisible();
  expect(screen.queryByLabelText("Write your question")).toBeNull();
  expect(screen.queryByRole("button", { name: "Edit" })).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Restore" }));
  await waitFor(() =>
    expect(calls.find((call) => call.method === "PATCH")?.body).toEqual({ status: "active" }),
  );
});

test("a conversation can be renamed", async () => {
  const calls = conversationApi([question, answer], {
    "PATCH /conversations/c1": { id: "c1", title: "Git help", status: "active", escalated: false },
  });
  show(<AssistantView conversationId="c1" />, junior);
  await userEvent.click(await screen.findByRole("button", { name: "Rename" }));
  const name = screen.getByLabelText("Conversation name");
  await userEvent.clear(name);
  await userEvent.type(name, "Git help{Enter}");
  await waitFor(() =>
    expect(calls.find((call) => call.method === "PATCH")?.body).toEqual({ title: "Git help" }),
  );
  expect(await screen.findByRole("heading", { name: "Git help" })).toBeVisible();
});

test("the conversation list searches and shows archived conversations and mentor status", async () => {
  const row = {
    id: "c2",
    title: "Branch names",
    status: "active",
    created_at: answer.created_at,
    updated_at: answer.created_at,
    escalated: true,
  };
  const calls = conversationApi([question, answer], {
    "GET /conversations": ({ path }: { path: string }) => ({
      body: {
        items: path.includes("search=branch") || path.includes("status=archived") ? [row] : [],
        total: 1,
      },
    }),
  });
  show(<AssistantView conversationId="c1" />, junior);
  const search = (await screen.findAllByLabelText("Search your conversations"))[0];
  await userEvent.type(search, "branch");
  const list = (await screen.findAllByRole("navigation", { name: "Your conversations" }))[0];
  await waitFor(() => expect(list).toHaveTextContent("Branch names"));
  expect(list).toHaveTextContent("Sent to a mentor");
  await userEvent.click(screen.getAllByRole("button", { name: "Archived" })[0]);
  await waitFor(() =>
    expect(calls.some((call) => call.path.includes("status=archived"))).toBe(true),
  );
});

test("a question that could not be sent is kept and can be sent again", async () => {
  let attempts = 0;
  const calls = conversationApi([question, answer], {
    "POST /conversations/c1/messages/stream": () => {
      attempts += 1;
      return { status: 503, body: { error: { code: "X", message: "Busy.", details: [] } } };
    },
  });
  show(<AssistantView conversationId="c1" />, junior);
  await userEvent.type(
    await screen.findByLabelText("Write your question"),
    "My new question{Enter}",
  );
  expect(await screen.findByText("This question was not sent")).toBeInTheDocument();
  expect(screen.getByText("My new question")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Send again" }));
  await waitFor(() => expect(attempts).toBe(2));
  const sent = calls.filter((call) => call.method === "POST").map((call) => call.body);
  expect(sent).toEqual([{ content: "My new question" }, { content: "My new question" }]);
});

test("another person's conversation is simply not found", async () => {
  const notFound = failure(404, "NOT_FOUND", "We could not find this.");
  conversationApi([], {
    "GET /conversations/c1": notFound,
    "GET /conversations/c1/messages": notFound,
  });
  show(<AssistantView conversationId="c1" />, junior);
  expect(await screen.findByText("This conversation was not found")).toBeInTheDocument();
});

test("the answer appears while it is written, and its sources only once it is checked", async () => {
  const items: Message[] = [];
  let push: (text: string) => void = () => {};
  let close = () => {};
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      const bytes = new TextEncoder();
      push = (text) => controller.enqueue(bytes.encode(text));
      close = () => controller.close();
    },
  });
  conversationApi(items, {
    "POST /conversations/c1/messages/stream": () => {
      items.push(question);
      return { body: stream };
    },
  });
  show(<AssistantView conversationId="c1" />, junior);
  await userEvent.type(
    await screen.findByLabelText("Write your question"),
    `${question.content}{Enter}`,
  );
  push(String(sse(["question", question], ["delta", { text: "Use `git " }])));
  push(String(sse(["delta", { text: "revert` [S1]. <script>window.hacked=1</script>" }])));
  const draft = await screen.findByRole("article", { name: "AI answer being written" });
  await waitFor(() => expect(draft).toHaveTextContent("Use git revert [S1]."));
  expect(draft).toHaveTextContent("Not checked yet.");
  expect(within(draft).queryByRole("button", { name: /Show source/ })).toBeNull();
  expect(draft.querySelector("script")).toBeNull();

  items.push(answer);
  push(String(sse(["reply", answer])));
  close();
  const card = await screen.findByRole("article", { name: "AI answer" });
  expect(within(card).getByRole("button", { name: "Show source 1" })).toBeInTheDocument();
  expect(screen.queryByRole("article", { name: "AI answer being written" })).toBeNull();
  expect((window as unknown as { hacked?: number }).hacked).toBeUndefined();
});

test("an answer that starts again clears what was shown so far", async () => {
  const items: Message[] = [];
  conversationApi(items, {
    "POST /conversations/c1/messages/stream": () => {
      items.push(question, answer);
      return {
        body: sse(
          ["question", question],
          ["delta", { text: "A wrong start" }],
          ["restart", {}],
          ["reply", answer],
        ),
      };
    },
  });
  show(<AssistantView conversationId="c1" />, junior);
  await userEvent.type(
    await screen.findByLabelText("Write your question"),
    `${question.content}{Enter}`,
  );
  expect(await screen.findByRole("article", { name: "AI answer" })).toBeInTheDocument();
  expect(screen.queryByText("A wrong start")).toBeNull();
});

test("a failure while the answer is written is shown, and the question is kept", async () => {
  const items: Message[] = [];
  conversationApi(items, {
    "POST /conversations/c1/messages/stream": () => {
      items.push(question);
      return {
        body: sse(["question", question], ["failed", { message: "The AI model stopped." }]),
      };
    },
  });
  show(<AssistantView conversationId="c1" />, junior);
  await userEvent.type(
    await screen.findByLabelText("Write your question"),
    `${question.content}{Enter}`,
  );
  expect(await screen.findByRole("alert")).toHaveTextContent("The AI model stopped.");
  expect(screen.getByText(question.content)).toBeInTheDocument();
});

test("the whole answer can be copied", async () => {
  const writeText = vi.fn().mockResolvedValue(undefined);
  vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
  conversationApi([question, answer]);
  show(<AssistantView conversationId="c1" />, junior);
  const card = await screen.findByRole("article", { name: "AI answer" });
  await userEvent.click(within(card).getByRole("button", { name: "Copy answer" }));
  expect(writeText).toHaveBeenCalledOnce();
  const copied = writeText.mock.calls[0][0] as string;
  expect(copied).toContain("Use `git revert` [S1].");
  expect(copied).toContain("Git Workflow");
});

// --- Rating and reporting answers (slice 2.9) ----------------------------------------------------

test("“Not helpful” is saved and opens the form to ask a senior employee", async () => {
  const calls = conversationApi([question, answer], {
    "POST /messages/answer-1/feedback": ({ body }: { body: unknown }) => ({
      body: { reason: null, ...(body as object) },
    }),
  });
  show(<AssistantView conversationId="c1" />, junior);
  const card = await screen.findByRole("article", { name: "AI answer" });
  await userEvent.click(within(card).getByRole("button", { name: "Not helpful" }));

  const dialog = await screen.findByRole("dialog", { name: "Ask a senior employee" });
  const description = within(dialog).getByLabelText("What do you need help with?");
  await waitFor(() =>
    expect((description as HTMLTextAreaElement).value).toContain("The AI answer did not help me."),
  );
  expect(calls.find((call) => call.path === "/messages/answer-1/feedback")?.body).toEqual({
    rating: "not_helpful",
  });
  await userEvent.keyboard("{Escape}");

  expect(within(card).getByRole("button", { name: "Not helpful" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  const advice = within(card).getByRole("region", { name: "Mentor recommendation" });
  expect(advice).toHaveTextContent("You said this answer did not help.");
  // The reason is optional, and asked for after the rating.
  await userEvent.type(within(card).getByLabelText("What was wrong? (optional)"), "Wrong branch");
  await userEvent.click(within(card).getByRole("button", { name: "Save reason" }));
  await waitFor(() =>
    expect(
      calls.filter((call) => call.path === "/messages/answer-1/feedback").at(-1)?.body,
    ).toEqual({ rating: "not_helpful", reason: "Wrong branch" }),
  );
  await waitFor(() =>
    expect(within(card).queryByLabelText("What was wrong? (optional)")).not.toBeInTheDocument(),
  );
}, 15_000);

test("“Helpful” is saved without opening anything", async () => {
  conversationApi([question, answer], {
    "POST /messages/answer-1/feedback": { rating: "helpful", reason: null },
  });
  show(<AssistantView conversationId="c1" />, junior);
  const card = await screen.findByRole("article", { name: "AI answer" });
  await userEvent.click(within(card).getByRole("button", { name: "Helpful" }));
  await waitFor(() =>
    expect(within(card).getByRole("button", { name: "Helpful" })).toHaveAttribute(
      "aria-pressed",
      "true",
    ),
  );
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(within(card).queryByRole("region", { name: "Mentor recommendation" })).toBeNull();
});

test("a report says what is shared, needs a reason, and then offers a senior employee", async () => {
  const calls = conversationApi([question, answer], {
    "POST /messages/answer-1/report": () => ({
      status: 201,
      body: { reason: "unsafe", details: "Deletes data", created_at: "2026-12-01T11:00:00Z" },
    }),
  });
  show(<AssistantView conversationId="c1" />, junior);
  const card = await screen.findByRole("article", { name: "AI answer" });
  await userEvent.click(within(card).getByRole("button", { name: "Report" }));
  const dialog = await screen.findByRole("dialog", { name: "Report this answer" });
  expect(within(dialog).getByRole("note")).toHaveTextContent(
    "Your question and this answer will be shared with reviewers",
  );
  expect(within(dialog).getByRole("note")).toHaveTextContent(
    "The rest of your conversation stays private",
  );

  await userEvent.click(within(dialog).getByRole("button", { name: "Send report" }));
  expect(within(dialog).getByText("Choose what is wrong")).toBeInTheDocument();
  expect(calls.some((call) => call.path === "/messages/answer-1/report")).toBe(false);

  await userEvent.click(within(dialog).getByRole("radio", { name: /Unsafe/ }));
  await userEvent.type(within(dialog).getByLabelText("Details (optional)"), "Deletes data");
  await userEvent.click(within(dialog).getByRole("button", { name: "Send report" }));
  expect(await within(dialog).findByText("Thank you for the report")).toBeInTheDocument();
  expect(calls.find((call) => call.path === "/messages/answer-1/report")?.body).toEqual({
    reason: "unsafe",
    details: "Deletes data",
  });

  await userEvent.click(within(dialog).getByRole("button", { name: "Ask a senior employee" }));
  const form = await screen.findByRole("dialog", { name: "Ask a senior employee" });
  expect(within(form).getByLabelText("Priority")).toHaveValue("high");
  expect(
    (within(form).getByLabelText("What do you need help with?") as HTMLTextAreaElement).value,
  ).toContain("I reported the AI answer as unsafe. Deletes data");
});

test("a reported answer says so, and cannot be reported twice", async () => {
  const reported: Message = {
    ...answer,
    report: { reason: "outdated", details: null, created_at: "2026-12-01T11:00:00Z" },
  };
  conversationApi([question, reported]);
  show(<AssistantView conversationId="c1" />, junior);
  const card = await screen.findByRole("article", { name: "AI answer" });
  expect(within(card).getByText(/You reported this answer as outdated/)).toBeInTheDocument();
  expect(within(card).queryByRole("button", { name: "Report" })).toBeNull();
  expect(within(card).getByRole("region", { name: "Mentor recommendation" })).toHaveTextContent(
    "You reported this answer.",
  );
});

test("reviewers see reported answers on their home page, and others do not", async () => {
  const report = {
    id: "r1",
    reason: "outdated",
    details: "We use main now.",
    status: "open",
    created_at: "2026-12-01T11:00:00Z",
    question: question.content,
    answer,
  };
  const dashboard = {
    employee: { recent_conversations: [], open_tickets: { items: [], total: 0 } },
    mentor: null,
    knowledge: null,
  };
  const calls = mockApi({
    "GET /dashboard": dashboard,
    "GET /reports": { items: [report], total: 1 },
  });
  const reviewer: Me = {
    ...junior,
    roles: ["reviewer"],
    permissions: ["assistant.use", "tickets.create", "knowledge.manage", "answers.review"],
  };
  const { unmount } = show(<HomeView />, reviewer);
  const item = await screen.findByRole("article", { name: "Answer reported as outdated" });
  expect(item).toHaveTextContent("We use main now.");
  expect(item).toHaveTextContent(question.content);
  expect(within(item).getByRole("article", { name: "AI answer" })).toHaveTextContent("git revert");
  expect(within(item).queryByRole("button", { name: /Helpful|Report|Ask a senior/ })).toBeNull();
  unmount();

  calls.length = 0;
  show(<HomeView />, junior);
  await screen.findByRole("heading", { name: /Your open tickets/ });
  expect(screen.queryByRole("heading", { name: /Reported AI answers/ })).toBeNull();
  expect(calls.some((call) => call.path.startsWith("/reports"))).toBe(false);
});

// --- When something fails (slice 2.10) -----------------------------------------------------------

test("a question above the limit is stopped before sending, and the text stays", async () => {
  const calls = conversationApi([question, answer], {
    "GET /ai/status": { mode: "live", max_question_chars: 300 },
  });
  show(<AssistantView conversationId="c1" />, junior);
  const box = await screen.findByLabelText("Write your question");
  await waitFor(() => expect(calls.some((call) => call.path === "/ai/status")).toBe(true));
  await userEvent.click(box);
  await userEvent.paste("x".repeat(301));
  expect(await screen.findByText("301 / 300")).toBeInTheDocument();
  await userEvent.keyboard("{Enter}");
  expect(
    await screen.findByText(/Your question is too long. Keep it under 300 characters/),
  ).toBeInTheDocument();
  expect((box as HTMLTextAreaElement).value).toHaveLength(301);
  expect(calls.some((call) => call.path.endsWith("/messages/stream"))).toBe(false);
});

test("too many questions: the reason is shown, and the question can go to a senior", async () => {
  conversationApi([question, answer], {
    "POST /conversations/c1/messages/stream": failure(
      429,
      "RATE_LIMITED",
      "You are asking questions very quickly. Please wait a minute.",
    ),
  });
  show(<AssistantView conversationId="c1" />, junior);
  await userEvent.type(
    await screen.findByLabelText("Write your question"),
    "Why is CI red?{Enter}",
  );
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("This question was not sent");
  expect(alert).toHaveTextContent("You are asking questions very quickly");
  expect(within(alert).getByRole("button", { name: "Send again" })).toBeInTheDocument();

  await userEvent.click(within(alert).getByRole("button", { name: "Ask a senior employee" }));
  const dialog = await screen.findByRole("dialog", { name: "Ask a senior employee" });
  expect(within(dialog).getByLabelText("Title")).toHaveValue("Why is CI red?");
  expect(
    (within(dialog).getByLabelText("What do you need help with?") as HTMLTextAreaElement).value,
  ).toContain("Why is CI red?");
  expect(within(dialog).getByText(/Nothing from your AI conversations is shared/)).toBeVisible();
}, 15_000);

test("with no connection the question is kept and can be sent again", async () => {
  let online = false;
  const items: Message[] = [question, answer];
  conversationApi(items, {
    "POST /conversations/c1/messages/stream": () => {
      if (!online) throw new TypeError("Failed to fetch");
      const asked = { ...question, id: "question-2", content: "Still there?" };
      const reply = { ...answer, id: "answer-2", question_id: "question-2" };
      items.push(asked, reply);
      return { body: sse(["question", asked], ["reply", reply]) };
    },
  });
  show(<AssistantView conversationId="c1" />, junior);
  await userEvent.type(await screen.findByLabelText("Write your question"), "Still there?{Enter}");
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("The server could not be reached");
  expect(alert).toHaveTextContent("Still there?");
  online = true;
  await userEvent.click(within(alert).getByRole("button", { name: "Send again" }));
  await waitFor(() =>
    expect(screen.getAllByRole("article", { name: "AI answer" })).toHaveLength(2),
  );
}, 15_000);

test("the source panel marks the words of the question in the passage", async () => {
  conversationApi([question, answer]);
  show(<AssistantView conversationId="c1" />, junior);
  const card = await screen.findByRole("article", { name: "AI answer" });
  await userEvent.click(within(card).getByRole("button", { name: "Show source 1" }));
  const panel = await screen.findByRole("dialog", { name: "Sources for this answer" });
  const marked = [...panel.querySelectorAll("mark")].map((mark) => mark.textContent);
  // "How do I undo a commit?" and "Run git revert to undo a shared commit."
  expect(marked).toEqual(expect.arrayContaining(["undo", "commit"]));
  expect(within(panel).getByText(/Run git revert to/)).toHaveTextContent(
    "Run git revert to undo a shared commit.",
  );
});

test("a damaged address is also not found", async () => {
  const invalid = failure(422, "VALIDATION_ERROR", "Please check the submitted information.");
  conversationApi([], {
    "GET /conversations/c1": invalid,
    "GET /conversations/c1/messages": invalid,
  });
  show(<AssistantView conversationId="c1" />, junior);
  expect(await screen.findByText("This conversation was not found")).toBeInTheDocument();
});

test("when asking again fails, the reason is shown", async () => {
  conversationApi([question], {
    "POST /conversations/c1/messages/stream": failure(503, "X", "The server is busy."),
  });
  show(<AssistantView conversationId="c1" />, junior);
  await userEvent.click(await screen.findByRole("button", { name: "Ask the AI again" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("The server is busy.");
});

test("a double click on an example starts only one conversation", async () => {
  const calls = conversationApi([], {
    "POST /conversations": { id: "c1", title: "x", status: "active" },
    "POST /conversations/c1/messages/stream": {},
  });
  show(<AssistantView />, junior);
  await userEvent.dblClick(await screen.findByRole("button", { name: /name a branch/ }));
  await waitFor(() => expect(routerPush).toHaveBeenCalledWith("/assistant/c1"));
  expect(calls.filter((call) => call.method === "POST").map((call) => call.path)).toEqual([
    "/conversations",
    "/conversations/c1/messages/stream",
  ]);
});

test("a failed attempt to load older messages is explained", async () => {
  conversationApi([], {
    "GET /conversations/c1/messages": ({ path }: { path: string }) =>
      path.endsWith("offset=0")
        ? { body: { items: [question, answer], total: 80 } }
        : failure(500, "X", "Something went wrong.")(),
  });
  show(<AssistantView conversationId="c1" />, junior);
  await userEvent.click(await screen.findByRole("button", { name: "Show older messages" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Something went wrong.");
  expect(screen.getByRole("article", { name: "AI answer" })).toBeInTheDocument();
});

// --- Escalation ----------------------------------------------------------------------------------

test("escalating shows exactly what is shared and sends the chosen answer", async () => {
  const older = { ...question, id: "question-0", content: "An older private question" };
  const calls = conversationApi([older, question, answer], {
    "POST /tickets": () => ({ status: 201, body: ticket }),
  });
  show(<AssistantView conversationId="c1" />, junior);
  await userEvent.click(await screen.findByRole("button", { name: "Ask a senior employee" }));

  const dialog = await screen.findByRole("dialog");
  expect(within(dialog).getByLabelText("Title")).toHaveValue("How do I undo a commit?");
  const shared = within(dialog).getByRole("region", { name: "What will be shared" });
  expect(shared).toHaveTextContent("How do I undo a commit?");
  expect(shared).toHaveTextContent("Use git revert 1.");
  expect(shared).toHaveTextContent("Git Workflow");
  expect(shared).not.toHaveTextContent("An older private question");

  await userEvent.selectOptions(within(dialog).getByLabelText("Priority"), "high");
  await userEvent.click(within(dialog).getByRole("button", { name: "Create ticket" }));
  await waitFor(() => expect(routerPush).toHaveBeenCalledWith("/tickets/ticket-1"));
  expect(calls.find((call) => call.path === "/tickets" && call.method === "POST")?.body).toEqual({
    title: "How do I undo a commit?",
    description:
      "The AI assistant answered this, but I still need help.\n\nHow do I undo a commit?",
    priority: "high",
    message_id: "answer-1",
  });
});

test("closing the window by accident keeps the text", async () => {
  conversationApi([question, answer]);
  show(<AssistantView conversationId="c1" />, junior);
  const open = await screen.findByRole("button", { name: "Ask a senior employee" });
  await userEvent.click(open);
  await userEvent.type(screen.getByLabelText("Title"), " again");
  await userEvent.keyboard("{Escape}");
  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  await userEvent.click(open);
  expect(screen.getByLabelText("Title")).toHaveValue("How do I undo a commit? again");
});

test("an answer that arrives does not close the window of someone who is writing", async () => {
  const items: Message[] = [{ ...question, created_at: new Date().toISOString() }];
  conversationApi(items);
  show(<AssistantView conversationId="c1" />, junior);
  await userEvent.click(await screen.findByRole("button", { name: "Ask a senior employee" }));
  await userEvent.type(screen.getByLabelText("Title"), " again");
  items.push(answer);
  // The page looks for a late answer every four seconds.
  await screen.findByRole("article", { name: "AI answer", hidden: true }, { timeout: 8_000 });
  const title = screen.getByLabelText("Title");
  expect(title).toHaveValue("How do I undo a commit? again");

  // Closed by accident: the text can still be found, and deleted.
  await userEvent.keyboard("{Escape}");
  expect(await screen.findByText(/about “How do I undo a commit\?”/)).toBeInTheDocument();
  expect(screen.queryByText(/no answer to this question/)).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Continue writing" }));
  expect(screen.getByLabelText("Title")).toHaveValue("How do I undo a commit? again");
  await userEvent.keyboard("{Escape}");
  await userEvent.click(await screen.findByRole("button", { name: "Delete my text" }));
  expect(screen.queryByText(/Your text is still here/)).not.toBeInTheDocument();
  expect(screen.getAllByRole("button", { name: "Ask a senior employee" })).toHaveLength(1);
}, 15_000);

test("asking the AI again does not repeat the question or hide the text for a senior", async () => {
  const items: Message[] = [question];
  let finish = () => {};
  const calls = conversationApi(items, {
    "POST /conversations/c1/messages/stream": () => {
      // The API saves the repeated question as a new message.
      items.push(
        { ...question, id: "question-2" },
        { ...answer, id: "answer-2", question_id: "question-2" },
      );
      return { body: new Promise((resolve) => (finish = () => resolve({}))) };
    },
  });
  show(<AssistantView conversationId="c1" />, junior);
  await userEvent.click(await screen.findByRole("button", { name: "Ask a senior employee" }));
  await userEvent.type(screen.getByLabelText("Title"), " again");
  await userEvent.keyboard("{Escape}");
  await userEvent.click(await screen.findByRole("button", { name: "Ask the AI again" }));

  expect(await screen.findByText(/Searching company documents/)).toBeInTheDocument();
  expect(screen.getAllByRole("region", { name: "Your question" })).toHaveLength(1);
  expect(screen.queryByRole("button", { name: "Ask the AI again" })).not.toBeInTheDocument();
  expect(screen.getByText(/Your text is still here/)).toBeInTheDocument();
  finish();
  expect(await screen.findByRole("article", { name: "AI answer" })).toBeInTheDocument();
  expect(screen.queryByText(/no answer to this question/)).not.toBeInTheDocument();
  expect(calls.filter((call) => call.method === "POST")).toHaveLength(1);
});

test("a repeated question that was refused is called not sent", async () => {
  conversationApi([question, answer], {
    "POST /conversations/c1/messages/stream": failure(503, "X", "The server is busy."),
  });
  show(<AssistantView conversationId="c1" />, junior);
  await userEvent.type(
    await screen.findByLabelText("Write your question"),
    `${question.content}{Enter}`,
  );
  expect(await screen.findByText("This question was not sent")).toBeInTheDocument();
});

test("a late answer also counts after asking again has failed", async () => {
  const items: Message[] = [{ ...question, created_at: new Date().toISOString() }];
  conversationApi(items, {
    "POST /conversations/c1/messages/stream": failure(503, "X", "The server is busy."),
  });
  show(<AssistantView conversationId="c1" />, junior);
  await userEvent.click(await screen.findByRole("button", { name: "Ask the AI again" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("The server is busy.");
  items.push(answer);
  await screen.findByRole("article", { name: "AI answer" }, { timeout: 8_000 });
  expect(screen.queryByText("This question was not sent")).not.toBeInTheDocument();
}, 12_000);

test("a question asked in the meantime does not show older messages twice", async () => {
  const all = Array.from({ length: 52 }, (_, index) => ({
    ...question,
    id: `q${index}`,
    content: `Question number ${index}`,
  }));
  conversationApi([], {
    "GET /conversations/c1/messages": ({ path }: { path: string }) => {
      const offset = Number(new URL(path, "http://x").searchParams.get("offset"));
      // The last question is saved after the first page was loaded.
      const saved = offset === 0 ? all.slice(0, 51) : all;
      const end = saved.length - offset;
      return { body: { items: saved.slice(Math.max(0, end - 50), end), total: saved.length } };
    },
  });
  show(<AssistantView conversationId="c1" />, junior);
  await userEvent.click(await screen.findByRole("button", { name: "Show older messages" }));
  expect(await screen.findByText("Question number 0")).toBeInTheDocument();
  expect(screen.getAllByText(/^Question number/)).toHaveLength(51);
});

test("after a lost connection, a late answer is not called a question that was not sent", async () => {
  const items: Message[] = [
    { ...question, id: "question-0" },
    { ...answer, id: "answer-0" },
  ];
  conversationApi(items, {
    "POST /conversations/c1/messages/stream": () => {
      // The same text was asked before. The API saves it and works on, but the reply gets lost.
      items.push({ ...question, created_at: new Date().toISOString() });
      throw new Error("connection lost");
    },
  });
  show(<AssistantView conversationId="c1" />, junior);
  await userEvent.type(
    await screen.findByLabelText("Write your question"),
    `${question.content}{Enter}`,
  );
  expect(await screen.findByText(/no answer to this question yet/)).toBeInTheDocument();
  items.push(answer);
  await waitFor(() => expect(screen.getAllByRole("article")).toHaveLength(2), { timeout: 8_000 });
  expect(screen.queryByText("This question was not sent")).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Send again" })).not.toBeInTheDocument();
}, 12_000);

// --- Ticket --------------------------------------------------------------------------------------

function ticketApi(changes: object, more: Parameters<typeof mockApi>[0] = {}) {
  return mockApi({
    "GET /tickets/ticket-1": { ...ticket, ...changes },
    "GET /tickets/ticket-1/messages": {
      items: [
        {
          id: "m1",
          body: "Use revert, not reset.",
          created_at: "2026-12-01T11:00:00Z",
          sender: { id: mentor.id, name: mentor.name, job_title: null },
        },
      ],
      total: 1,
    },
    ...more,
  });
}

test("the AI answer and the mentor's reply are clearly different", async () => {
  ticketApi({});
  show(<TicketView id="ticket-1" />, junior);
  expect(await screen.findByRole("article", { name: "AI answer" })).toHaveTextContent("AI answer");
  const reply = (await screen.findByText("Use revert, not reset.")).closest("li")!;
  expect(reply).toHaveTextContent("Senior mentor");
  expect(reply).not.toHaveTextContent("AI");
});

test("a reply that arrives in the meantime does not show older replies twice", async () => {
  const replies = Array.from({ length: 52 }, (_, index) => ({
    id: `m${index}`,
    body: `Reply number ${index}`,
    created_at: "2026-12-01T11:00:00Z",
    sender: { id: mentor.id, name: mentor.name, job_title: null },
  }));
  ticketApi(
    {},
    {
      "GET /tickets/ticket-1/messages": ({ path }: { path: string }) => {
        const offset = Number(new URL(path, "http://x").searchParams.get("offset"));
        // The last reply is written after the first page was loaded.
        const all = offset === 0 ? replies.slice(0, 51) : replies;
        const end = all.length - offset;
        return { body: { items: all.slice(Math.max(0, end - 50), end), total: all.length } };
      },
    },
  );
  show(<TicketView id="ticket-1" />, junior);
  await userEvent.click(await screen.findByRole("button", { name: "Show older replies" }));
  expect(await screen.findByText("Reply number 0")).toBeInTheDocument();
  const shown = screen.getAllByText(/^Reply number/).map((reply) => reply.textContent);
  expect(shown).toEqual(replies.slice(0, 51).map((reply) => reply.body));
});

test("only the actions that the API allows are offered", async () => {
  ticketApi({ allowed_actions: ["claim"] });
  show(<TicketView id="ticket-1" />, mentor);
  expect(await screen.findByRole("button", { name: "Claim this ticket" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Resolve ticket" })).not.toBeInTheDocument();
  expect(screen.queryByLabelText("Your reply")).not.toBeInTheDocument();
});

test("resolving needs a summary", async () => {
  const calls = ticketApi(
    { allowed_actions: ["reply", "resolve"], status: "in_progress" },
    { "POST /tickets/ticket-1/resolve": { ...ticket, status: "resolved" } },
  );
  show(<TicketView id="ticket-1" />, mentor);
  await userEvent.click(await screen.findByRole("button", { name: "Resolve ticket" }));
  const dialog = await screen.findByRole("dialog");
  const confirm = within(dialog).getByRole("button", { name: "Resolve ticket" });
  await userEvent.click(confirm);
  expect(await within(dialog).findByText(/Write a short summary/)).toBeInTheDocument();
  await userEvent.type(within(dialog).getByLabelText("Summary of the solution"), "Use revert.");
  await userEvent.click(confirm);
  await waitFor(() =>
    expect(calls.find((call) => call.path.endsWith("/resolve"))?.body).toEqual({
      summary: "Use revert.",
    }),
  );
});

test("a reply is not lost when the ticket was resolved in the meantime", async () => {
  let resolved = false;
  ticketApi(
    {},
    {
      "GET /tickets/ticket-1": () => ({
        body: resolved ? { ...ticket, status: "resolved", allowed_actions: [] } : ticket,
      }),
      "POST /tickets/ticket-1/messages": () => {
        resolved = true;
        return failure(409, "TICKET_FINISHED", "This ticket is resolved.")();
      },
    },
  );
  show(<TicketView id="ticket-1" />, junior);
  await userEvent.type(await screen.findByLabelText("Your reply"), "A long explanation");
  await userEvent.click(screen.getByRole("button", { name: "Send reply" }));
  expect(await screen.findByLabelText("Your reply was not sent")).toHaveValue("A long explanation");
  expect(screen.getByRole("alert")).toHaveTextContent("Replies to this ticket are closed.");
  expect(screen.queryByRole("button", { name: "Send reply" })).not.toBeInTheDocument();
});

test("after claiming, the result is confirmed and the reply field is ready", async () => {
  let claimed = false;
  const mine = { ...ticket, status: "in_progress", allowed_actions: ["reply", "resolve"] };
  ticketApi(
    {},
    {
      "GET /tickets/ticket-1": () => ({
        body: claimed ? mine : { ...ticket, allowed_actions: ["claim"] },
      }),
      "POST /tickets/ticket-1/claim": () => {
        claimed = true;
        return { body: mine };
      },
    },
  );
  show(
    <>
      <TicketView id="ticket-1" />
      <Toaster />
    </>,
    mentor,
  );
  await userEvent.click(await screen.findByRole("button", { name: "Claim this ticket" }));
  await waitFor(() => expect(screen.getByLabelText("Your reply")).toHaveFocus());
  expect(await screen.findByText("EB-000001 is now yours")).toBeInTheDocument();
});

test("each person reads what they are waiting for", async () => {
  const noReplies = { "GET /tickets/ticket-1/messages": { items: [], total: 0 } };
  const claimed = { status: "in_progress", assigned_to: ticket.created_by };
  ticketApi({ ...claimed, assigned_to: { ...ticket.created_by, name: mentor.name } }, noReplies);
  const { unmount } = show(<TicketView id="ticket-1" />, junior);
  expect(await screen.findByText(/Meera Iyer has your ticket and will reply/)).toBeInTheDocument();
  unmount();

  const own = { ...ticket.created_by, id: mentor.id, name: mentor.name };
  ticketApi({ created_by: own }, noReplies);
  show(<TicketView id="ticket-1" />, mentor);
  expect(await screen.findByText(/another mentor has to claim it/)).toBeInTheDocument();
});

test("when the session has ended, typed text stays and the user is told", async () => {
  const signedOut = failure(401, "NOT_AUTHENTICATED", "Please sign in to continue.");
  let ended = false;
  ticketApi(
    {},
    {
      "GET /users/me": () => (ended ? signedOut() : { body: junior }),
      "GET /tickets/ticket-1": () => (ended ? signedOut() : { body: ticket }),
      "POST /tickets/ticket-1/messages": () => {
        ended = true;
        return signedOut();
      },
    },
  );
  show(
    <>
      <TicketView id="ticket-1" />
      <Toaster />
    </>,
    junior,
    createQueryClient(),
  );
  await userEvent.type(await screen.findByLabelText("Your reply"), "A long explanation");
  await userEvent.click(screen.getByRole("button", { name: "Send reply" }));
  expect(await screen.findByText("Your session has ended")).toBeInTheDocument();
  expect(screen.getByLabelText("Your reply")).toHaveValue("A long explanation");
});

// --- Home page and status page -------------------------------------------------------------------

test("the home page says how many open tickets there are", async () => {
  mockApi({
    "GET /dashboard": {
      employee: { recent_conversations: [], open_tickets: { items: [ticket], total: 13 } },
      mentor: null,
      knowledge: null,
    },
    "GET /ai/status": { mode: "live" },
  });
  show(<HomeView />, junior);
  const heading = await screen.findByRole("heading", { name: /Your open tickets/ });
  expect(heading.parentElement).toHaveTextContent("13");
  expect(screen.getByText(/Payments team, Engineering/)).toBeInTheDocument();
});

test.each([
  ["down", "Down"],
  ["degraded", "Partly working"],
  ["ok", "Connected"],
])("in production the status page shows the overall state %s", async (status, label) => {
  mockApi({ "GET /health/ready": { status, components: null } });
  show(<StatusView />);
  const row = (await screen.findByText("Everything else")).closest("li");
  expect(row).toHaveTextContent(label);
  expect(screen.queryByRole("button", { name: "Send test message" })).not.toBeInTheDocument();
});

const lifecycle = {
  review_note: null,
  category: null,
  version: 1,
  replaces_source_id: null,
  expires_at: null,
  is_expired: false,
  archived_at: null,
  access: { scope: "organisation" as const, teams: [], roles: [], people: 0 },
};

// --- AI health -----------------------------------------------------------------------------------

const aiHealth: AIHealth = {
  model_status: "up",
  provider: "local",
  model: "demo-model",
  prompt_version: "assistant_v1",
  search_status: "up",
  search_model: "sentence-transformers/multi-qa-MiniLM-L6-cos-v1",
  min_relevance: 0.3,
  documents_in_use: 5,
  latest_evaluation: null,
};

const ingestionHealth: IngestionHealth = {
  worker_status: "up",
  counts: { pending: 0, processing: 0, indexed: 5, failed: 0, archived: 0 },
  failed: { items: [], total: 0 },
};

test("the AI health page shows each part and says how to run the first evaluation", async () => {
  mockApi({ "GET /admin/health/ai": aiHealth, "GET /admin/health/ingestion": ingestionHealth });
  show(<AIHealthView />);
  const model = (await screen.findByRole("heading", { name: "AI model" })).closest("li")!;
  expect(model).toHaveTextContent("Connected");
  expect(model).toHaveTextContent("demo-model");
  expect(screen.getByText("multi-qa-MiniLM-L6-cos-v1")).toBeInTheDocument();
  expect(screen.getByText("No failed documents")).toBeInTheDocument();
  expect(screen.getByText("No evaluation has been run yet")).toBeInTheDocument();
});

test("the AI health page lists failed documents and the latest evaluation", async () => {
  mockApi({
    "GET /admin/health/ai": {
      ...aiHealth,
      model_status: "simulated",
      latest_evaluation: {
        id: "run-1",
        kind: "answers",
        search_model: aiHealth.search_model,
        answer_provider: "local",
        answer_model: "demo-model",
        prompt_version: "assistant_v1",
        min_relevance: 0.3,
        question_count: 17,
        created_at: "2026-12-01T10:00:00Z",
        summary: {
          answerable: 11,
          unanswerable: 6,
          found: 10,
          ranked_first: 9,
          stopped_by_search: 5,
          missing_documents: ["printer.md"],
          answered_with_correct_source: 8,
          correctly_refused: 6,
          no_answer: 1,
          median_seconds: 12.5,
        },
      },
    },
    "GET /admin/health/ingestion": {
      ...ingestionHealth,
      counts: { ...ingestionHealth.counts, failed: 1 },
      failed: {
        total: 1,
        items: [
          {
            id: "source-1",
            title: "Broken guide",
            description: "",
            file_name: "broken.md",
            mime_type: "text/markdown",
            file_size: 10,
            status: "failed",
            approval_status: "pending",
            error_message: "The file has no readable text.",
            ...lifecycle,
            uploaded_at: "2026-12-01T09:00:00Z",
            processed_at: null,
            approved_at: null,
            owner: { id: "admin-1", name: "Admin", job_title: null },
          },
        ],
      },
    },
  });
  show(<AIHealthView />);
  expect(await screen.findByText("Broken guide")).toBeInTheDocument();
  expect(screen.getByText("The file has no readable text.")).toBeInTheDocument();
  expect(screen.getByText("Simulated")).toBeInTheDocument();
  const found = screen.getByText("Correct document found").closest("div")!;
  expect(found).toHaveTextContent("10 of 11");
  expect(screen.getByText("Unanswerable, correctly refused").closest("div")).toHaveTextContent(
    "6 of 6",
  );
  expect(screen.getByRole("note")).toHaveTextContent("printer.md");
});

// --- Company documents ---------------------------------------------------------------------------

test("a document that failed can be processed again", async () => {
  const failed = {
    id: "source-2",
    title: "Release handbook",
    description: "",
    file_name: "release.pdf",
    mime_type: "application/pdf",
    file_size: 2048,
    status: "failed",
    approval_status: "pending",
    error_message: "The search index could not be reached. Please upload the document again.",
    ...lifecycle,
    uploaded_at: "2026-12-01T09:00:00Z",
    processed_at: null,
    approved_at: null,
    owner: { id: "admin-1", name: "Admin", job_title: null },
  };
  const calls = mockApi({
    "GET /knowledge/sources": { items: [failed], total: 1 },
    "GET /knowledge/categories": [],
    "POST /knowledge/sources/source-2/reprocess": { ...failed, status: "pending" },
    "GET /dashboard": {},
  });
  show(<KnowledgeView />);
  await userEvent.click(await screen.findByRole("button", { name: "Reprocess Release handbook" }));
  await waitFor(() =>
    expect(calls.map((call) => `${call.method} ${call.path}`)).toContain(
      "POST /knowledge/sources/source-2/reprocess",
    ),
  );
});

test("the upload form accepts PDF and Word files", async () => {
  const calls = mockApi({
    "GET /knowledge/sources": { items: [], total: 0 },
    "GET /knowledge/categories": [],
  });
  show(<KnowledgeView />);
  const input = await screen.findByLabelText("File");
  expect(input).toHaveAttribute("accept", ".pdf,.docx,.txt,.md");
  await userEvent.upload(input, new File(["x"], "sheet.csv", { type: "text/csv" }), {
    applyAccept: false,
  });
  await userEvent.click(screen.getByRole("button", { name: "Upload" }));
  expect(
    await screen.findByText("Choose a PDF, Word (.docx), text (.txt) or Markdown (.md) file"),
  ).toBeInTheDocument();
  expect(calls.filter((call) => call.method === "POST")).toHaveLength(0);
});

const document: KnowledgeSource = {
  id: "source-3",
  title: "Git workflow",
  description: "How we use Git",
  file_name: "git-workflow.md",
  mime_type: "text/markdown",
  file_size: 900,
  status: "indexed",
  approval_status: "approved",
  error_message: null,
  ...lifecycle,
  category: { id: "category-git", name: "Git and version control" },
  version: 2,
  replaces_source_id: "source-1",
  uploaded_at: "2026-12-02T09:00:00Z",
  processed_at: "2026-12-02T09:01:00Z",
  approved_at: "2026-12-02T09:05:00Z",
  owner: { id: "admin-1", name: "Admin", job_title: null },
};

function showDocument(extra: Record<string, unknown> = {}) {
  const calls = mockApi({
    "GET /knowledge/sources/source-3": document,
    "GET /knowledge/sources/source-3/versions": [
      { ...document, id: "source-1", version: 1, status: "archived", replaces_source_id: null },
      document,
    ],
    "GET /knowledge/categories": [document.category],
    "GET /dashboard": {},
    ...extra,
  });
  show(<SourceDetailView sourceId="source-3" />);
  return calls;
}

test("a document shows its details and every version", async () => {
  showDocument();
  expect(await screen.findByRole("heading", { name: "Git workflow" })).toBeInTheDocument();
  expect(screen.getByRole("region", { name: "Status" })).toHaveTextContent("Used by the AI");
  const history = screen.getByRole("heading", { name: "Version history" }).closest("section")!;
  const links = within(history).getAllByRole("link");
  expect(links.map((link) => link.textContent)).toEqual([
    "Version 1: Git workflow",
    "Version 2: Git workflow",
  ]);
  expect(links[1]).toHaveAttribute("aria-current", "page");
  expect(within(history).getByText("Archived")).toBeInTheDocument();
});

test("withdrawing approval needs a reason", async () => {
  const calls = showDocument({
    "POST /knowledge/sources/source-3/reject": { ...document, approval_status: "rejected" },
  });
  await userEvent.click(await screen.findByRole("button", { name: "Withdraw approval" }));
  const dialog = await screen.findByRole("dialog");
  await userEvent.click(within(dialog).getByRole("button", { name: "Withdraw approval" }));
  expect(await within(dialog).findByText("Say why, so that the uploader can fix it")).toBeVisible();

  await userEvent.type(within(dialog).getByLabelText("Reason"), "Out of date");
  await userEvent.click(within(dialog).getByRole("button", { name: "Withdraw approval" }));
  await waitFor(() =>
    expect(calls.find((call) => call.path.endsWith("/reject"))?.body).toEqual({
      reason: "Out of date",
    }),
  );
});

test("details are saved without sending an unchanged expiry date", async () => {
  const calls = showDocument({ "PATCH /knowledge/sources/source-3": document });
  const title = await screen.findByLabelText("Title");
  await userEvent.clear(title);
  await userEvent.type(title, "Git at work");
  await userEvent.click(screen.getByRole("button", { name: "Save details" }));
  await waitFor(() =>
    expect(calls.find((call) => call.method === "PATCH")?.body).toEqual({
      title: "Git at work",
      description: "How we use Git",
      category_id: "category-git",
    }),
  );
});

test("archiving asks first", async () => {
  const calls = showDocument({
    "DELETE /knowledge/sources/source-3": { ...document, status: "archived" },
  });
  await userEvent.click(await screen.findByRole("button", { name: "Archive" }));
  const dialog = await screen.findByRole("dialog");
  expect(calls.some((call) => call.method === "DELETE")).toBe(false);
  await userEvent.click(within(dialog).getByRole("button", { name: "Archive" }));
  await waitFor(() => expect(calls.some((call) => call.method === "DELETE")).toBe(true));
});

// --- Team access ---------------------------------------------------------------------------------

test("a team document needs at least one team before it is uploaded", async () => {
  const calls = mockApi({
    "GET /knowledge/sources": { items: [], total: 0 },
    "GET /knowledge/categories": [],
    "GET /knowledge/access-options": {
      teams: [{ id: "team-payments", name: "Payments", department: "Engineering" }],
      roles: ["junior", "mentor"],
    },
    "POST /knowledge/sources": { ...document, id: "new", title: "Disputes" },
    "GET /dashboard": {},
  });
  show(<KnowledgeView />);
  await userEvent.upload(
    await screen.findByLabelText("File"),
    new File(["# Disputes"], "disputes.md", { type: "text/markdown" }),
  );
  await userEvent.selectOptions(
    screen.getByLabelText("Who may get answers from it"),
    "Selected teams",
  );
  await userEvent.click(screen.getByRole("button", { name: "Upload" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Choose at least one team.");
  expect(calls.some((call) => call.method === "POST")).toBe(false);

  await userEvent.click(await screen.findByRole("checkbox", { name: /Payments/ }));
  await userEvent.click(screen.getByRole("button", { name: "Upload" }));
  await waitFor(() => expect(calls.some((call) => call.method === "POST")).toBe(true));
  const body = calls.find((call) => call.method === "POST")!.body as FormData;
  expect(body.get("access_scope")).toBe("team");
  expect(body.getAll("team_ids")).toEqual(["team-payments"]);
});
