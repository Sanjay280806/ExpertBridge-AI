import { QueryClient } from "@tanstack/react-query";
import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";

import { HomeView } from "@/features/dashboard/home-view";
import type {
  AppNotification,
  Conversation,
  Dashboard,
  Me,
  MentorFeedback,
  TicketCounts,
  TicketSummary,
} from "@/types/api";

import { failure, junior, mentor, mockApi, show, ticket } from "./helpers";

// The home page (slice 3.9): every panel with data and empty, and who sees which part.

const meera = { id: mentor.id, name: mentor.name, job_title: null };

function summary(changes: Partial<TicketSummary>): TicketSummary {
  return { ...ticket, ...changes };
}

const nobody: TicketCounts = { total: 0, by_status: {}, by_priority: {}, workload: null };

const empty: Dashboard = {
  employee: {
    recent_conversations: [],
    open_tickets: { items: [], total: 0 },
    recent_mentor_feedback: [],
    learning_recommendations: [],
    learning_assignments: [],
    learning_counts: { in_progress_modules: 0, completed_modules: 0, open_assignments: 0 },
    my_mentor: null,
    mentor_request: null,
    notifications: { unread: 0, latest: [] },
  },
  mentor: null,
  reviewer: null,
  knowledge: null,
};

const emptyMentor: NonNullable<Dashboard["mentor"]> = {
  unassigned: { items: [], total: 0 },
  assigned: { items: [], total: 0 },
  awaiting_acceptance: { items: [], total: 0 },
  waiting_for_employee: 0,
  queue_counts: nobody,
  own_counts: {
    ...nobody,
    workload: { active: 0, resolved_last_30_days: 0, average_first_response_minutes: null },
  },
};

function employee(changes: Partial<Dashboard["employee"]>): Dashboard {
  return { ...empty, employee: { ...empty.employee, ...changes } };
}

function feedback(changes: Partial<MentorFeedback>): MentorFeedback {
  return {
    kind: "reply",
    ticket_id: "ticket-1",
    ticket_number: "EB-000001",
    ticket_title: "Cannot undo a commit",
    mentor: meera,
    excerpt: "Use git revert on shared branches.",
    verdict: null,
    label: null,
    created_at: "2026-12-02T09:30:00Z",
    ...changes,
  };
}

function home(dashboard: Dashboard, user: Me = junior) {
  const calls = mockApi({ "GET /dashboard": dashboard });
  return { calls, ...show(<HomeView />, user) };
}

/** A panel by the start of its heading, which may end with a count. */
const panel = (title: string) => screen.findByRole("region", { name: new RegExp(`^${title}`) });

// --- Welcome and quick links ---------------------------------------------------------------------

test("the welcome names the role, job, team and department", async () => {
  home(empty);
  expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Hello, Arun");
  expect(
    screen.getByText("Junior employee · Junior developer · Payments team, Engineering"),
  ).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Ask ExpertBridge" })).toHaveAttribute(
    "href",
    "/assistant",
  );
});

test("someone without a team or job title is still welcomed", async () => {
  home(empty, { ...junior, job_title: null, team: null });
  expect(await screen.findByText("Junior employee")).toBeInTheDocument();
});

test("the quick links open things that exist", async () => {
  const { calls } = home(empty);
  const links = await screen.findByRole("navigation", { name: "Quick links" });
  expect(
    within(links)
      .getAllByRole("link")
      .map((link) => [link.textContent?.trim(), link.getAttribute("href")]),
  ).toEqual([
    ["Ask the AI", "/assistant"],
    ["Knowledge base", "/articles"],
    ["My tickets", "/tickets"],
    ["Notifications", "/notifications"],
    ["Find a mentor", "/mentors"],
  ]);
  // The form asks for its choices only once it is open.
  expect(calls.map((call) => call.path)).not.toContain("/tickets/form-options");
  await userEvent.click(within(links).getByRole("button", { name: "Ask a senior employee" }));
  expect(await screen.findByRole("dialog", { name: "Ask a senior employee" })).toBeInTheDocument();
});

// --- The employee's panels -----------------------------------------------------------------------

test("every empty panel says what to do next", async () => {
  home(empty);
  expect(await panel("Your open tickets")).toHaveTextContent("choose “Ask a senior employee”");
  expect(await panel("Recent mentor feedback")).toHaveTextContent("Ask a senior employee to start");
  const conversations = await panel("Recent conversations");
  expect(
    within(conversations).getByRole("link", { name: "Ask your first question" }),
  ).toHaveAttribute("href", "/assistant");
  const notifications = await panel("Notifications");
  expect(notifications).toHaveTextContent("No notifications yet");
  expect(notifications).not.toHaveTextContent("unread");
});

test("the learning panel shows what a mentor assigned, with counts only for the person", async () => {
  home(
    employee({
      learning_assignments: [
        {
          id: "assignment-1",
          module: {
            id: "module-sql",
            title: "SQL fundamentals",
            description: null,
            skill_id: "skill-sql",
            skill_name: "SQL",
            difficulty: "beginner",
            estimated_minutes: 40,
            lesson_count: 4,
            question_count: 4,
            enrollment: null,
          },
          kind: "recommended",
          note: "",
          due_date: null,
          by: "Your mentor Meera Iyer",
          created_at: "2026-12-10T09:00:00Z",
        },
      ],
      learning_counts: { in_progress_modules: 2, completed_modules: 1, open_assignments: 1 },
    }),
  );
  const learning = await panel("Your learning");
  expect(learning).toHaveTextContent("2 in progress, 1 completed. Only you see your progress.");
  expect(within(learning).getByText("Recommended by your mentor Meera Iyer")).toBeInTheDocument();
  expect(within(learning).getByRole("link", { name: /^SQL fundamentals/ })).toHaveAttribute(
    "href",
    "/learning/modules/module-sql",
  );
});

test("open tickets show their status in words, and conversations link to themselves", async () => {
  const conversation = {
    id: "c1",
    title: "Undo a commit",
    updated_at: "2026-12-01T10:00:00Z",
  } as Conversation;
  home(
    employee({
      open_tickets: {
        items: [summary({ status: "in_progress", assigned_to: meera })],
        total: 7,
      },
      recent_conversations: [conversation],
    }),
  );
  const tickets = await panel("Your open tickets");
  expect(within(tickets).getByRole("heading")).toHaveTextContent("7");
  expect(within(tickets).getByRole("link", { name: /Cannot undo a commit/ })).toHaveTextContent(
    "In progress",
  );
  expect(tickets).toHaveTextContent("With Meera Iyer");
  expect(
    within(await panel("Recent conversations")).getByRole("link", { name: /Undo a commit/ }),
  ).toHaveAttribute("href", "/assistant/c1");
});

test("mentor feedback says in words what the mentor did, and opens the ticket", async () => {
  home(
    employee({
      recent_mentor_feedback: [
        feedback({
          kind: "review",
          ticket_id: "ticket-3",
          ticket_number: "EB-000003",
          excerpt: "The rollback step was missing.",
          verdict: "partially_correct",
          label: "human_corrected",
          created_at: "2026-12-02T11:00:00Z",
        }),
        feedback({
          kind: "resolution",
          ticket_id: "ticket-2",
          ticket_number: "EB-000002",
          excerpt: "Revert the merge commit.",
          created_at: "2026-12-02T10:00:00Z",
        }),
        feedback({}),
      ],
    }),
  );
  const rows = within(await panel("Recent mentor feedback")).getAllByRole("link");
  expect(rows.map((row) => row.getAttribute("href"))).toEqual([
    "/tickets/ticket-3",
    "/tickets/ticket-2",
    "/tickets/ticket-1",
  ]);
  const [review, resolution, reply] = rows;
  expect(review).toHaveTextContent("Meera Iyer reviewed the AI answer");
  expect(review).toHaveTextContent("Verdict: Partially correct");
  expect(review).toHaveTextContent("Human-corrected");
  expect(review).toHaveTextContent("The rollback step was missing.");
  expect(resolution).toHaveTextContent("Meera Iyer resolved your ticket");
  expect(resolution).not.toHaveTextContent("Verdict");
  expect(reply).toHaveTextContent("Meera Iyer replied");
  expect(reply).toHaveTextContent("Use git revert on shared branches.");
  expect(reply).toHaveTextContent("EB-000001 · Cannot undo a commit");
  expect(reply).toHaveTextContent(/2 Dec 2026/);
});

test("the notifications panel shows the unread count and the newest ones", async () => {
  const notification: AppNotification = {
    id: "n1",
    type: "ticket_reply",
    title: "New reply on EB-000001",
    body: "Meera Iyer replied to “Cannot undo a commit”.",
    target_type: "ticket",
    target_id: "ticket-1",
    read_at: null,
    created_at: "2026-12-02T09:30:00Z",
  };
  home(employee({ notifications: { unread: 4, latest: [notification] } }));
  const notifications = await panel("Notifications");
  expect(within(notifications).getByRole("heading", { level: 2 })).toHaveTextContent("4 unread");
  expect(notifications).toHaveTextContent("New reply on EB-000001");
  expect(within(notifications).getByRole("link", { name: "All notifications" })).toHaveAttribute(
    "href",
    "/notifications",
  );
});

// --- The mentor's panels -------------------------------------------------------------------------

const busyMentor: Dashboard = {
  ...empty,
  mentor: {
    awaiting_acceptance: {
      items: [summary({ id: "t-1", title: "Release is blocked", status: "assigned" })],
      total: 1,
    },
    unassigned: {
      items: [summary({ id: "t-2", title: "VPN drops every hour", priority: "urgent" })],
      total: 6,
    },
    assigned: {
      items: [summary({ id: "t-3", title: "Flaky test", status: "in_progress" })],
      total: 3,
    },
    waiting_for_employee: 2,
    queue_counts: {
      total: 6,
      by_status: { open: 6 },
      by_priority: { normal: 5, urgent: 1 },
      workload: null,
    },
    own_counts: {
      total: 12,
      by_status: { closed: 9, waiting_for_employee: 2, in_progress: 1 },
      by_priority: { normal: 12 },
      workload: { active: 3, resolved_last_30_days: 9, average_first_response_minutes: 95 },
    },
  },
};

test("a mentor sees what waits for them first, then the queue and their own work", async () => {
  home(busyMentor, mentor);
  const acceptance = await panel("Awaiting your acceptance");
  expect(within(acceptance).getByRole("link", { name: /Release is blocked/ })).toHaveAttribute(
    "href",
    "/tickets/t-1",
  );

  const queue = await panel("Waiting for a mentor");
  expect(within(queue).getByRole("heading")).toHaveTextContent("6");
  expect(queue).toHaveTextContent("Waiting for a mentor: 6");
  expect(queue).toHaveTextContent("Urgent: 1 · Normal priority: 5");
  expect(within(queue).getByRole("link", { name: /VPN drops/ })).toHaveTextContent("Urgent");

  const own = await panel("Assigned to you");
  expect(own).toHaveTextContent("In progress: 1 · Waiting for the employee: 2 · Closed: 9");
  expect(within(own).getByRole("link", { name: /Flaky test/ })).toHaveTextContent("From Arun");

  const titles = screen.getAllByRole("heading", { level: 2 }).map((title) => title.textContent);
  expect(titles).toEqual([
    "Awaiting your acceptance1",
    "Waiting for a mentor6",
    "Assigned to you3",
    "Your workload",
    "Your open tickets",
    "Recent mentor feedback",
    "Recent conversations",
    "Notifications",
    "Recommended learning",
    "Your learning",
  ]);
});

/** The number under a name in the workload panel. */
async function figure(name: string) {
  const term = within(await panel("Your workload")).getByText(name);
  return term.parentElement!.querySelector("dd")!.textContent;
}

test("the workload shows the numbers of the API, with the time as a person says it", async () => {
  home(busyMentor, mentor);
  expect(await figure("Active tickets")).toBe("3");
  expect(await figure("Waiting for the employee")).toBe("2");
  expect(await figure("Resolved in the last 30 days")).toBe("9");
  expect(await figure("Average first response, last 30 days")).toBe("1 h 35 min");
});

test("a mentor who has not answered yet sees words instead of a made-up time", async () => {
  const own = busyMentor.mentor!.own_counts;
  home(
    {
      ...busyMentor,
      mentor: {
        ...busyMentor.mentor!,
        own_counts: {
          ...own,
          workload: { ...own.workload!, average_first_response_minutes: null },
        },
      },
    },
    mentor,
  );
  expect(await figure("Average first response, last 30 days")).toBe("No replies yet");
});

test("a mentor without any tickets is told what to do next", async () => {
  home({ ...empty, mentor: emptyMentor }, mentor);
  expect(await panel("Awaiting your acceptance")).toHaveTextContent("claim one from the queue");
  expect(await panel("Waiting for a mentor")).toHaveTextContent("Nobody is waiting");
  expect(await panel("Assigned to you")).toHaveTextContent("Claim a waiting ticket");
  const workload = await panel("Your workload");
  expect(workload).toHaveTextContent("Accept or claim a ticket");
  expect(workload.querySelector("dl")).toBeNull();
});

test("a junior gets no mentor part and no document part", async () => {
  home(empty);
  await panel("Your open tickets");
  for (const name of [/Awaiting/, /Waiting for a mentor/, /Assigned/, /workload/, /documents/]) {
    expect(screen.queryByRole("region", { name })).toBeNull();
  }
});

test("the document part still shows what waits for approval", async () => {
  home(
    { ...empty, knowledge: { in_use: 4, awaiting_approval: { items: [], total: 0 }, failed: 1 } },
    { ...junior, roles: ["admin"], permissions: [...junior.permissions, "knowledge.manage"] },
  );
  const documents = await panel("Company documents");
  expect(documents).toHaveTextContent("The AI uses 4 documents. 1 upload failed.");
  expect(documents).toHaveTextContent("Nothing needs approval");
});

// --- Loading and errors --------------------------------------------------------------------------

test("while the data loads, the welcome and quick links already work", async () => {
  mockApi({ "GET /dashboard": () => new Promise(() => {}) });
  show(<HomeView />, junior);
  expect(await screen.findByRole("status")).toHaveTextContent("Loading");
  expect(screen.getByRole("link", { name: "Ask ExpertBridge" })).toBeInTheDocument();
  expect(screen.getByRole("navigation", { name: "Quick links" })).toBeInTheDocument();
});

test("a failed load is explained and can be tried again", async () => {
  let works = false;
  mockApi({
    "GET /dashboard": () =>
      works ? { body: empty } : failure(500, "INTERNAL_ERROR", "Something went wrong.")(),
  });
  show(<HomeView />, junior);
  expect(await screen.findByRole("alert")).toHaveTextContent("Something went wrong.");
  expect(screen.getByRole("button", { name: "Ask a senior employee" })).toBeInTheDocument();
  works = true;
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await panel("Your open tickets")).toBeInTheDocument();
  expect(screen.queryByRole("alert")).toBeNull();
});

test("feedback without a notification, such as a review, appears by itself", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    let found: MentorFeedback[] = [];
    mockApi({ "GET /dashboard": () => ({ body: employee({ recent_mentor_feedback: found }) }) });
    show(<HomeView />, junior);
    expect(await screen.findByText("No feedback yet")).toBeInTheDocument();
    found = [feedback({ kind: "review", verdict: "correct", label: "human_reviewed" })];
    await act(() => vi.advanceTimersByTimeAsync(61_000));
    expect(await panel("Recent mentor feedback")).toHaveTextContent("reviewed the AI answer");
  } finally {
    vi.useRealTimers();
  }
});

test("when only a refresh fails, the last data stays on the page", async () => {
  let works = true;
  mockApi({
    "GET /dashboard": () =>
      works
        ? { body: employee({ open_tickets: { items: [summary({})], total: 1 } }) }
        : failure(500, "INTERNAL_ERROR", "Something went wrong.")(),
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  show(<HomeView />, junior, client);
  await panel("Your open tickets");
  works = false;
  await client.invalidateQueries({ queryKey: ["dashboard"] });
  expect(await screen.findByRole("alert")).toHaveTextContent("Something went wrong.");
  expect(screen.getByRole("link", { name: /Cannot undo a commit/ })).toBeInTheDocument();
});
