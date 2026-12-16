import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";

import { createQueryClient } from "@/app/providers";
import { AppShell } from "@/components/app-shell";
import { Toaster } from "@/components/ui/sonner";
import { StatusView } from "@/features/admin/status-view";
import { AssistantView } from "@/features/assistant/assistant-view";
import { LoginForm } from "@/features/auth/login-form";
import { RequirePermission } from "@/features/auth/session";
import { HomeView } from "@/features/dashboard/home-view";
import { TicketView } from "@/features/tickets/ticket-view";
import type { Me, Message } from "@/types/api";

import { answer, failure, junior, mentor, mockApi, question, show, ticket } from "./helpers";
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
  ["an admin", admin, ["Home", "AI assistant", "My tickets", "Company documents", "System status"]],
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

test("a question that could not be sent is kept and can be sent again", async () => {
  let attempts = 0;
  const calls = conversationApi([question, answer], {
    "POST /conversations/c1/messages": () => {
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
    "POST /conversations/c1/messages": failure(503, "X", "The server is busy."),
  });
  show(<AssistantView conversationId="c1" />, junior);
  await userEvent.click(await screen.findByRole("button", { name: "Ask the AI again" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("The server is busy.");
});

test("a double click on an example starts only one conversation", async () => {
  const calls = conversationApi([], {
    "POST /conversations": { id: "c1", title: "x", status: "active" },
    "POST /conversations/c1/messages": {},
  });
  show(<AssistantView />, junior);
  await userEvent.dblClick(await screen.findByRole("button", { name: /name a branch/ }));
  await waitFor(() => expect(routerPush).toHaveBeenCalledWith("/assistant/c1"));
  expect(calls.filter((call) => call.method === "POST").map((call) => call.path)).toEqual([
    "/conversations",
    "/conversations/c1/messages",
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
    "POST /conversations/c1/messages": () => {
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
    "POST /conversations/c1/messages": failure(503, "X", "The server is busy."),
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
    "POST /conversations/c1/messages": failure(503, "X", "The server is busy."),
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
    "POST /conversations/c1/messages": () => {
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
