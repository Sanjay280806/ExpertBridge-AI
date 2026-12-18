import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import { HomeView } from "@/features/dashboard/home-view";
import { MentorDirectoryView, MentorProfileView } from "@/features/mentors/directory-view";
import { MentoringView } from "@/features/mentors/mentoring-view";
import { notificationHref } from "@/features/notifications/notification-list";
import type { AppNotification, Dashboard, MentorProfile, MentorRequest } from "@/types/api";

import { type Call, failure, junior, mentor, mockApi, show } from "./helpers";

// Find a mentor and request one (slice 5.8).

const meera: MentorProfile = {
  id: "mentor-1",
  name: "Meera Iyer",
  job_title: "Senior Backend Engineer",
  team: "Payments",
  expertise_tags: ["Databases and SQL", "PostgreSQL"],
  availability_status: "available",
  accepting_requests: true,
  bio: "Backend and database work.",
  working_hours: "Mon–Fri, 9:00–17:00",
};

const tomas: MentorProfile = {
  ...meera,
  id: "mentor-2",
  name: "Tomas Silva",
  job_title: "Senior Frontend Engineer",
  expertise_tags: ["React"],
  availability_status: "busy",
  working_hours: null,
};

const options = {
  skills: [
    { id: "skill-sql", name: "SQL" },
    { id: "skill-git", name: "Git" },
  ],
  categories: [{ id: "cat-db", name: "Databases and SQL" }],
  teams: [{ id: "team-payments", name: "Payments", department: "Engineering" }],
};

const sam = { id: "junior-3", name: "Sam Carter", job_title: "Developer Intern" };

const pending: MentorRequest = {
  id: "request-1",
  junior: sam,
  mentor: { id: meera.id, name: meera.name, job_title: meera.job_title },
  message: "I would like help with SQL.",
  status: "pending",
  decision_reason: null,
  created_at: "2026-12-18T09:00:00Z",
  decided_at: null,
};

function home(employee: Partial<Dashboard["employee"]> = {}): Dashboard {
  return {
    employee: {
      recent_conversations: [],
      open_tickets: { items: [], total: 0 },
      recent_mentor_feedback: [],
      notifications: { unread: 0, latest: [] },
      learning_recommendations: [],
      learning_assignments: [],
      learning_counts: { in_progress_modules: 0, completed_modules: 0, open_assignments: 0 },
      my_mentor: null,
      mentor_request: null,
      ...employee,
    },
    mentor: null,
    reviewer: null,
    knowledge: null,
  };
}

test("the directory filters by skill and says when nothing matches", async () => {
  const calls = mockApi({
    "GET /mentors/filter-options": options,
    "GET /mentor-requests/me": [],
    "GET /mentors": (call: Call) => ({
      body: call.path.includes("skill_id=skill-git") ? [] : [meera, tomas],
    }),
  });
  show(<MentorDirectoryView />, junior);

  expect(await screen.findByRole("link", { name: /Meera Iyer/ })).toHaveAttribute(
    "href",
    "/mentors/mentor-1",
  );
  expect(screen.getByText("Mon–Fri, 9:00–17:00")).toBeInTheDocument();
  expect(screen.getByText("Busy")).toBeInTheDocument();

  await userEvent.selectOptions(screen.getByLabelText("Skill"), "skill-git");
  expect(await screen.findByText("No mentor matches")).toBeInTheDocument();
  expect(calls.map((call) => call.path)).toContain("/mentors?skill_id=skill-git");
  expect(screen.getByText("No requests yet")).toBeInTheDocument();
});

test("a junior asks a mentor, and the page says the request is waiting", async () => {
  let mine: MentorRequest[] = [];
  const calls = mockApi({
    "GET /mentors/mentor-1": meera,
    "GET /dashboard": home(),
    "GET /mentor-requests/me": () => ({ body: mine }),
    "POST /mentor-requests": () => {
      mine = [pending];
      return { status: 201, body: pending };
    },
  });
  show(<MentorProfileView id="mentor-1" />, junior);

  expect(await screen.findByRole("heading", { name: "Meera Iyer" })).toBeInTheDocument();
  await userEvent.type(
    await screen.findByLabelText("Message (optional)"),
    "I would like help with SQL.",
  );
  await userEvent.click(screen.getByRole("button", { name: "Ask to be my mentor" }));

  expect(await screen.findByText(/You asked Meera Iyer/)).toBeInTheDocument();
  expect(calls.find((call) => call.method === "POST")?.body).toEqual({
    mentor_id: "mentor-1",
    message: "I would like help with SQL.",
  });
});

test.each([
  [
    "it is already your mentor",
    home({ my_mentor: meera }),
    [],
    meera,
    "Meera Iyer is your mentor.",
  ],
  [
    "another request is open",
    home(),
    [{ ...pending, mentor: { id: tomas.id, name: tomas.name, job_title: null } }],
    meera,
    /open request to Tomas Silva/,
  ],
  [
    "the mentor takes no requests",
    home(),
    [],
    { ...meera, accepting_requests: false },
    "Meera Iyer is not taking requests right now.",
  ],
])("no request form when %s", async (_, dashboard, mine, profile, notice) => {
  mockApi({
    "GET /mentors/mentor-1": profile,
    "GET /dashboard": dashboard,
    "GET /mentor-requests/me": mine,
  });
  show(<MentorProfileView id="mentor-1" />, junior);

  expect(await screen.findByText(notice)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Ask to be my mentor" })).not.toBeInTheDocument();
});

test("a refused request shows the server's reason", async () => {
  mockApi({
    "GET /mentors/mentor-1": meera,
    "GET /dashboard": home(),
    "GET /mentor-requests/me": [],
    "POST /mentor-requests": failure(
      409,
      "MENTOR_NOT_ACCEPTING",
      "Meera Iyer is not taking requests right now.",
    ),
  });
  show(<MentorProfileView id="mentor-1" />, junior);

  await userEvent.click(await screen.findByRole("button", { name: "Ask to be my mentor" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("not taking requests");
});

test("a junior reads why a request was declined, and cancels an open one", async () => {
  let mine: MentorRequest[] = [
    { ...pending, id: "request-2", mentor: { id: tomas.id, name: tomas.name, job_title: null } },
    {
      ...pending,
      status: "declined",
      decision_reason: "No time this quarter.",
      decided_at: "2026-12-17T10:00:00Z",
    },
  ];
  const calls = mockApi({
    "GET /mentors/filter-options": options,
    "GET /mentors": [meera, tomas],
    "GET /mentor-requests/me": () => ({ body: mine }),
    "DELETE /mentor-requests/request-2": () => {
      const cancelled = { ...mine[0], status: "cancelled" as const };
      mine = [cancelled, mine[1]];
      return { body: cancelled };
    },
  });
  show(<MentorDirectoryView />, junior);

  expect(await screen.findByText("“No time this quarter.”")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Cancel the request to Tomas Silva" }));
  expect(await screen.findByText("Cancelled")).toBeInTheDocument();
  expect(calls.some((call) => call.method === "DELETE")).toBe(true);
});

test("a mentor accepts one request and declines another with a reason", async () => {
  const lena = {
    ...pending,
    id: "request-2",
    junior: { ...sam, id: "junior-2", name: "Lena Fischer" },
  };
  let incoming: MentorRequest[] = [pending, lena];
  const calls = mockApi({
    "GET /mentors/me/profile": meera,
    "GET /mentor-requests/incoming": () => ({ body: incoming }),
    "POST /mentor-requests/request-1/accept": () => {
      incoming = [lena, { ...pending, status: "accepted", decided_at: "2026-12-18T10:00:00Z" }];
      return { body: incoming[1] };
    },
    "POST /mentor-requests/request-2/decline": (call: Call) => {
      const declined = {
        ...lena,
        status: "declined" as const,
        decision_reason: (call.body as { reason: string }).reason,
        decided_at: "2026-12-18T10:05:00Z",
      };
      incoming = [incoming[1], declined];
      return { body: declined };
    },
  });
  show(<MentoringView />, mentor);

  expect(await screen.findAllByText("“I would like help with SQL.”")).toHaveLength(2);
  await userEvent.click(screen.getByRole("button", { name: "Accept Sam Carter" }));
  expect(await screen.findByText("Accepted")).toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: "Decline Lena Fischer" }));
  await userEvent.click(screen.getByRole("button", { name: "Decline request" }));
  expect(screen.getByText("Write why, so that they know what to do next")).toBeInTheDocument();
  await userEvent.type(screen.getByLabelText("Reason for Lena Fischer"), "Tomas knows React.");
  await userEvent.click(screen.getByRole("button", { name: "Decline request" }));
  expect(await screen.findByText("No open requests")).toBeInTheDocument();
  expect(calls.find((call) => call.path.endsWith("/decline"))?.body).toEqual({
    reason: "Tomas knows React.",
  });
});

test("a mentor saves their profile with expertise as a list", async () => {
  const calls = mockApi({
    "GET /mentors/me/profile": meera,
    "GET /mentor-requests/incoming": [],
    "PUT /mentors/me/profile": (call: Call) => ({ body: { ...meera, ...(call.body as object) } }),
  });
  show(<MentoringView />, mentor);

  const tags = await screen.findByLabelText("Expertise");
  await userEvent.clear(tags);
  await userEvent.type(tags, "SQL, PostgreSQL , ");
  await userEvent.selectOptions(screen.getByLabelText("Availability"), "away");
  await userEvent.click(screen.getByRole("checkbox", { name: "I take new mentee requests" }));
  await userEvent.click(screen.getByRole("button", { name: "Save profile" }));

  await waitFor(() =>
    expect(calls.find((call) => call.method === "PUT")?.body).toEqual({
      bio: "Backend and database work.",
      expertise_tags: ["SQL", "PostgreSQL"],
      availability_status: "away",
      working_hours: "Mon–Fri, 9:00–17:00",
      accepting_requests: false,
    }),
  );

  await userEvent.clear(tags);
  await userEvent.type(tags, Array.from({ length: 16 }, (_, n) => `tag ${n}`).join(", "));
  await userEvent.click(screen.getByRole("button", { name: "Save profile" }));
  expect(screen.getByText("Use at most 15 areas")).toBeInTheDocument();
});

test("the home page shows the accepted mentor, or how to find one", async () => {
  mockApi({ "GET /dashboard": home({ my_mentor: meera }) });
  const { unmount } = show(<HomeView />, junior);
  const panel = await screen.findByRole("region", { name: "Your mentor" });
  expect(panel).toHaveTextContent("Meera Iyer");
  expect(within(panel).getByRole("link", { name: /Meera Iyer/ })).toHaveAttribute(
    "href",
    "/mentors/mentor-1",
  );
  unmount();

  mockApi({ "GET /dashboard": home({ mentor_request: pending }) });
  show(<HomeView />, junior);
  expect(await screen.findByText("Waiting for Meera Iyer")).toBeInTheDocument();
});

test("mentor notifications open the right page", () => {
  const base = { target_type: "mentor_request", target_id: "request-1" } as AppNotification;
  expect(notificationHref({ ...base, type: "mentor_request_received" })).toBe("/mentoring");
  expect(notificationHref({ ...base, type: "mentor_request_accepted" })).toBe("/mentors");
  expect(notificationHref({ ...base, type: "mentor_request_declined" })).toBe("/mentors");
});
