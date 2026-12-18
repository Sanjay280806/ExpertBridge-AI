import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import { Toaster } from "@/components/ui/sonner";
import { AssistantView } from "@/features/assistant/assistant-view";
import { TicketView } from "@/features/tickets/ticket-view";
import type { AnswerReview, Message, Ticket, TicketAction, TicketEvent } from "@/types/api";

import { answer, failure, junior, mentor, mockApi, question, show, ticket } from "./helpers";

// Slice 3.7: mentors review AI answers; everyone on the ticket and the asker's chat see the result.

const mentorPerson = { id: mentor.id, name: mentor.name, job_title: null };
const CORRECTION = "Use `git revert HEAD` on a shared branch.";
const WHY = "It did not say that a shared branch needs git revert.";

const review: AnswerReview = {
  id: "review-1",
  message_id: answer.id,
  ticket_id: ticket.id,
  verdict: "partially_correct",
  corrected_answer: CORRECTION,
  explanation: WHY,
  suitable_for_reuse: false,
  reviewer: mentorPerson,
  created_at: "2026-12-01T12:00:00Z",
  label: "human_corrected",
};

const reviewed: TicketEvent = {
  id: "e2",
  kind: "answer_reviewed",
  actor: mentorPerson,
  from_status: null,
  to_status: null,
  reason: null,
  mentor: null,
  verdict: "partially_correct",
  created_at: "2026-12-01T12:00:00Z",
};

const working = {
  status: "in_progress",
  assigned_to: mentorPerson,
  allowed_actions: ["reply", "attach", "resolve", "review_answer", "note"] as TicketAction[],
} satisfies Partial<Ticket>;

/** The ticket page's API, with the shared answer's label set from the given reviews. */
function ticketApi(changes: Partial<Ticket>, more: Parameters<typeof mockApi>[0] = {}) {
  const reviews = changes.answer_reviews ?? [];
  const label = reviews[0]?.label ?? "ai_generated";
  const [shared, shown] = ticket.shared_context!.messages;
  const page: Ticket = {
    ...ticket,
    shared_context: { messages: [shared, { ...shown, review_label: label }] },
    ...changes,
  };
  return mockApi({
    "GET /tickets/ticket-1": page,
    "GET /tickets/ticket-1/messages": { items: [], total: 0 },
    "GET /tickets/ticket-1/events": reviews.length ? [reviewed] : [],
    "GET /tickets/ticket-1/attachments": [],
    ...more,
  });
}

async function openReview() {
  await userEvent.click(await screen.findByRole("button", { name: "Start review" }));
  return screen.getByRole("form", { name: "Your review" });
}

test("the assigned mentor compares the AI answer and its sources with the resolution", async () => {
  ticketApi({
    ...working,
    status: "resolved",
    resolution_summary: "Use git revert on shared branches.",
    allowed_actions: ["close", "reopen", "review_answer", "note"],
  });
  show(<TicketView id="ticket-1" />, mentor);
  const panel = await screen.findByRole("region", { name: "Review the AI answer" });
  expect(within(panel).queryByRole("form")).toBeNull();
  const start = within(panel).getByRole("button", { name: "Start review" });
  expect(start).toHaveAttribute("aria-expanded", "false");
  await userEvent.click(start);
  expect(within(panel).getByRole("button", { name: "Close review" })).toHaveAttribute(
    "aria-expanded",
    "true",
  );

  const ai = within(panel).getByRole("region", { name: "AI answer and its sources" });
  expect(ai).toHaveTextContent("Use git revert");
  expect(ai).toHaveTextContent("Git Workflow · Undoing a commit");
  expect(ai).toHaveTextContent("Run git revert to undo a shared commit.");
  const resolution = within(panel).getByRole("region", { name: "The resolution" });
  expect(resolution).toHaveTextContent("Use git revert on shared branches.");
  expect(resolution).not.toHaveTextContent("reopened");

  // Five verdicts, each with a short description.
  const verdicts = within(panel).getAllByRole("radio");
  expect(verdicts.map((radio) => radio.closest("label")?.textContent)).toEqual([
    expect.stringContaining("Correct"),
    expect.stringContaining("Partially correct"),
    expect.stringContaining("Incorrect"),
    expect.stringContaining("Not enough evidence"),
    expect.stringContaining("Not applicable"),
  ]);
  expect(within(panel).getByRole("radio", { name: "Incorrect" })).toHaveAccessibleDescription(
    "The answer is wrong and should not be followed.",
  );
  expect(within(panel).getByRole("checkbox", { name: "Suitable for reuse" })).not.toBeChecked();
  // The article starts beside the resolution (slice 4.1), so the form only says where.
  expect(panel).toHaveTextContent("choose “Propose article” below the resolution");
  expect(within(panel).queryByText("Planned")).toBeNull();
  expect(within(panel).queryByRole("button", { name: /article/i })).toBeNull();
});

test("once the ticket has an article, the form does not point to a button that is gone", async () => {
  ticketApi({
    ...working,
    status: "resolved",
    resolution_summary: "Use git revert on shared branches.",
    article: { id: "article-1", title: "Undo a commit", status: "pending_review" },
    allowed_actions: ["close", "reopen", "review_answer", "note"],
  });
  show(<TicketView id="ticket-1" />, mentor);
  const form = await openReview();
  expect(form).not.toHaveTextContent("Propose article");
  expect(form).toHaveTextContent("Your corrected answer is not added to it.");
  expect(within(form).getByRole("link", { name: /^Undo a commit/ })).toHaveAttribute(
    "href",
    "/articles/article-1",
  );
});

test("an article that belongs to somebody else takes no correction either", async () => {
  ticketApi({
    ...working,
    status: "resolved",
    resolution_summary: "Use git revert on shared branches.",
    article_owner: { id: "mentor-9", name: "Daniel Okafor", job_title: null },
    allowed_actions: ["close", "reopen", "review_answer", "note"],
  });
  show(<TicketView id="ticket-1" />, mentor);
  const form = await openReview();
  expect(form).not.toHaveTextContent("Propose article");
  expect(form).toHaveTextContent(
    "This ticket already has an article, which is not open to you. Your corrected answer is not added to it.",
  );
});

test("before resolving, the panel says the review can wait", async () => {
  ticketApi(working);
  show(<TicketView id="ticket-1" />, mentor);
  await openReview();
  expect(screen.getByRole("region", { name: "The resolution" })).toHaveTextContent(
    "Not resolved yet: you can review now or after resolving.",
  );
});

test("each verdict asks for what it needs before anything is sent", async () => {
  const calls = ticketApi(working);
  show(<TicketView id="ticket-1" />, mentor);
  const form = await openReview();
  const save = within(form).getByRole("button", { name: "Save review" });

  await userEvent.click(save);
  expect(await within(form).findByText("Choose a verdict")).toBeInTheDocument();

  // Partially correct and incorrect need a correction and an explanation.
  for (const name of ["Partially correct", "Incorrect"]) {
    await userEvent.click(within(form).getByRole("radio", { name }));
    await userEvent.click(save);
    expect(await within(form).findByText("Write the corrected answer")).toBeInTheDocument();
    expect(within(form).getByText("Say what was missing or wrong")).toBeInTheDocument();
    expect(within(form).getByLabelText("Corrected answer")).toHaveAccessibleDescription(
      /Required for this verdict/,
    );
  }

  // Not enough evidence and not applicable need only the explanation.
  for (const name of ["Not enough evidence", "Not applicable"]) {
    await userEvent.click(within(form).getByRole("radio", { name }));
    await userEvent.click(save);
    await waitFor(() => expect(within(form).queryByText("Write the corrected answer")).toBeNull());
    expect(within(form).getByText("Say what was missing or wrong")).toBeInTheDocument();
    expect(within(form).getByLabelText("Corrected answer")).toHaveAccessibleDescription(
      /Optional for this verdict/,
    );
  }

  // Correct needs neither, and has no corrected answer at all.
  await userEvent.click(within(form).getByRole("radio", { name: "Correct" }));
  expect(within(form).queryByLabelText("Corrected answer")).toBeNull();
  expect(within(form).getByText("A correct answer needs no corrected answer.")).toBeVisible();
  expect(calls.some((call) => call.method === "POST")).toBe(false);
});

test("a partly correct answer is saved with its correction, and the toast confirms it", async () => {
  const calls = ticketApi(working, {
    "POST /messages/answer-1/review": () => ({ status: 201, body: review }),
  });
  show(
    <>
      <TicketView id="ticket-1" />
      <Toaster />
    </>,
    mentor,
  );
  const form = await openReview();
  await userEvent.click(within(form).getByRole("radio", { name: "Partially correct" }));
  await userEvent.type(within(form).getByLabelText("Corrected answer"), `  ${CORRECTION}  `);
  await userEvent.type(within(form).getByLabelText("What was missing or wrong"), WHY);
  await userEvent.click(within(form).getByRole("checkbox", { name: "Suitable for reuse" }));
  await userEvent.click(within(form).getByRole("button", { name: "Save review" }));

  expect(await screen.findByText("Review saved")).toBeInTheDocument();
  expect(calls.find((call) => call.method === "POST")).toMatchObject({
    path: "/messages/answer-1/review",
    body: {
      ticket_id: "ticket-1",
      verdict: "partially_correct",
      corrected_answer: CORRECTION,
      explanation: WHY,
      suitable_for_reuse: true,
    },
  });
  // The form closes, and keyboard users continue from the button that opened it.
  await waitFor(() => expect(screen.queryByRole("form", { name: "Your review" })).toBeNull());
  expect(screen.getByRole("button", { name: "Start review" })).toHaveFocus();
});

test("a correct answer is saved without a correction or an explanation", async () => {
  const calls = ticketApi(working, {
    "POST /messages/answer-1/review": () => ({
      status: 201,
      body: { ...review, verdict: "correct", corrected_answer: null, explanation: null },
    }),
  });
  show(<TicketView id="ticket-1" />, mentor);
  const form = await openReview();
  await userEvent.click(within(form).getByRole("radio", { name: "Partially correct" }));
  await userEvent.type(within(form).getByLabelText("Corrected answer"), "Something else");
  await userEvent.click(within(form).getByRole("radio", { name: "Correct" }));
  await userEvent.click(within(form).getByRole("button", { name: "Save review" }));
  await waitFor(() =>
    expect(calls.find((call) => call.method === "POST")?.body).toEqual({
      ticket_id: "ticket-1",
      verdict: "correct",
      corrected_answer: null,
      explanation: null,
      suitable_for_reuse: false,
    }),
  );
});

test("a too long correction blocks the save only while it would be sent", async () => {
  const calls = ticketApi(working, {
    "POST /messages/answer-1/review": () => ({
      status: 201,
      body: { ...review, verdict: "correct", corrected_answer: null, label: "human_reviewed" },
    }),
  });
  show(<TicketView id="ticket-1" />, mentor);
  const form = await openReview();
  await userEvent.click(within(form).getByRole("radio", { name: "Incorrect" }));
  await userEvent.click(within(form).getByLabelText("Corrected answer"));
  await userEvent.paste("x".repeat(8001));
  await userEvent.type(within(form).getByLabelText("What was missing or wrong"), WHY);
  await userEvent.click(within(form).getByRole("button", { name: "Save review" }));
  expect(
    await within(form).findByText("Keep the corrected answer under 8000 characters"),
  ).toBeInTheDocument();
  expect(calls.some((call) => call.method === "POST")).toBe(false);

  // "Correct" hides the field and sends no correction, so its old text no longer counts.
  await userEvent.click(within(form).getByRole("radio", { name: "Correct" }));
  await userEvent.click(within(form).getByRole("button", { name: "Save review" }));
  await waitFor(() =>
    expect(calls.find((call) => call.method === "POST")?.body).toEqual({
      ticket_id: "ticket-1",
      verdict: "correct",
      corrected_answer: null,
      explanation: WHY,
      suitable_for_reuse: false,
    }),
  );
});

test("a refused review keeps the form and says why", async () => {
  ticketApi(working, {
    "POST /messages/answer-1/review": failure(
      409,
      "INVALID_TICKET_STATUS",
      "This ticket is cancelled, so that is not possible.",
    ),
  });
  show(<TicketView id="ticket-1" />, mentor);
  const form = await openReview();
  await userEvent.click(within(form).getByRole("radio", { name: "Not applicable" }));
  await userEvent.type(within(form).getByLabelText("What was missing or wrong"), "Needs access.");
  await userEvent.click(within(form).getByRole("button", { name: "Save review" }));
  expect(await within(form).findByRole("alert")).toHaveTextContent(
    "This ticket is cancelled, so that is not possible.",
  );
  expect(within(form).getByLabelText("What was missing or wrong")).toHaveValue("Needs access.");
});

test("the latest review is shown under the untouched original, and can be done again", async () => {
  const older: AnswerReview = {
    ...review,
    id: "review-0",
    verdict: "incorrect",
    created_at: "2026-12-01T11:00:00Z",
  };
  ticketApi({ ...working, answer_reviews: [review, older] });
  show(<TicketView id="ticket-1" />, mentor);
  const original = await screen.findByRole("article", { name: "AI answer" });
  expect(original).toHaveTextContent("Use git revert 1.");
  expect(original).toHaveTextContent("Human-corrected");
  expect(original).not.toHaveTextContent(CORRECTION.replaceAll("`", ""));

  const human = screen.getByRole("region", { name: "Human review" });
  expect(human).toHaveTextContent("Human review · Meera Iyer");
  expect(human).toHaveTextContent("Verdict: Partially correct");
  expect(human).toHaveTextContent("Corrected answer");
  expect(within(human).getByText("git revert HEAD").tagName).toBe("CODE");
  expect(human).toHaveTextContent("What was missing or wrong");
  expect(human).toHaveTextContent(WHY);
  expect(screen.getByText("1 earlier review")).toBeInTheDocument();
  expect(await screen.findByText(/reviewed the AI answer: partially correct/)).toBeVisible();

  // Reviewing again starts from the latest review.
  await userEvent.click(screen.getByRole("button", { name: "Review again" }));
  const form = screen.getByRole("form", { name: "Your review" });
  expect(within(form).getByRole("radio", { name: "Partially correct" })).toBeChecked();
  expect(within(form).getByLabelText("Corrected answer")).toHaveValue(CORRECTION);
});

test("the employee sees the badges and the review, but no review panel", async () => {
  ticketApi({ status: "in_progress", assigned_to: mentorPerson, allowed_actions: ["reply"] });
  const { unmount } = show(<TicketView id="ticket-1" />, junior);
  const unreviewed = await screen.findByRole("article", { name: "AI answer" });
  expect(within(unreviewed).getByText("AI-generated")).toBeVisible();
  expect(screen.queryByRole("region", { name: "Human review" })).toBeNull();
  unmount();

  ticketApi({ status: "resolved", answer_reviews: [review], allowed_actions: ["close", "reopen"] });
  show(<TicketView id="ticket-1" />, junior);
  const original = await screen.findByRole("article", { name: "AI answer" });
  expect(within(original).getByText("Human-corrected")).toBeVisible();
  expect(within(original).queryByText("AI-generated")).toBeNull();
  expect(screen.getByRole("region", { name: "Human review" })).toHaveTextContent(
    "Use git revert HEAD on a shared branch.",
  );
  expect(screen.queryByRole("region", { name: "Review the AI answer" })).toBeNull();
  expect(screen.queryByRole("button", { name: /review/i })).toBeNull();
});

test("a review without a correction is labelled human-reviewed", async () => {
  ticketApi({
    status: "resolved",
    allowed_actions: [],
    answer_reviews: [
      {
        ...review,
        verdict: "correct",
        corrected_answer: null,
        explanation: null,
        label: "human_reviewed",
      },
    ],
  });
  show(<TicketView id="ticket-1" />, junior);
  expect(await screen.findByRole("article", { name: "AI answer" })).toHaveTextContent(
    "Human-reviewed",
  );
  const human = screen.getByRole("region", { name: "Human review" });
  expect(human).toHaveTextContent("Verdict: Correct");
  expect(human).not.toHaveTextContent("Corrected answer");
  expect(human).not.toHaveTextContent("What was missing or wrong");
});

// --- The chat ----------------------------------------------------------------------------------

function conversationApi(items: Message[]) {
  return mockApi({
    "GET /ai/status": { mode: "live" },
    "GET /conversations": { items: [], total: 0 },
    "GET /conversations/c1": { id: "c1", title: "Undo a commit", status: "active", tickets: [] },
    "GET /conversations/c1/messages": { items, total: items.length },
    "GET /tickets/form-options": { categories: [], teams: [], mentors: [] },
  });
}

test("the chat labels an unreviewed answer as AI-generated", async () => {
  conversationApi([question, answer]);
  show(<AssistantView conversationId="c1" />, junior);
  const card = await screen.findByRole("article", { name: "AI answer" });
  expect(within(card).getByText("AI-generated")).toBeVisible();
  expect(screen.queryByRole("region", { name: "Human review" })).toBeNull();
});

test("the chat shows the human correction under the original answer, with the ticket", async () => {
  const corrected: Message = {
    ...answer,
    review_label: "human_corrected",
    human_review: {
      verdict: "partially_correct",
      corrected_answer: CORRECTION,
      explanation: WHY,
      reviewer_name: "Meera Iyer",
      created_at: "2026-12-01T12:00:00Z",
      ticket_id: "ticket-1",
      ticket_number: "EB-000001",
      label: "human_corrected",
    },
  };
  conversationApi([question, corrected]);
  show(<AssistantView conversationId="c1" />, junior);
  const card = await screen.findByRole("article", { name: "AI answer" });
  // The original stays exactly as the AI wrote it, with the label beside it.
  expect(card).toHaveTextContent("Use git revert 1.");
  expect(card).toHaveTextContent("Human-corrected");
  expect(card).not.toHaveTextContent("shared branch");

  const human = screen.getByRole("region", { name: "Human review" });
  expect(human).toHaveTextContent("Human review · Meera Iyer");
  expect(human).toHaveTextContent("Written by a senior employee, not by the AI.");
  expect(human).toHaveTextContent("Verdict: Partially correct");
  expect(human).toHaveTextContent("Use git revert HEAD on a shared branch.");
  expect(human).toHaveTextContent(WHY);
  expect(within(human).getByRole("link", { name: "Open ticket EB-000001" })).toHaveAttribute(
    "href",
    "/tickets/ticket-1",
  );
  // A person's review gets none of the AI's controls.
  expect(within(human).queryByRole("button")).toBeNull();
});

test("a 'not enough evidence' standard text has no badge until a mentor reviews it", async () => {
  const fixed: Message = {
    ...answer,
    content: "I do not know.",
    evidence_status: "insufficient",
    sources: [],
  };
  conversationApi([question, fixed]);
  const { unmount } = show(<AssistantView conversationId="c1" />, junior);
  const unreviewed = await screen.findByRole("article", { name: "AI assistant" });
  expect(unreviewed).toHaveTextContent("Standard text, not written by the AI.");
  expect(unreviewed).not.toHaveTextContent(/AI-generated|Human-reviewed|Human-corrected/);
  unmount();

  conversationApi([
    question,
    {
      ...fixed,
      review_label: "human_reviewed",
      human_review: {
        verdict: "insufficient",
        corrected_answer: null,
        explanation: "The guide does not cover this yet.",
        reviewer_name: "Meera Iyer",
        created_at: "2026-12-01T12:00:00Z",
        ticket_id: "ticket-1",
        ticket_number: "EB-000001",
        label: "human_reviewed",
      },
    },
  ]);
  show(<AssistantView conversationId="c1" />, junior);
  const reviewed = await screen.findByRole("article", { name: "AI assistant" });
  expect(within(reviewed).getByText("Human-reviewed")).toBeVisible();
  expect(screen.getByRole("region", { name: "Human review" })).toHaveTextContent(
    "Verdict: Not enough evidence",
  );
});
