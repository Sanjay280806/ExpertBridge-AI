import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import { LoginForm } from "@/features/auth/login-form";
import { ForgotPasswordForm, ResetPasswordForm } from "@/features/auth/password-reset";
import { notificationHref } from "@/features/notifications/notification-list";
import { PeopleAdminView } from "@/features/people-admin/people-admin-view";
import type { AdminUser, AppNotification, Me } from "@/types/api";

import { failure, fill, junior, mockApi, show } from "./helpers";

const ANSWER =
  "If this email belongs to an active account, an administrator has been told. They will confirm it is you and give you a link to choose a new password.";

test("the sign-in page links to the forgot password page", () => {
  mockApi({});
  show(<LoginForm />);
  expect(screen.getByRole("link", { name: "Forgot your password?" })).toHaveAttribute(
    "href",
    "/forgot-password",
  );
});

test("asking for a new password shows the same answer for any email", async () => {
  const calls = mockApi({
    "POST /auth/forgot-password": () => ({ status: 202, body: { message: ANSWER } }),
  });
  show(<ForgotPasswordForm />);
  await userEvent.click(screen.getByRole("button", { name: "Ask for a new password" }));
  expect(await screen.findByText("Enter your work email address")).toBeInTheDocument();
  expect(calls).toHaveLength(0);

  await fill(screen.getByLabelText("Work email"), "ravi@example.com");
  await userEvent.click(screen.getByRole("button", { name: "Ask for a new password" }));
  expect(await screen.findByRole("status")).toHaveTextContent(ANSWER);
  expect(calls[0].body).toEqual({ email: "ravi@example.com" });
});

test("a reset link lets the person choose a new password, then sign in", async () => {
  const calls = mockApi({
    "GET /auth/password-resets/abc": {
      name: "Ravi Menon",
      email: "ravi@example.com",
      expires_at: "2026-12-20T10:00:00Z",
    },
    "POST /auth/password-resets/abc": () => ({ status: 204, body: null }),
  });
  show(<ResetPasswordForm token="abc" />);
  expect(await screen.findByText("ravi@example.com")).toBeInTheDocument();

  await fill(screen.getByLabelText("Choose a password"), "short");
  await fill(screen.getByLabelText("Type it again"), "other");
  await userEvent.click(screen.getByRole("button", { name: "Save new password" }));
  expect(await screen.findByText("Use at least 12 characters")).toBeInTheDocument();
  expect(screen.getByText("The two passwords are not the same")).toBeInTheDocument();

  await fill(screen.getByLabelText("Choose a password"), "a-new-long-password");
  await fill(screen.getByLabelText("Type it again"), "a-new-long-password");
  await userEvent.click(screen.getByRole("button", { name: "Save new password" }));
  expect(await screen.findByRole("status")).toHaveTextContent("signed out everywhere");
  expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/login");
  expect(calls.find((call) => call.method === "POST")?.body).toEqual({
    password: "a-new-long-password",
  });
});

test("a used or expired reset link says so", async () => {
  mockApi({
    "GET /auth/password-resets/old": failure(
      404,
      "RESET_LINK_INVALID",
      "This reset link does not work. It may have expired or been used already.",
    ),
  });
  show(<ResetPasswordForm token="old" />);
  expect(await screen.findByRole("heading", { name: "This link does not work" })).toBeVisible();
  expect(screen.getByRole("link", { name: "Ask for a new link" })).toHaveAttribute(
    "href",
    "/forgot-password",
  );
});

test("reset notifications open the right page", () => {
  const base = { id: "n1", title: "", body: "", read_at: null, created_at: "" };
  const requested = {
    ...base,
    type: "password_reset_requested",
    target_type: "user",
    target_id: "user-1",
  } satisfies AppNotification;
  expect(notificationHref(requested)).toBe("/admin/users");
  expect(notificationHref({ ...requested, type: "password_changed" })).toBe("/profile");
});

// --- The administrator's action ---------------------------------------------------------------

const admin: Me = {
  ...junior,
  id: "admin-1",
  roles: ["admin"],
  permissions: ["assistant.use", "tickets.create", "users.manage"],
};

const person = (fields: Partial<AdminUser>): AdminUser => ({
  id: "user-1",
  name: "Ravi Menon",
  email: "ravi@example.com",
  job_title: null,
  experience_level: null,
  roles: ["junior"],
  team: null,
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

function routes(extra: Record<string, unknown> = {}) {
  return mockApi({
    "GET /admin/users": {
      items: [
        person({}),
        person({ id: "demo", name: "Lena Fischer", email: "lena@demo.example", is_demo: true }),
        person({ id: "gone", name: "Sam Carter", email: "sam@example.com", is_active: false }),
      ],
      total: 3,
    },
    "GET /admin/users/options": { roles: [], teams: [] },
    "GET /admin/invitations": [],
    "GET /admin/registration": { enabled: false },
    ...extra,
  });
}

test("a reset link is offered only for active people without a demo account", async () => {
  routes();
  show(<PeopleAdminView />, admin);
  await screen.findByText("ravi@example.com");
  const label = (name: string) => `Reset the password of ${name}`;
  expect(screen.getByRole("button", { name: label("Ravi Menon") })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: label("Lena Fischer") })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: label("Sam Carter") })).not.toBeInTheDocument();
});

test("an administrator confirms, then sees the reset link once", async () => {
  const calls = routes({
    "POST /admin/users/user-1/reset-link": () => ({
      status: 201,
      body: { link: "/reset-password/secret", expires_at: "2026-12-20T10:00:00Z" },
    }),
  });
  show(<PeopleAdminView />, admin);
  await screen.findByText("ravi@example.com");
  await userEvent.click(screen.getByRole("button", { name: "Reset the password of Ravi Menon" }));
  const dialog = await screen.findByRole("dialog");
  expect(dialog).toHaveTextContent("make sure the request really comes from Ravi Menon");
  expect(calls.some((call) => call.method === "POST")).toBe(false);
  await userEvent.click(within(dialog).getByRole("button", { name: "Create reset link" }));
  expect(await within(dialog).findByLabelText("Link")).toHaveValue(
    `${window.location.origin}/reset-password/secret`,
  );
  expect(dialog).toHaveTextContent("shown only once");
});
