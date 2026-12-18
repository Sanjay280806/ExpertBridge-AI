import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import { AppShell } from "@/components/app-shell";
import { ProfileView } from "@/features/profile/profile-view";
import type { Me } from "@/types/api";

import { failure, junior, mockApi, show } from "./helpers";

// The profile (slice 5.2): permitted fields only, the new name everywhere, and a picture.

const ALWAYS = { "GET /skills": [] };

function profile(user: Me = junior, routes: Record<string, unknown> = {}) {
  const calls = mockApi({ ...ALWAYS, ...routes });
  return { calls, ...show(<ProfileView />, user) };
}

test("role, department and team are shown but cannot be edited", async () => {
  profile();
  const managed = await screen.findByRole("region", { name: "Set by an administrator" });
  expect(within(managed).getByText("Engineering")).toBeInTheDocument();
  expect(within(managed).getByText("Payments")).toBeInTheDocument();
  expect(within(managed).queryByRole("textbox")).not.toBeInTheDocument();
  expect(screen.queryByLabelText(/role/i)).not.toBeInTheDocument();
});

test("only the changed fields are sent, and the new name shows at once", async () => {
  const saved: Me = { ...junior, name: "Arun K. Kumar", onboarding_date: "2026-09-01" };
  const calls = mockApi({
    ...ALWAYS,
    "GET /ai/status": { mode: "simulated" },
    "PATCH /users/me": saved,
  });
  show(
    <AppShell>
      <ProfileView />
    </AppShell>,
    junior,
  );
  const account = await screen.findByRole("link", { name: /Arun Kumar/ });
  expect(account).toHaveAttribute("href", "/profile");

  const name = await screen.findByLabelText("Name");
  await userEvent.clear(name);
  await userEvent.type(name, "Arun K. Kumar");
  await userEvent.type(screen.getByLabelText("Start date"), "2026-09-01");
  await userEvent.click(screen.getByRole("button", { name: "Save changes" }));

  const patch = calls.find((call) => call.method === "PATCH");
  expect(patch?.body).toEqual({ name: "Arun K. Kumar", onboarding_date: "2026-09-01" });
  // The side bar shows the new name without reloading.
  expect(await screen.findByRole("link", { name: /Arun K\. Kumar/ })).toHaveAttribute(
    "href",
    "/profile",
  );
});

test("a demo account cannot change its email", async () => {
  profile();
  expect(await screen.findByLabelText("Work email")).toHaveAttribute("readonly");
  expect(screen.getByText(/Demo accounts keep their email/)).toBeInTheDocument();
});

test("a new email asks for the current password, and server problems show at the field", async () => {
  const real: Me = { ...junior, email: "arun@example.org", is_demo: false };
  const { calls } = profile(real, {
    "PATCH /users/me": failure(409, "EMAIL_TAKEN", "Another account already uses this email."),
  });

  const email = await screen.findByLabelText("Work email");
  await userEvent.clear(email);
  await userEvent.type(email, "taken@example.org");
  await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
  expect(await screen.findByText("Enter your current password to change your email")).toBeVisible();
  expect(calls.some((call) => call.method === "PATCH")).toBe(false);

  await userEvent.type(screen.getByLabelText("Current password"), "secret-password");
  await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
  expect(calls.find((call) => call.method === "PATCH")?.body).toEqual({
    email: "taken@example.org",
    current_password: "secret-password",
  });
  expect(await screen.findByText("Another account already uses this email.")).toBeVisible();
});

test("a field the server refuses gets the message beside it", async () => {
  profile(junior, {
    "PATCH /users/me": () => ({
      status: 422,
      body: {
        error: {
          code: "VALIDATION_ERROR",
          message: "Please check the submitted information.",
          details: [
            {
              field: "onboarding_date",
              message: "Choose a date from 1990 up to one year from today.",
            },
          ],
        },
      },
    }),
  });
  await userEvent.type(await screen.findByLabelText("Start date"), "1985-01-01");
  await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
  expect(
    await screen.findByText("Choose a date from 1990 up to one year from today."),
  ).toBeVisible();
});

test("a picture is uploaded, shown, and can be removed; a large one is refused here", async () => {
  const withPicture: Me = { ...junior, avatar_url: "/api/v1/users/me/avatar?v=abc" };
  const { calls, container } = profile(junior, {
    "PUT /users/me/avatar": withPicture,
    "DELETE /users/me/avatar": junior,
  });
  const input = container.querySelector<HTMLInputElement>('input[type="file"]')!;

  await userEvent.upload(
    input,
    new File([new Uint8Array(2_000_000)], "big.jpg", { type: "image/jpeg" }),
  );
  expect(await screen.findByRole("alert")).toHaveTextContent("larger than 1 MB");
  expect(calls.some((call) => call.method === "PUT")).toBe(false);

  await userEvent.upload(input, new File(["png"], "me.png", { type: "image/png" }));
  expect(await screen.findByRole("button", { name: "Remove picture" })).toBeInTheDocument();
  expect(container.querySelector("img")).toHaveAttribute("src", withPicture.avatar_url);
  expect(calls.find((call) => call.method === "PUT")?.body).toBeInstanceOf(FormData);

  await userEvent.click(screen.getByRole("button", { name: "Remove picture" }));
  expect(await screen.findByRole("button", { name: "Add a picture" })).toBeInTheDocument();
});
