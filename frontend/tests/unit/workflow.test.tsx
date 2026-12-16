import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test } from "vitest";

import { AppShell } from "@/components/app-shell";
import { AssistantView } from "@/features/assistant/assistant-view";
import { LoginForm } from "@/features/auth/login-form";
import { RequirePermission } from "@/features/auth/session";
import { TicketView } from "@/features/tickets/ticket-view";
import type { Me, Message } from "@/types/api";

import { answer, junior, mentor, mockApi, question, show, ticket } from "./helpers";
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
    "POST /auth/login": () => ({
      status: 401,
      body: { error: { code: "INVALID", message: "Email or password is incorrect.", details: [] } },
    }),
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
});

test("an answer without evidence is marked", async () => {
  conversationApi([
    question,
    { ...answer, content: "I do not know.", evidence_status: "insufficient", sources: [] },
  ]);
  show(<AssistantView conversationId="c1" />, junior);
  expect(await screen.findByText("Not enough evidence")).toBeInTheDocument();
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
  const notFound = () => ({
    status: 404,
    body: { error: { code: "NOT_FOUND", message: "We could not find this.", details: [] } },
  });
  conversationApi([], {
    "GET /conversations/c1": notFound,
    "GET /conversations/c1/messages": notFound,
  });
  show(<AssistantView conversationId="c1" />, junior);
  expect(await screen.findByText("This conversation was not found")).toBeInTheDocument();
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
  expect(shared).toHaveTextContent("Use git revert");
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
