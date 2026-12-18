import { focusManager } from "@tanstack/react-query";
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import { createQueryClient } from "@/app/providers";
import { AppShell } from "@/components/app-shell";
import { Toaster } from "@/components/ui/sonner";
import { AssistantView } from "@/features/assistant/assistant-view";
import { HomeView } from "@/features/dashboard/home-view";
import { NotificationsView } from "@/features/notifications/notifications-view";
import { MentorQueueView } from "@/features/tickets/ticket-pages";
import { TicketView } from "@/features/tickets/ticket-view";
import { pausePollingWhenIdle } from "@/lib/polling";
import type {
  AppNotification,
  Dashboard,
  Message,
  NotificationPreference,
  Ticket,
  TicketEvent,
  TicketStatus,
} from "@/types/api";

import { answer, failure, junior, mentor, mockApi, question, show, sse, ticket } from "./helpers";

const reply: AppNotification = {
  id: "n1",
  type: "ticket_reply",
  title: "Meera Iyer replied to EB-000001",
  body: "Cannot undo a commit",
  target_type: "ticket",
  target_id: "ticket-1",
  read_at: null,
  created_at: "2026-12-01T11:00:00Z",
};
const resolved: AppNotification = {
  ...reply,
  id: "n2",
  type: "ticket_resolved",
  title: "EB-000002 was resolved",
  body: "Branch names",
  target_id: "ticket-2",
  read_at: "2026-12-01T09:30:00Z",
  created_at: "2026-12-01T09:00:00Z",
};
const preferences: NotificationPreference[] = [
  { key: "ticket_reply", label: "Replies", description: "Someone replies.", enabled: true },
  { key: "ticket_resolved", label: "Resolutions", description: "It is solved.", enabled: true },
];

type Routes = Parameters<typeof mockApi>[0];
type Call = ReturnType<typeof mockApi>[number];

/** A small server that remembers what was read and which settings were chosen. */
function notificationApi(start: AppNotification[], more: Routes = {}) {
  let items = start;
  let settings = preferences;
  const unread = () => items.filter((item) => !item.read_at).length;
  const read = (item: AppNotification) => ({ ...item, read_at: "2026-12-01T12:00:00Z" });
  const routes: Routes = {
    "GET /ai/status": { mode: "live" },
    "GET /notifications/unread-count": () => ({ body: { unread: unread() } }),
    "GET /notifications": ({ path }: Call) => {
      const params = new URLSearchParams(path.split("?")[1]);
      const shown = items.filter((item) => params.get("unread_only") !== "true" || !item.read_at);
      const offset = Number(params.get("offset"));
      const page = shown.slice(offset, offset + Number(params.get("limit")));
      return { body: { items: page, total: shown.length, unread: unread() } };
    },
    "POST /notifications/read-all": () => {
      const updated = unread();
      items = items.map(read);
      return { body: { updated } };
    },
    "GET /notification-preferences": () => ({ body: settings }),
    "PATCH /notification-preferences": ({ body }: Call) => {
      const changes = (body as { preferences: Record<string, boolean> }).preferences;
      settings = settings.map((item) => ({ ...item, enabled: changes[item.key] ?? item.enabled }));
      return { body: settings };
    },
    ...more,
  };
  for (const { id } of start) {
    routes[`POST /notifications/${id}/read`] = () => {
      items = items.map((item) => (item.id === id ? read(item) : item));
      return { body: items.find((item) => item.id === id) };
    };
  }
  return mockApi(routes);
}

const posts = (calls: ReturnType<typeof mockApi>) =>
  calls.filter(({ method }) => method === "POST").map(({ path }) => path);

// --- The bell ------------------------------------------------------------------------------------

// The shell holds one bell for wide screens and one for phones; CSS shows one of them.
const bell = async (name: string) => (await screen.findAllByRole("button", { name }))[0];

test("the bell shows and names the number of unread notifications", async () => {
  notificationApi([reply, { ...reply, id: "n3" }, resolved]);
  show(<AppShell>Page</AppShell>, junior);
  const buttons = await screen.findAllByRole("button", { name: "Notifications, 2 unread" });
  expect(buttons).toHaveLength(2);
  for (const button of buttons) expect(button).toHaveTextContent("2");
});

test("without unread notifications the bell shows no number", async () => {
  const calls = notificationApi([resolved]);
  show(<AppShell>Page</AppShell>, junior);
  await waitFor(() => expect(calls.some(({ path }) => path.endsWith("unread-count"))).toBe(true));
  expect(await bell("Notifications")).toHaveTextContent("");
});

test("the bell opens the newest ones, and marks all of them as read", async () => {
  const calls = notificationApi([reply, resolved]);
  show(
    <>
      <AppShell>Page</AppShell>
      <Toaster />
    </>,
    junior,
  );
  await userEvent.click(await bell("Notifications, 1 unread"));
  const panel = await screen.findByRole("dialog", { name: "Newest notifications" });
  const [first, second] = await within(panel).findAllByRole("listitem");
  expect(first).toHaveTextContent("New reply");
  expect(first).toHaveTextContent("Unread");
  expect(second).toHaveTextContent("Ticket resolved");
  expect(second).not.toHaveTextContent("Unread");
  expect(within(panel).getByRole("link", { name: "View all notifications" })).toHaveAttribute(
    "href",
    "/notifications",
  );

  await userEvent.click(within(panel).getByRole("button", { name: "Mark all as read" }));
  expect(await bell("Notifications")).toBeInTheDocument();
  expect(await screen.findByText("All notifications marked as read")).toBeInTheDocument();
  await waitFor(() => expect(panel).not.toHaveTextContent("Unread"));
  expect(within(panel).queryByRole("button", { name: "Mark all as read" })).toBeNull();
  expect(panel).toHaveFocus();
  expect(posts(calls)).toEqual(["/notifications/read-all"]);
});

test("the bell's panel has empty and error states", async () => {
  notificationApi([]);
  const { unmount } = show(<AppShell>Page</AppShell>, junior);
  await userEvent.click(await bell("Notifications"));
  expect(await screen.findByText(/No notifications yet/)).toBeInTheDocument();
  unmount();

  notificationApi([], { "GET /notifications": failure(503, "X", "Try again in a moment.") });
  show(<AppShell>Page</AppShell>, junior);
  await userEvent.click(await bell("Notifications"));
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("Try again in a moment.");
  expect(within(alert).getByRole("button", { name: "Try again" })).toBeEnabled();
});

// --- The notification centre ---------------------------------------------------------------------

/** jsdom cannot leave the page, so the click itself is enough. */
function stayOnPage() {
  const stay = (event: Event) => event.preventDefault();
  document.addEventListener("click", stay, true);
  return () => document.removeEventListener("click", stay, true);
}

test("a learning notification opens the module, not a ticket", async () => {
  notificationApi([
    {
      ...reply,
      id: "n3",
      type: "learning_assigned",
      title: "Recommended: SQL fundamentals",
      body: "Your mentor Meera Iyer recommended it to you.",
      target_type: "learning_module",
      target_id: "module-sql",
    },
  ]);
  show(<NotificationsView />, junior);
  const link = await screen.findByRole("link", { name: /Recommended: SQL fundamentals/ });
  expect(link).toHaveAttribute("href", "/learning/modules/module-sql");
  expect(link).toHaveTextContent("Learning");
});

test("opening a notification goes to its ticket and marks it as read once", async () => {
  const calls = notificationApi([reply, resolved]);
  show(<NotificationsView />, junior);
  const unread = await screen.findByRole("link", { name: /Meera Iyer replied/ });
  expect(unread).toHaveAttribute("href", "/tickets/ticket-1");
  expect(unread).toHaveTextContent("Cannot undo a commit");
  expect(unread.querySelector("time")).toHaveAttribute("datetime", reply.created_at);
  const read = screen.getByRole("link", { name: /EB-000002 was resolved/ });
  expect(read).toHaveAttribute("href", "/tickets/ticket-2");

  const restore = stayOnPage();
  await userEvent.click(unread);
  await userEvent.click(read);
  restore();
  await waitFor(() => expect(unread).not.toHaveTextContent("Unread"));
  expect(posts(calls)).toEqual(["/notifications/n1/read"]);
});

test.each([
  ["article_submitted", "article", "Article to review", "/articles/target-1"],
  ["article_reviewed", "article", "Article reviewed", "/articles/target-1"],
  ["article_assigned", "article", "Article given to you", "/articles/target-1"],
  ["article_flagged", "article", "Article reported", "/articles/target-1"],
  ["answer_reviewed", "conversation", "AI answer reviewed", "/assistant/target-1"],
] as const)("news of the type %s opens the right page", async (type, target_type, label, page) => {
  notificationApi([{ ...reply, type, target_type, target_id: "target-1", title: "News" }]);
  show(<NotificationsView />, junior);
  const link = await screen.findByRole("link", { name: /News/ });
  expect(link).toHaveAttribute("href", page);
  expect(link).toHaveTextContent(label);
});

test("one notification is marked as read, and the keyboard stays on its row", async () => {
  const calls = notificationApi([reply, { ...reply, id: "n3", title: "Another reply" }]);
  show(<NotificationsView />, junior);
  await userEvent.click(
    await screen.findByRole("button", { name: "Mark as read: Meera Iyer replied to EB-000001" }),
  );
  const row = screen.getByRole("link", { name: /Meera Iyer replied/ });
  await waitFor(() => expect(row).not.toHaveTextContent("Unread"));
  expect(row).toHaveFocus();
  expect(screen.getByRole("link", { name: /Another reply/ })).toHaveTextContent("Unread");
  expect(await screen.findByRole("button", { name: "Unread (1)" })).toBeInTheDocument();
  expect(posts(calls)).toEqual(["/notifications/n1/read"]);
});

test("with the Unread filter the keyboard goes to the next row, because the read one leaves", async () => {
  const unread = ["First", "Second", "Third"].map((title) => ({ ...reply, id: title, title }));
  notificationApi(unread);
  show(<NotificationsView />, junior);
  await userEvent.click(await screen.findByRole("button", { name: "Unread (3)" }));
  const markRead = async (title: string) => {
    await userEvent.click(await screen.findByRole("button", { name: `Mark as read: ${title}` }));
    await waitFor(() => expect(screen.queryByText(title)).toBeNull());
  };
  await markRead("Second");
  expect(screen.getByRole("link", { name: /Third/ })).toHaveFocus();
  await markRead("Third"); // the last row, so the one before it
  expect(screen.getByRole("link", { name: /First/ })).toHaveFocus();
  await markRead("First");
  expect(await screen.findByText("Nothing unread")).toBeInTheDocument();
  expect(document.activeElement).toHaveAttribute("data-notifications");
});

test("the filter shows only unread ones, and an empty state when all are read", async () => {
  notificationApi([reply, resolved]);
  show(<NotificationsView />, junior);
  expect(await screen.findByText("EB-000002 was resolved")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "All" })).toHaveAttribute("aria-pressed", "true");

  const unread = await screen.findByRole("button", { name: "Unread (1)" });
  await userEvent.click(unread);
  expect(unread).toHaveAttribute("aria-pressed", "true");
  expect(await screen.findByText("Meera Iyer replied to EB-000001")).toBeInTheDocument();
  expect(screen.queryByText("EB-000002 was resolved")).toBeNull();

  await userEvent.click(screen.getByRole("button", { name: "Mark all as read" }));
  expect(await screen.findByText("Nothing unread")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Mark all as read" })).toBeNull();
});

test("a long list has pages, and an emptied last page goes back to one with items", async () => {
  const many = Array.from({ length: 21 }, (_, index) => ({
    ...reply,
    id: `many-${index}`,
    title: `Reply number ${index}`,
  }));
  notificationApi(many);
  show(<NotificationsView />, junior);
  await userEvent.click(await screen.findByRole("button", { name: "Unread (21)" }));
  await userEvent.click(await screen.findByRole("button", { name: "Next" }));
  await userEvent.click(
    await screen.findByRole("button", { name: "Mark as read: Reply number 20" }),
  );
  expect(await screen.findByText("Reply number 0")).toBeInTheDocument();
  expect(screen.queryByText("Reply number 20")).toBeNull();
});

test("the notification centre has empty and error states", async () => {
  notificationApi([]);
  const { unmount } = show(<NotificationsView />, junior);
  expect(await screen.findByText("No notifications yet")).toBeInTheDocument();
  unmount();

  notificationApi([], { "GET /notifications": failure(503, "X", "Try again in a moment.") });
  show(<NotificationsView />, junior);
  expect(await screen.findByRole("alert")).toHaveTextContent("Try again in a moment.");
});

// --- Preferences ---------------------------------------------------------------------------------

test("each type has its own labelled switch, saved at once", async () => {
  const calls = notificationApi([]);
  show(
    <>
      <NotificationsView />
      <Toaster />
    </>,
    junior,
  );
  const replies = await screen.findByRole("checkbox", { name: "Replies" });
  expect(replies).toBeChecked();
  expect(replies).toHaveAccessibleDescription("Someone replies.");
  await userEvent.click(replies);
  expect(replies).not.toBeChecked();
  expect(await screen.findByText("Notification settings saved")).toBeInTheDocument();
  expect(calls.find(({ method }) => method === "PATCH")?.body).toEqual({
    preferences: { ticket_reply: false },
  });
  expect(screen.getByRole("checkbox", { name: "Resolutions" })).toBeChecked();
  expect(replies).not.toBeChecked();
});

test("a switch that could not be saved moves back and says why", async () => {
  notificationApi([], {
    "PATCH /notification-preferences": failure(503, "X", "Try again in a moment."),
  });
  show(
    <>
      <NotificationsView />
      <Toaster />
    </>,
    junior,
    createQueryClient(),
  );
  const replies = await screen.findByRole("checkbox", { name: "Replies" });
  await userEvent.click(replies);
  expect(await screen.findByText("Try again in a moment.")).toBeInTheDocument();
  await waitFor(() => expect(replies).toBeChecked());
});

// --- News without a reload -----------------------------------------------------------------------

const meera = { id: mentor.id, name: mentor.name, job_title: null };
const inProgress = { ...ticket, status: "in_progress" as const, assigned_to: meera };
const message = {
  id: "m1",
  body: "Use revert, not reset.",
  visibility: "public",
  created_at: "2026-12-01T11:00:00Z",
  sender: meera,
};

describe("polling", () => {
  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
  });
  afterEach(() => {
    vi.useRealTimers();
    focusManager.setFocused(undefined);
  });
  const user = () => userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
  const wait = (seconds: number) => act(() => vi.advanceTimersByTimeAsync(seconds * 1000));

  /** A ticket on the server that the test changes while the page is open. */
  function ticketServer(start: Partial<Ticket>, more: Routes = {}) {
    const server = {
      ticket: { ...inProgress, ...start } as Ticket,
      messages: [] as unknown[],
      gone: false,
    };
    const calls = mockApi({
      "GET /ai/status": { mode: "live" },
      "GET /tickets/ticket-1": () =>
        server.gone ? failure(404, "NOT_FOUND", "Ticket not found.")() : { body: server.ticket },
      "GET /tickets/ticket-1/messages": () => ({
        body: { items: server.messages, total: server.messages.length },
      }),
      "GET /tickets/ticket-1/events": [],
      "GET /tickets/ticket-1/attachments": [],
      ...more,
    });
    const count = (path: string) => calls.filter((call) => call.path.startsWith(path)).length;
    return { server, calls, count };
  }

  test("a reply appears on an open ticket, and what is being typed stays", async () => {
    const { server } = ticketServer({ allowed_actions: ["reply"] });
    const scroll = vi.spyOn(Element.prototype, "scrollIntoView");
    show(<TicketView id="ticket-1" />, junior);
    const field = await screen.findByLabelText("Your reply");
    await user().type(field, "I tried that");
    expect(screen.queryByText(message.body)).toBeNull();

    server.messages = [message];
    await wait(16);
    expect(await screen.findByText(message.body)).toBeInTheDocument();
    expect(field).toHaveValue("I tried that");
    expect(field).toHaveFocus();
    expect(scroll).not.toHaveBeenCalled();
  });

  test("a new notification refreshes the bell and the ticket that is open", async () => {
    let unread = 0;
    const { server, calls } = ticketServer(
      { status: "closed", allowed_actions: ["reopen"] },
      { "GET /notifications/unread-count": () => ({ body: { unread } }) },
    );
    show(
      <AppShell>
        <TicketView id="ticket-1" />
      </AppShell>,
      mentor,
    );
    expect(await screen.findByText(/This ticket is closed/)).toBeInTheDocument();
    const reads = () => calls.filter(({ path }) => path === "/tickets/ticket-1").length;
    const before = reads();
    await wait(60);
    // A closed ticket is not asked for again by itself.
    expect(reads()).toBe(before);

    unread = 1;
    server.ticket = { ...inProgress, allowed_actions: ["resolve"] };
    await wait(16);
    expect(await screen.findAllByRole("button", { name: "Notifications, 1 unread" })).toHaveLength(
      2,
    );
    expect(await screen.findByRole("button", { name: "Resolve ticket" })).toBeInTheDocument();
    expect(reads()).toBe(before + 1);
  });

  test("the number of new notifications is announced, and only when it rises", async () => {
    let unread = 1;
    ticketServer({}, { "GET /notifications/unread-count": () => ({ body: { unread } }) });
    show(<AppShell>Page</AppShell>, junior);
    await bell("Notifications, 1 unread");
    const announced = screen.getByRole("status", { name: "New notifications" });
    expect(announced).toBeEmptyDOMElement();
    unread = 2;
    await wait(16);
    expect(announced).toHaveTextContent("1 new notification, 2 unread");
    unread = 4;
    await wait(16);
    expect(announced).toHaveTextContent("2 new notifications, 4 unread");
    unread = 0;
    await wait(16);
    expect(announced).toBeEmptyDOMElement();
  });

  test("a new notification refreshes the notification list and the home page", async () => {
    let items: AppNotification[] = [];
    const home = (): Dashboard => ({
      employee: {
        recent_conversations: [],
        open_tickets: { items: [], total: 0 },
        recent_mentor_feedback: [],
        learning_recommendations: [],
        learning_assignments: [],
        learning_counts: { in_progress_modules: 0, completed_modules: 0, open_assignments: 0 },
        my_mentor: null,
        mentor_request: null,
        notifications: { unread: items.length, latest: items },
      },
      mentor: null,
      reviewer: null,
      knowledge: null,
    });
    const { count } = ticketServer(
      {},
      {
        "GET /notifications/unread-count": () => ({ body: { unread: items.length } }),
        "GET /notifications": () => ({
          body: { items, total: items.length, unread: items.length },
        }),
        "GET /notification-preferences": [],
        "GET /dashboard": () => ({ body: home() }),
      },
    );
    show(
      <AppShell>
        <NotificationsView />
        <HomeView />
      </AppShell>,
      junior,
    );
    expect(await screen.findAllByText("No notifications yet")).toHaveLength(2);
    await wait(1);
    const before = count("/dashboard");
    items = [reply];
    await wait(16);
    expect(await screen.findAllByRole("link", { name: /Meera Iyer replied/ })).toHaveLength(2);
    expect(count("/dashboard")).toBe(before + 1);
  });

  test("nothing is asked in a background tab, or after the session has ended", async () => {
    let signedOut = false;
    const { count } = ticketServer(
      {},
      {
        "GET /notifications/unread-count": () =>
          signedOut
            ? failure(401, "NOT_AUTHENTICATED", "Please sign in.")()
            : { body: { unread: 0 } },
        "POST /auth/refresh": failure(401, "NOT_AUTHENTICATED", "Please sign in."),
      },
    );
    const asked = () => count("/notifications/unread-count");
    show(<AppShell>Page</AppShell>, junior);
    await bell("Notifications");
    await waitFor(() => expect(asked()).toBe(1));
    focusManager.setFocused(false);
    await wait(60);
    expect(asked()).toBe(1);

    signedOut = true;
    await act(async () => focusManager.setFocused(true));
    await waitFor(() => expect(asked()).toBe(2));
    await wait(60);
    expect(asked()).toBe(2);

    // Signed in again in another tab: coming back here starts it again.
    signedOut = false;
    await act(async () => {
      focusManager.setFocused(false);
      focusManager.setFocused(true);
    });
    await wait(31);
    expect(asked()).toBeGreaterThanOrEqual(4);
  });

  test("a page that nobody uses stops asking, so that the session can end", async () => {
    pausePollingWhenIdle(); // again, for the clock of this test
    const { count } = ticketServer({});
    const asked = () => count("/notifications/unread-count");
    show(<AppShell>Page</AppShell>, junior);
    await waitFor(() => expect(asked()).toBe(1));
    await wait(20 * 60);
    expect(asked()).toBeGreaterThan(70);
    await user().keyboard("{Shift}");
    const atLastInput = asked();
    await wait(29 * 60);
    expect(asked()).toBeGreaterThan(atLastInput + 100);

    await wait(2 * 60);
    const whenIdle = asked();
    await wait(60 * 60);
    expect(asked()).toBe(whenIdle);

    // Back at the desk: it asks at once, and goes on.
    await user().keyboard("{Shift}");
    await waitFor(() => expect(asked()).toBe(whenIdle + 1));
    await wait(31);
    expect(asked()).toBe(whenIdle + 3);
  }, 30_000);

  test("the end of a ticket also brings the last reply and the reason", async () => {
    // The new status arrives a little later than the replies and the activity of the same round.
    const rejected: TicketEvent = {
      id: "e1",
      kind: "status_changed",
      actor: meera,
      from_status: "in_progress",
      to_status: "rejected",
      reason: "Ask the office desk.",
      mentor: null,
      created_at: "2026-12-01T12:00:00Z",
    };
    let isRejected = false;
    let isCommitted = false;
    const { count } = ticketServer(
      {},
      {
        "GET /tickets/ticket-1": async () => {
          if (!isRejected) return { body: inProgress };
          await new Promise((resolve) => setTimeout(resolve, 1000));
          isCommitted = true;
          return { body: { ...inProgress, status: "rejected", allowed_actions: [] } };
        },
        "GET /tickets/ticket-1/messages": () => ({
          body: { items: isCommitted ? [message] : [], total: isCommitted ? 1 : 0 },
        }),
        "GET /tickets/ticket-1/events": () => ({ body: isCommitted ? [rejected] : [] }),
      },
    );
    show(<TicketView id="ticket-1" />, junior);
    await screen.findByRole("region", { name: "Activity" });
    isRejected = true;
    await wait(20);
    expect(await screen.findByText(message.body)).toBeInTheDocument();
    expect(screen.getAllByText(/Ask the office desk/).length).toBeGreaterThan(0);
    const asked = count("/tickets/ticket-1");
    await wait(120);
    expect(count("/tickets/ticket-1")).toBe(asked);
  });

  test("a new ticket appears in the mentor queue by itself", async () => {
    let waiting: Ticket[] = [];
    const counts = (total: number) => ({ total, by_status: {}, by_priority: {}, workload: null });
    let works = true;
    ticketServer(
      {},
      {
        "GET /tickets/form-options": { categories: [], teams: [], mentors: [] },
        "GET /tickets/summary": () => ({ body: counts(waiting.length) }),
        "GET /tickets": ({ path }: Call) => {
          if (!works) return failure(503, "X", "Try again in a moment.")();
          const items = path.includes("view=unassigned") ? waiting : [];
          return { body: { items, total: items.length } };
        },
      },
    );
    show(<MentorQueueView />, mentor);
    expect(await screen.findByText("Nobody is waiting")).toBeInTheDocument();
    waiting = [ticket];
    await wait(31);
    expect(await screen.findByRole("link", { name: /Cannot undo a commit/ })).toBeInTheDocument();
    expect(screen.queryByText("Nobody is waiting")).toBeNull();
    // One failed refresh does not take the list away.
    works = false;
    await wait(31);
    expect(screen.getByRole("link", { name: /Cannot undo a commit/ })).toBeInTheDocument();
  });

  test("a ticket that is gone says so, and keeps the text that was not sent", async () => {
    const { server, count } = ticketServer({
      status: "open",
      assigned_to: null,
      allowed_actions: ["claim", "note"],
    });
    show(<TicketView id="ticket-1" />, mentor);
    await user().type(await screen.findByLabelText("Your internal note"), "A first look.");
    server.gone = true;
    await wait(16);
    expect(await screen.findByText("This ticket was not found")).toBeVisible();
    expect(screen.getByText(/It is not available to you/)).toBeVisible();
    expect(screen.getByRole("link", { name: "Go to my tickets" })).toHaveAttribute(
      "href",
      "/tickets",
    );
    expect(screen.getByRole("link", { name: "Go to the mentor queue" })).toHaveAttribute(
      "href",
      "/queue",
    );
    expect(await screen.findByLabelText("Your internal note was not sent")).toHaveValue(
      "A first look.",
    );
    const asked = count("/tickets/ticket-1");
    await wait(60);
    expect(count("/tickets/ticket-1")).toBe(asked);
  });

  test("an open dialog keeps its text when the ticket changes, and says why it was refused", async () => {
    const refused = "This ticket is cancelled, so that is not possible.";
    const { server } = ticketServer(
      { allowed_actions: ["reply", "resolve"] },
      { "POST /tickets/ticket-1/resolve": failure(409, "INVALID_TICKET_STATUS", refused) },
    );
    show(<TicketView id="ticket-1" />, mentor);
    await user().click(await screen.findByRole("button", { name: "Resolve ticket" }));
    const summary = screen.getByLabelText("Summary of the solution");
    await user().type(summary, "Use git revert");
    server.ticket = { ...server.ticket, status: "cancelled", allowed_actions: [] };
    await wait(16);
    await waitFor(() => expect(document.body).toHaveTextContent("cancelled this ticket"));
    expect(summary).toHaveValue("Use git revert");
    expect(summary).toHaveFocus();

    const dialog = screen.getByRole("dialog");
    await user().click(within(dialog).getByRole("button", { name: "Resolve ticket" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(refused);
    expect(summary).toHaveValue("Use git revert");
    await user().click(within(dialog).getByRole("button", { name: "Cancel" }));
    await waitFor(() =>
      expect(screen.queryByRole("button", { name: "Resolve ticket" })).toBeNull(),
    );
  });

  test("a reply field that opens because of someone else does not take the cursor", async () => {
    const { server } = ticketServer({ status: "resolved", allowed_actions: ["reopen"] });
    show(<TicketView id="ticket-1" />, mentor);
    await screen.findByRole("button", { name: "Reopen ticket" });
    server.ticket = { ...server.ticket, status: "in_progress", allowed_actions: ["reply"] };
    await wait(61);
    expect(await screen.findByLabelText("Your reply")).not.toHaveFocus();
    expect(document.body).toHaveFocus();
  });

  test("someone reopens a ticket you just closed, and the cursor stays in your review", async () => {
    const { server } = ticketServer(
      { status: "resolved", allowed_actions: ["close", "reopen", "review_answer"] },
      {
        "POST /tickets/ticket-1/close": () => {
          server.ticket = {
            ...server.ticket,
            status: "closed",
            allowed_actions: ["reopen", "review_answer"],
          };
          return { body: server.ticket };
        },
        "GET /notifications/unread-count": () => ({ body: { unread } }),
      },
    );
    let unread = 0;
    show(
      <AppShell>
        <TicketView id="ticket-1" />
      </AppShell>,
      mentor,
    );
    await user().click(await screen.findByRole("button", { name: "Close ticket" }));
    await user().click(await screen.findByRole("button", { name: "Start review" }));
    await user().click(screen.getByRole("radio", { name: /Incorrect/ }));
    const field = screen.getByLabelText(/^Corrected answer/);
    await user().type(field, "Use git");

    unread = 1;
    server.ticket = {
      ...server.ticket,
      status: "in_progress",
      allowed_actions: ["reply", "review_answer"],
    };
    await wait(16);
    expect(await screen.findByLabelText("Your reply")).toBeInTheDocument();
    expect(field).toHaveFocus();
    await user().keyboard(" revert");
    expect(field).toHaveValue("Use git revert");
  });

  test("after reopening a ticket yourself, the cursor is in the reply field", async () => {
    const { server } = ticketServer(
      { status: "resolved", allowed_actions: ["reopen"] },
      {
        "POST /tickets/ticket-1/reopen": () => {
          server.ticket = { ...server.ticket, status: "in_progress", allowed_actions: ["reply"] };
          return { body: server.ticket };
        },
      },
    );
    show(<TicketView id="ticket-1" />, junior);
    await user().click(await screen.findByRole("button", { name: "Reopen ticket" }));
    await user().type(screen.getByLabelText("Why does it need more work?"), "It came back");
    await user().click(
      within(screen.getByRole("dialog")).getByRole("button", { name: "Reopen ticket" }),
    );
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await waitFor(() => expect(screen.getByLabelText("Your reply")).toHaveFocus());
  });

  const notice: Message = {
    ...answer,
    id: "notice-1",
    sender_type: "system",
    content: "Meera Iyer is working on ticket EB-000001.",
    kind: "ticket_update",
    ticket_id: "ticket-1",
    ticket_number: "EB-000001",
    ticket_status: "in_progress",
    evidence_status: null,
    review_label: null,
    question_id: null,
    sources: [],
  };

  /** A conversation with one ticket. Its messages change on the server while the page is open. */
  function chatServer(status: TicketStatus, more: Routes = {}) {
    const server = { messages: [question, answer], status };
    const linked = { id: "ticket-1", ticket_number: "EB-000001", title: "Undo", assigned_to: null };
    const calls = mockApi({
      "GET /ai/status": { mode: "live" },
      "GET /conversations": { items: [], total: 0 },
      "GET /conversations/c1": () => ({
        body: {
          id: "c1",
          title: "Undo a commit",
          status: "active",
          tickets: [{ ...linked, status: server.status }],
        },
      }),
      "GET /conversations/c1/messages": () => ({
        body: { items: server.messages, total: server.messages.length },
      }),
      ...more,
    });
    const reads = () =>
      calls.filter(
        ({ method, path }) => method === "GET" && path.startsWith("/conversations/c1/messages"),
      ).length;
    return { server, reads };
  }

  test("a chat shows news from its ticket without moving the page or the typed question", async () => {
    const { server } = chatServer("in_progress");
    show(<AssistantView conversationId="c1" />, junior);
    const field = await screen.findByLabelText("Write your question");
    await user().type(field, "And after a push?");
    const scroll = vi.spyOn(Element.prototype, "scrollIntoView");
    server.messages = [question, answer, notice];
    await wait(31);
    expect(await screen.findByRole("region", { name: "Ticket update" })).toHaveTextContent(
      "Meera Iyer is working on ticket",
    );
    expect(field).toHaveValue("And after a push?");
    expect(field).toHaveFocus();
    expect(scroll).not.toHaveBeenCalled();
  });

  test("a chat whose tickets are finished does not ask for news", async () => {
    const { reads } = chatServer("closed");
    show(<AssistantView conversationId="c1" />, junior);
    await screen.findByRole("article", { name: "AI answer" });
    await wait(90);
    expect(reads()).toBe(1);
  });

  const resolution: Message = {
    ...notice,
    id: "resolution-1",
    content: "Revert it, then push.",
    kind: "ticket_resolution",
    ticket_status: "resolved",
    sender_name: mentor.name,
  };

  test("a chat shows the resolution, also when its user is not notified of it", async () => {
    let isResolved = false;
    let isCommitted = false;
    const linked = { id: "ticket-1", ticket_number: "EB-000001", title: "Undo", assigned_to: null };
    const status = () => (isResolved ? "resolved" : "in_progress");
    chatServer("in_progress", {
      // The conversation answers later than the messages of the same round.
      "GET /conversations/c1": async () => {
        if (isResolved) await new Promise((resolve) => setTimeout(resolve, 1000));
        isCommitted = isResolved;
        const tickets = [{ ...linked, status: status() }];
        return { body: { id: "c1", title: "Undo a commit", status: "active", tickets } };
      },
      "GET /conversations/c1/messages": () => {
        const items = isCommitted ? [question, answer, resolution] : [question, answer];
        return { body: { items, total: items.length } };
      },
    });
    show(<AssistantView conversationId="c1" />, junior);
    await screen.findByRole("article", { name: "AI answer" });
    isResolved = true;
    await wait(33);
    expect(
      screen.getByRole("article", { name: "Answer from a senior employee" }),
    ).toHaveTextContent("Revert it, then push.");
  });

  test("a review saved after the ticket was resolved reaches the open chat", async () => {
    const { server } = chatServer("resolved");
    show(<AssistantView conversationId="c1" />, junior);
    await screen.findByText("AI-generated");
    server.messages = [question, { ...answer, review_label: "human_reviewed" }];
    await wait(61);
    expect(await screen.findByText("Human-reviewed")).toBeInTheDocument();
  });

  test("a new notification refreshes a chat that does not ask by itself", async () => {
    let unread = 0;
    const { server } = chatServer("closed", {
      "GET /notifications/unread-count": () => ({ body: { unread } }),
    });
    show(
      <AppShell>
        <AssistantView conversationId="c1" />
      </AppShell>,
      junior,
    );
    await screen.findByRole("article", { name: "AI answer" });
    server.messages = [question, answer, notice];
    unread = 1;
    await wait(16);
    expect(await screen.findByRole("region", { name: "Ticket update" })).toBeInTheDocument();
  });

  test("an answer that is being written is not disturbed by news", async () => {
    let finish = () => {};
    let unread = 0;
    const asked = { ...question, id: "question-2", content: "And after a push?" };
    const answered = { ...answer, id: "answer-2", content: "Revert it too.", sources: [] };
    const text = (events: [string, unknown][]) => new TextEncoder().encode(String(sse(...events)));
    const reviewed: AppNotification = {
      ...reply,
      type: "answer_reviewed",
      title: "An answer that you reported was reviewed",
      target_type: "conversation",
      target_id: "c1",
    };
    const { server, reads } = chatServer("in_progress", {
      "GET /notifications/unread-count": () => ({ body: { unread } }),
      "GET /notifications": () => ({ body: { items: [reviewed], total: 1, unread } }),
      "POST /notifications/n1/read": { ...reviewed, read_at: "2026-12-01T12:00:00Z" },
      "POST /conversations/c1/messages/stream": () => ({
        body: new ReadableStream({
          start(controller) {
            controller.enqueue(text([["delta", { text: "Revert" }]]));
            finish = () => {
              server.messages = [...server.messages, asked, answered];
              controller.enqueue(
                text([
                  ["question", asked],
                  ["reply", answered],
                ]),
              );
              controller.close();
            };
          },
        }),
      }),
    });
    show(
      <AppShell>
        <AssistantView conversationId="c1" />
      </AppShell>,
      junior,
    );
    await user().type(await screen.findByLabelText("Write your question"), asked.content);
    await user().keyboard("{Enter}");
    const preview = await screen.findByRole("article", { name: "AI answer being written" });
    const before = reads();
    unread = 1;
    server.messages = [question, answer, notice];
    await wait(45);
    await user().click(await bell("Notifications, 1 unread"));
    const restore = stayOnPage();
    await user().click(await screen.findByRole("link", { name: /answer that you reported/ }));
    restore();
    await wait(1);
    expect(reads()).toBe(before);
    expect(preview).toHaveTextContent("Revert");

    const scrolled: Element[] = [];
    vi.spyOn(Element.prototype, "scrollIntoView").mockImplementation(function (this: Element) {
      scrolled.push(this);
    });
    await act(async () => finish());
    expect(await screen.findByText("Revert it too.")).toBeInTheDocument();
    // The news comes with the answer, and the page goes to the answer.
    expect(screen.getByRole("region", { name: "Ticket update" })).toBeInTheDocument();
    await waitFor(() => expect(scrolled.at(-1)).toHaveTextContent("Revert it too."));
  });
});
