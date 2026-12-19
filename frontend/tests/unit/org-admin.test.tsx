import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import { notificationHref } from "@/features/notifications/notification-list";
import { AccessDialog } from "@/features/people-admin/access-dialog";
import { TeamsView } from "@/features/people-admin/teams-view";
import type { AdminUser, AppNotification, Me } from "@/types/api";

import { failure, fill, junior, mockApi, show } from "./helpers";

const admin: Me = {
  ...junior,
  id: "admin-1",
  roles: ["admin"],
  permissions: ["assistant.use", "tickets.create", "users.manage"],
};
const payments = { id: "team-payments", name: "Payments", department: "Engineering" };
const mobile = { id: "team-mobile", name: "Mobile apps", department: "Engineering" };

const person = (fields: Partial<AdminUser> = {}): AdminUser => ({
  id: "user-1",
  name: "Sam Carter",
  email: "sam@example.com",
  job_title: null,
  experience_level: null,
  roles: ["junior"],
  team: payments,
  department: { id: "dep-eng", name: "Engineering" },
  mentor: { id: "mentor-1", name: "Meera Iyer", job_title: null },
  expertise_tags: [],
  is_active: true,
  is_demo: false,
  onboarding_completed: true,
  created_at: "2026-12-01T10:00:00Z",
  last_login_at: null,
  ...fields,
});

const OPTIONS = {
  roles: [
    { name: "junior", description: "Junior employee" },
    { name: "mentor", description: "Senior employee" },
    { name: "reviewer", description: "Knowledge reviewer or team lead" },
    { name: "admin", description: "Administrator" },
  ],
  teams: [payments, mobile],
  departments: [{ id: "dep-eng", name: "Engineering" }],
  mentors: [
    { id: "mentor-1", name: "Meera Iyer", job_title: null },
    { id: "mentor-2", name: "Tomas Silva", job_title: null },
  ],
};

function routes(extra: Record<string, unknown> = {}) {
  return mockApi({ "GET /admin/users/options": OPTIONS, ...extra });
}

const section = (name: string) => screen.getByRole("region", { name });

test("roles are saved as the complete set", async () => {
  const calls = routes({
    "PUT /admin/users/user-1/roles": person({ roles: ["junior", "mentor"] }),
  });
  show(<AccessDialog person={person()} open onOpenChange={() => {}} />, admin);
  const roles = await screen.findByRole("region", { name: "Roles" });
  await userEvent.click(within(roles).getByRole("checkbox", { name: /Senior mentor/ }));
  await userEvent.click(within(roles).getByRole("button", { name: "Save roles" }));
  const sent = calls.find((call) => call.path === "/admin/users/user-1/roles");
  expect(sent?.body).toEqual({ roles: ["junior", "mentor"] });
});

test("a refused role change is explained", async () => {
  routes({
    "PUT /admin/users/user-1/roles": failure(
      409,
      "MENTOR_HAS_OPEN_TICKETS",
      "Sam Carter still has 2 open ticket(s). Pass them on to another mentor first.",
    ),
  });
  show(<AccessDialog person={person({ roles: ["mentor"] })} open onOpenChange={() => {}} />, admin);
  const roles = await screen.findByRole("region", { name: "Roles" });
  await userEvent.click(within(roles).getByRole("checkbox", { name: /Junior employee/ }));
  await userEvent.click(within(roles).getByRole("checkbox", { name: /Senior mentor/ }));
  await userEvent.click(within(roles).getByRole("button", { name: "Save roles" }));
  expect(await within(roles).findByRole("alert")).toHaveTextContent("Pass them on");
});

test("a team move and a new mentor are sent", async () => {
  const calls = routes({
    "PUT /admin/users/user-1/team": person({ team: mobile }),
    "PUT /admin/users/user-1/mentor": person(),
  });
  show(<AccessDialog person={person()} open onOpenChange={() => {}} />, admin);
  await screen.findByRole("option", { name: "Mobile apps (Engineering)" });
  await userEvent.selectOptions(within(section("Team")).getByLabelText("Team"), "team-mobile");
  await userEvent.click(within(section("Team")).getByRole("button", { name: "Save team" }));
  await userEvent.selectOptions(within(section("Mentor")).getByLabelText("Mentor"), "mentor-2");
  await userEvent.click(within(section("Mentor")).getByRole("button", { name: "Save mentor" }));
  expect(calls.find((call) => call.path.endsWith("/team"))?.body).toEqual({
    team_id: "team-mobile",
    department_id: null,
  });
  await screen.findByRole("region", { name: "Mentor" });
  expect(calls.find((call) => call.path.endsWith("/mentor"))?.body).toEqual({
    mentor_user_id: "mentor-2",
  });
});

test("only juniors get a mentor, and only mentors expertise", async () => {
  const calls = routes({ "PUT /admin/users/user-1/expertise": person() });
  show(
    <AccessDialog
      person={person({ roles: ["mentor"], mentor: null, expertise_tags: ["Go"] })}
      open
      onOpenChange={() => {}}
    />,
    admin,
  );
  await screen.findByRole("region", { name: "Roles" });
  expect(screen.queryByRole("region", { name: "Mentor" })).not.toBeInTheDocument();
  const expertise = section("Expertise");
  await fill(within(expertise).getByLabelText("Expertise tags"), "Go, Kubernetes ,");
  await userEvent.click(within(expertise).getByRole("button", { name: "Save expertise" }));
  expect(calls.find((call) => call.path.endsWith("/expertise"))?.body).toEqual({
    expertise_tags: ["Go", "Kubernetes"],
  });
});

test("the teams page lists teams and creates one", async () => {
  const calls = mockApi({
    "GET /admin/teams": [
      {
        id: "team-payments",
        name: "Payments",
        description: "",
        department: { id: "dep-eng", name: "Engineering" },
        members: 2,
      },
    ],
    "GET /admin/departments": [
      { id: "dep-eng", name: "Engineering", description: "", teams: 1, people: 5 },
    ],
    "POST /admin/teams": () => ({ status: 201, body: {} }),
  });
  show(<TeamsView />, admin);
  expect(await screen.findByRole("cell", { name: "Payments" })).toBeInTheDocument();
  expect(screen.getByText("1 team · 5 active people")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "New team" }));
  const dialog = await screen.findByRole("dialog");
  await fill(within(dialog).getByLabelText("Name"), "Platform");
  await userEvent.click(within(dialog).getByRole("button", { name: "Create team" }));
  expect(calls.find((call) => call.method === "POST")?.body).toEqual({
    name: "Platform",
    department_id: "dep-eng",
    description: "",
  });
});

test("mentor notifications open the right page", () => {
  const base = { id: "n1", title: "", body: "", read_at: null, created_at: "" };
  const assigned = {
    ...base,
    type: "mentor_assigned",
    target_type: "user",
    target_id: "mentor-2",
  } satisfies AppNotification;
  expect(notificationHref(assigned)).toBe("/mentors/mentor-2");
  expect(notificationHref({ ...assigned, type: "mentee_assigned" })).toBe("/mentoring");
});
