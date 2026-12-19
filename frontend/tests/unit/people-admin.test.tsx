import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";

import { AcceptInvitation, RegisterForm, RegisterLink } from "@/features/auth/new-account";
import { PeopleAdminView } from "@/features/people-admin/people-admin-view";
import type { AdminUser, CreatedInvitation, Me } from "@/types/api";

import { failure, fill, junior, mockApi, show } from "./helpers";
import { routerPush } from "./setup";

beforeEach(() => routerPush.mockClear());

const admin: Me = {
  ...junior,
  id: "admin-1",
  name: "Priya Raman",
  roles: ["admin"],
  permissions: ["assistant.use", "tickets.create", "users.manage"],
};

const payments = { id: "team-payments", name: "Payments", department: "Engineering" };

const person = (fields: Partial<AdminUser>): AdminUser => ({
  id: "user-1",
  name: "Arun Kumar",
  email: "arun@example.com",
  job_title: "Junior developer",
  experience_level: null,
  roles: ["junior"],
  team: payments,
  department: null,
  mentor: null,
  expertise_tags: [],
  is_active: true,
  is_demo: false,
  onboarding_completed: true,
  created_at: "2026-12-01T10:00:00Z",
  last_login_at: null,
  ...fields,
});

const OPTIONS = {
  roles: [{ name: "junior", description: "Junior employee" }],
  teams: [payments],
};

function adminRoutes(extra: Record<string, unknown> = {}) {
  return mockApi({
    "GET /admin/users": {
      items: [
        person({}),
        person({ id: "admin-1", name: "Priya Raman", email: "p@example.com", roles: ["admin"] }),
        person({ id: "user-3", name: "Sam Carter", email: "sam@example.com", is_active: false }),
      ],
      total: 3,
    },
    "GET /admin/users/options": OPTIONS,
    "GET /admin/invitations": [],
    "GET /admin/registration": { enabled: false },
    ...extra,
  });
}

test("the list shows status, and an administrator cannot deactivate themselves", async () => {
  adminRoutes();
  show(<PeopleAdminView />, admin);
  const arun = (await screen.findByText("arun@example.com")).closest("tr")!;
  expect(within(arun).getByText("Active")).toBeInTheDocument();
  expect(within(arun).getByRole("button", { name: "Deactivate Arun Kumar" })).toBeInTheDocument();
  const self = screen.getByText("p@example.com").closest("tr")!;
  expect(within(self).queryByRole("button", { name: /Deactivate/ })).not.toBeInTheDocument();
  const sam = screen.getByText("sam@example.com").closest("tr")!;
  expect(within(sam).getByText("Deactivated")).toBeInTheDocument();
  expect(within(sam).getByRole("button", { name: "Reactivate Sam Carter" })).toBeInTheDocument();
});

test("filters are sent to the server", async () => {
  const calls = adminRoutes();
  show(<PeopleAdminView />, admin);
  await screen.findByText("arun@example.com");
  await userEvent.selectOptions(screen.getByLabelText("Status"), "inactive");
  await userEvent.selectOptions(screen.getByLabelText("Role"), "mentor");
  await fill(screen.getByLabelText("Search"), "sam");
  const last = calls.filter((call) => call.path.startsWith("/admin/users?")).at(-1)!;
  const params = new URLSearchParams(last.path.split("?")[1]);
  expect(params.get("status")).toBe("inactive");
  expect(params.get("role")).toBe("mentor");
  expect(params.get("q")).toBe("sam");
});

test("deactivating asks first and explains what happens", async () => {
  const calls = adminRoutes({
    "POST /admin/users/user-1/deactivate": person({ is_active: false }),
  });
  show(<PeopleAdminView />, admin);
  await screen.findByText("arun@example.com");
  await userEvent.click(screen.getByRole("button", { name: "Deactivate Arun Kumar" }));
  const dialog = await screen.findByRole("dialog");
  expect(dialog).toHaveTextContent("signed out everywhere at once");
  await userEvent.click(within(dialog).getByRole("button", { name: "Deactivate" }));
  expect(calls.some((call) => call.path === "/admin/users/user-1/deactivate")).toBe(true);
});

test("the last administrator rule is explained", async () => {
  adminRoutes({
    "POST /admin/users/user-1/deactivate": failure(
      409,
      "LAST_ADMIN",
      "This is the last active administrator, so the account stays active.",
    ),
  });
  show(<PeopleAdminView />, admin);
  await screen.findByText("arun@example.com");
  await userEvent.click(screen.getByRole("button", { name: "Deactivate Arun Kumar" }));
  const dialog = await screen.findByRole("dialog");
  await userEvent.click(within(dialog).getByRole("button", { name: "Deactivate" }));
  expect(await within(dialog).findByRole("alert")).toHaveTextContent("last active administrator");
});

test("an invitation shows its link once, with the team chosen", async () => {
  const created: CreatedInvitation = {
    id: "inv-1",
    email: "ravi@example.com",
    name: "Ravi Menon",
    role: "mentor",
    team: payments,
    job_title: null,
    invited_by: { id: "admin-1", name: "Priya Raman", job_title: null },
    created_at: "2026-12-19T10:00:00Z",
    expires_at: "2026-12-22T10:00:00Z",
    status: "pending",
    link: "/invite/secret-token",
  };
  const calls = adminRoutes({ "POST /admin/invitations": () => ({ status: 201, body: created }) });
  show(<PeopleAdminView />, admin);
  await userEvent.click(await screen.findByRole("button", { name: "Invite someone" }));
  const dialog = await screen.findByRole("dialog");
  await fill(within(dialog).getByLabelText("Name"), "Ravi Menon");
  await fill(within(dialog).getByLabelText("Work email"), "ravi@example.com");
  await userEvent.selectOptions(within(dialog).getByLabelText("Role"), "mentor");
  await userEvent.selectOptions(within(dialog).getByLabelText("Team"), "team-payments");
  await userEvent.click(within(dialog).getByRole("button", { name: "Create invitation link" }));

  expect(await within(dialog).findByLabelText("Link")).toHaveValue(
    `${window.location.origin}/invite/secret-token`,
  );
  expect(dialog).toHaveTextContent("shown only once");
  const sent = calls.find((call) => call.path === "/admin/invitations" && call.method === "POST");
  expect(sent?.body).toEqual({
    name: "Ravi Menon",
    email: "ravi@example.com",
    role: "mentor",
    team_id: "team-payments",
    job_title: null,
  });
});

test("an invitation needs a name and a valid email", async () => {
  const calls = adminRoutes();
  show(<PeopleAdminView />, admin);
  await userEvent.click(await screen.findByRole("button", { name: "Invite someone" }));
  const dialog = await screen.findByRole("dialog");
  await userEvent.click(within(dialog).getByRole("button", { name: "Create invitation link" }));
  expect(await within(dialog).findByText("Enter their name")).toBeInTheDocument();
  expect(within(dialog).getByText("Enter a valid email address")).toBeInTheDocument();
  expect(calls.some((call) => call.method === "POST")).toBe(false);
});

// --- The invited person -----------------------------------------------------------------------

const LOOKUP = {
  name: "Ravi Menon",
  email: "ravi@example.com",
  role: "junior",
  team: "Payments",
  expires_at: "2026-12-22T10:00:00Z",
};

test("an invited person chooses a password and is signed in", async () => {
  const newcomer: Me = { ...junior, id: "user-9", name: "Ravi Menon", onboarding_completed: false };
  const calls = mockApi({
    "GET /auth/invitations/abc": LOOKUP,
    "POST /auth/invitations/abc/accept": newcomer,
  });
  show(<AcceptInvitation token="abc" />);
  expect(await screen.findByRole("heading", { name: "Welcome, Ravi Menon" })).toBeInTheDocument();
  expect(screen.getByText(/in Payments/)).toBeInTheDocument();

  await fill(screen.getByLabelText("Choose a password"), "short");
  await fill(screen.getByLabelText("Type it again"), "different");
  await userEvent.click(screen.getByRole("button", { name: "Create my account" }));
  expect(await screen.findByText("Use at least 12 characters")).toBeInTheDocument();
  expect(screen.getByText("The two passwords are not the same")).toBeInTheDocument();

  await fill(screen.getByLabelText("Choose a password"), "a-long-enough-password");
  await fill(screen.getByLabelText("Type it again"), "a-long-enough-password");
  await userEvent.click(screen.getByRole("button", { name: "Create my account" }));
  await vi.waitFor(() => expect(routerPush).toHaveBeenCalledWith("/"));
  const accepted = calls.find((call) => call.method === "POST");
  expect(accepted?.body).toEqual({ password: "a-long-enough-password" });
});

test("a used or expired link says so and offers sign in", async () => {
  mockApi({
    "GET /auth/invitations/old": failure(
      404,
      "INVITATION_INVALID",
      "This invitation link does not work. It may have expired, been used or been withdrawn.",
    ),
  });
  show(<AcceptInvitation token="old" />);
  expect(await screen.findByRole("heading", { name: "This link does not work" })).toBeVisible();
  expect(screen.getByRole("alert")).toHaveTextContent("expired, been used or been withdrawn");
  expect(screen.getByRole("link", { name: "Go to sign in" })).toHaveAttribute("href", "/login");
});

// --- Self-registration ------------------------------------------------------------------------

test("the sign-in page offers registration only while it is on", async () => {
  mockApi({ "GET /auth/registration": { enabled: false } });
  const { unmount } = show(<RegisterLink />);
  await vi.waitFor(() => expect(screen.queryByRole("status")).not.toBeInTheDocument());
  expect(screen.queryByRole("link", { name: "Create an account" })).not.toBeInTheDocument();
  unmount();

  mockApi({ "GET /auth/registration": { enabled: true } });
  show(<RegisterLink />);
  expect(await screen.findByRole("link", { name: "Create an account" })).toHaveAttribute(
    "href",
    "/register",
  );
});

test("registration explains when it is switched off", async () => {
  mockApi({ "GET /auth/registration": { enabled: false } });
  show(<RegisterForm />);
  expect(await screen.findByRole("heading", { name: "Ask for an invitation" })).toBeVisible();
  expect(screen.queryByLabelText("Choose a password")).not.toBeInTheDocument();
});

test("registration creates a junior account and signs in", async () => {
  const calls = mockApi({
    "GET /auth/registration": { enabled: true },
    "POST /auth/register": () => ({
      status: 201,
      body: { ...junior, onboarding_completed: false },
    }),
  });
  show(<RegisterForm />);
  await fill(await screen.findByLabelText("Your name"), "Visitor");
  await fill(screen.getByLabelText("Work email"), "visitor@example.com");
  await fill(screen.getByLabelText("Choose a password"), "a-long-enough-password");
  await fill(screen.getByLabelText("Type it again"), "a-long-enough-password");
  await userEvent.click(screen.getByRole("button", { name: "Create my account" }));
  await vi.waitFor(() => expect(routerPush).toHaveBeenCalledWith("/"));
  const sent = calls.find((call) => call.method === "POST");
  expect(sent?.body).toEqual({
    name: "Visitor",
    email: "visitor@example.com",
    password: "a-long-enough-password",
  });
});
