import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";

import { AssignView } from "@/features/learning-assign/assign-view";
import type { GivenAssignment, Learner, LearningModule } from "@/types/api";

import { failure, mentor, mockApi, show } from "./helpers";

// Assign learning (slice 5.6): a mentor recommends or assigns modules to juniors they mentor.

const arun: Learner = {
  id: "user-arun",
  name: "Arun Kumar",
  job_title: "Graduate Developer",
  team: "Payments",
};

const sql: LearningModule = {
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
};

const sent: GivenAssignment = {
  id: "assignment-1",
  learner: arun,
  module_id: sql.id,
  module_title: sql.title,
  skill_name: "SQL",
  difficulty: "beginner",
  kind: "recommended",
  note: "For the reporting tasks.",
  due_date: null,
  assigned_by: "Meera Iyer",
  created_at: "2026-12-18T09:00:00Z",
};

test("a mentor recommends a module with a reason, and it is listed as sent", async () => {
  let given: GivenAssignment[] = [];
  const calls = mockApi({
    "GET /learning/learners": [arun],
    "GET /learning/modules": [sql],
    "GET /learning/assignments": () => ({ body: given }),
    "POST /learning/assignments": () => {
      given = [sent];
      return { status: 201, body: sent };
    },
  });
  show(<AssignView />, mentor);

  expect(await screen.findByText("Nothing sent yet")).toBeInTheDocument();
  await userEvent.click(await screen.findByRole("button", { name: "Recommend module" }));
  expect(screen.getByLabelText("Person")).toHaveAttribute("aria-invalid", "true");
  expect(calls.some((call) => call.method === "POST")).toBe(false);

  await userEvent.selectOptions(screen.getByLabelText("Person"), "user-arun");
  await userEvent.selectOptions(screen.getByLabelText("Module"), "module-sql");
  await userEvent.type(screen.getByLabelText("Why (optional)"), "For the reporting tasks.");
  await userEvent.click(screen.getByRole("button", { name: "Recommend module" }));

  await vi.waitFor(() =>
    expect(calls.find((call) => call.method === "POST")?.body).toEqual({
      user_id: "user-arun",
      module_id: "module-sql",
      kind: "recommended",
      note: "For the reporting tasks.",
      due_date: null,
    }),
  );
  const list = await screen.findByRole("region", { name: /Sent and still open/ });
  expect(await within(list).findByText("SQL fundamentals")).toBeInTheDocument();
  expect(within(list).getByText(/For Arun Kumar/)).toBeInTheDocument();
});

test("assigning offers a due date, and a refusal from the server is shown", async () => {
  const calls = mockApi({
    "GET /learning/learners": [arun],
    "GET /learning/modules": [sql],
    "GET /learning/assignments": [],
    "POST /learning/assignments": failure(
      409,
      "ALREADY_ASSIGNED",
      "Arun Kumar already has SQL fundamentals from you or someone else.",
    ),
  });
  show(<AssignView />, mentor);

  await userEvent.click(await screen.findByRole("radio", { name: /Assign/ }));
  await userEvent.selectOptions(screen.getByLabelText("Person"), "user-arun");
  await userEvent.selectOptions(screen.getByLabelText("Module"), "module-sql");
  await userEvent.type(screen.getByLabelText("Due date (optional)"), "2027-01-31");
  await userEvent.click(screen.getByRole("button", { name: "Assign module" }));

  expect(await screen.findByRole("alert")).toHaveTextContent(/already has SQL fundamentals/);
  expect(calls.find((call) => call.method === "POST")?.body).toMatchObject({
    kind: "assigned",
    due_date: "2027-01-31",
  });
});

test("a mentor without juniors is told why there is nobody to choose", async () => {
  mockApi({
    "GET /learning/learners": [],
    "GET /learning/modules": [sql],
    "GET /learning/assignments": [],
  });
  show(<AssignView />, mentor);
  expect(await screen.findByText("Nobody to send learning to yet")).toBeInTheDocument();
});

test("a sent module can be withdrawn", async () => {
  let given = [sent];
  const calls = mockApi({
    "GET /learning/learners": [arun],
    "GET /learning/modules": [sql],
    "GET /learning/assignments": () => ({ body: given }),
    "DELETE /learning/assignments/assignment-1": () => {
      given = [];
      return { status: 204, body: null };
    },
  });
  show(<AssignView />, mentor);
  await userEvent.click(
    await screen.findByRole("button", { name: "Withdraw SQL fundamentals for Arun Kumar" }),
  );
  expect(await screen.findByText("Nothing sent yet")).toBeInTheDocument();
  expect(calls.some((call) => call.method === "DELETE")).toBe(true);
});
