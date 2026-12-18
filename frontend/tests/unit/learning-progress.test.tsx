import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import { ModuleView } from "@/features/learning/module-view";
import { ProgressView } from "@/features/learning/progress-view";
import { ModulesAdminView } from "@/features/learning-admin/modules-admin-view";
import { MenteeList, SharedProgressView } from "@/features/learning-progress/mentee-views";
import type {
  ConfidenceCheck,
  LearningModuleDetail,
  LearningProgress,
  Mentee,
  Me,
  SharedProgress,
  Sharing,
} from "@/types/api";

import { type Call, failure, junior, mentor, mockApi, show } from "./helpers";

// Progress over time, sharing it with a mentor, and confidence checks (slice 5.7).

const meera = { id: "mentor-1", name: "Meera Iyer", job_title: "Senior engineer" };
const arun = {
  id: "junior-1",
  name: "Arun Kumar",
  job_title: "Junior developer",
  team: "Payments",
};

const progress: LearningProgress = {
  skills: [],
  modules: [],
  completed_modules: 0,
  in_progress_modules: 1,
  completed_lessons: 1,
  attempts: [],
};

const history = [
  {
    at: "2026-12-18T10:00:00Z",
    kind: "lesson" as const,
    text: "Finished the lesson Branches in Git basics",
    module_id: "module-1",
  },
  {
    at: "2026-12-18T09:00:00Z",
    kind: "enrolled" as const,
    text: "Enrolled in Git basics",
    module_id: "module-1",
  },
];

test("a junior shares their progress with their mentor and can stop again", async () => {
  let sharing: Sharing = { mentor: meera, shared: false, shared_since: null };
  const calls = mockApi({
    "GET /learning/progress/me": progress,
    "GET /users/me/skill-history": [],
    "GET /learning/progress/me/history": history,
    "GET /learning/sharing": () => ({ body: sharing }),
    "PUT /learning/sharing": (call: Call) => {
      const shared = (call.body as { shared: boolean }).shared;
      sharing = { mentor: meera, shared, shared_since: shared ? "2026-12-18T11:00:00Z" : null };
      return { body: sharing };
    },
  });
  show(<ProgressView />, junior);

  const box = await screen.findByRole("checkbox", { name: "Let Meera Iyer see my progress" });
  expect(box).not.toBeChecked();
  expect(screen.getByText(/Off: only you see this page/)).toBeInTheDocument();
  expect(await screen.findByText("Finished the lesson Branches in Git basics")).toBeInTheDocument();

  await userEvent.click(box);
  expect(await screen.findByText(/Shared since/)).toBeInTheDocument();
  expect(box).toBeChecked();
  expect(screen.getByText(/never your confidence answers/)).toBeInTheDocument();

  await userEvent.click(box);
  expect(await screen.findByText(/Off: only you see this page/)).toBeInTheDocument();
  expect(calls.filter((c) => c.method === "PUT").map((c) => c.body)).toEqual([
    { shared: true },
    { shared: false },
  ]);
});

test("without a mentor there is nothing to tick", async () => {
  mockApi({ "GET /learning/progress/me": progress, "GET /users/me/skill-history": [] });
  show(<ProgressView />, junior);

  expect(await screen.findByText(/You do not have a mentor yet/)).toBeInTheDocument();
  expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
  expect(screen.getByText("Nothing yet")).toBeInTheDocument();
});

test("a mentor can open only the progress that is shared with them", async () => {
  const mentees: Mentee[] = [
    { learner: arun, shared: true, shared_since: "2026-12-18T11:00:00Z" },
    {
      learner: { ...arun, id: "junior-4", name: "Nora Patel" },
      shared: false,
      shared_since: null,
    },
  ];
  mockApi({ "GET /learning/mentees": mentees });
  show(<MenteeList />, mentor);

  const link = await screen.findByRole("link", { name: "View progress of Arun Kumar" });
  expect(link).toHaveAttribute("href", "/assign-learning/people/junior-1");
  expect(screen.getByText("Not shared with you")).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: /Nora Patel/ })).not.toBeInTheDocument();
});

test("a mentor sees the shared progress and its timeline", async () => {
  const shared: SharedProgress = {
    learner: arun,
    shared_since: "2026-12-18T11:00:00Z",
    progress,
    history,
  };
  mockApi({ "GET /learning/progress/junior-1": shared });
  show(<SharedProgressView userId="junior-1" />, mentor);

  expect(await screen.findByRole("heading", { name: "Arun Kumar's progress" })).toBeInTheDocument();
  expect(screen.getByText("Modules in progress").nextElementSibling).toHaveTextContent("1");
  expect(screen.getByText("Enrolled in Git basics")).toBeInTheDocument();
  expect(screen.queryByText(/confident/i)).not.toBeInTheDocument();
});

test("progress that is not shared, or no longer, says so", async () => {
  mockApi({
    "GET /learning/progress/junior-2": failure(404, "NOT_FOUND", "Not found"),
  });
  show(<SharedProgressView userId="junior-2" />, mentor);

  expect(await screen.findByRole("heading", { name: "Progress not shared" })).toBeInTheDocument();
});

const enrolled: LearningModuleDetail = {
  id: "module-1",
  title: "Git basics",
  description: "Commits and branches.",
  skill_id: "skill-git",
  skill_name: "Git",
  difficulty: "beginner",
  estimated_minutes: 30,
  lesson_count: 1,
  question_count: 0,
  enrollment: {
    status: "enrolled",
    enrolled_at: "2026-12-18T09:00:00Z",
    completed_at: null,
    completed_lessons: 0,
  },
  lessons: [],
  questions: [],
  attempts: [],
  pass_percent: 70,
};

test("confidence questions are hidden while the organisation has them off", async () => {
  mockApi({ "GET /learning/modules/module-1": enrolled });
  show(<ModuleView id="module-1" />, junior);

  expect(await screen.findByRole("heading", { name: "Git basics" })).toBeInTheDocument();
  expect(screen.queryByText("How confident do you feel?")).not.toBeInTheDocument();
});

test("once switched on, a learner answers before and only later after", async () => {
  let answers: ConfidenceCheck[] = [];
  const calls = mockApi({
    "GET /learning/modules/module-1": enrolled,
    "GET /learning/settings": { confidence_checks: true },
    "GET /confidence-checks/me": () => ({ body: answers }),
    "POST /confidence-checks": (call: Call) => {
      const made = {
        ...(call.body as ConfidenceCheck),
        id: "check-1",
        subject_title: "Git basics",
        created_at: "2026-12-18T09:05:00Z",
      };
      answers = [made];
      return { status: 201, body: made };
    },
  });
  show(<ModuleView id="module-1" />, junior);

  expect(await screen.findByText("How confident do you feel?")).toBeInTheDocument();
  expect(screen.getByText(/never shared with your mentor/)).toBeInTheDocument();
  // Not finished yet: only the question before.
  expect(screen.queryByText(/Now that you finished/)).not.toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: "Save answer" }));
  expect(screen.getByText("Choose how confident you feel")).toBeInTheDocument();

  await userEvent.click(screen.getByRole("radio", { name: "A little confident" }));
  await userEvent.click(screen.getByRole("button", { name: "Save answer" }));
  expect(await screen.findByText("A little confident (2)")).toBeInTheDocument();
  expect(calls.find((c) => c.method === "POST")?.body).toEqual({
    subject_type: "module",
    subject_id: "module-1",
    stage: "before",
    rating: 2,
  });
});

const admin: Me = {
  ...junior,
  id: "admin-1",
  name: "Priya Raman",
  roles: ["admin"],
  permissions: ["learning.manage", "learning.assign"],
};

test("an administrator switches the confidence checks on", async () => {
  let on = false;
  const calls = mockApi({
    "GET /learning/manage/modules": [],
    "GET /skills": [],
    "GET /learning/settings": () => ({ body: { confidence_checks: on } }),
    "PUT /learning/settings": (call: Call) => {
      on = (call.body as { confidence_checks: boolean }).confidence_checks;
      return { body: { confidence_checks: on } };
    },
  });
  show(<ModulesAdminView />, admin);

  const box = await screen.findByRole("checkbox", { name: "Ask learners about their confidence" });
  expect(box).not.toBeChecked();
  await userEvent.click(box);
  await waitFor(() => expect(box).toBeChecked());
  expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ confidence_checks: true });
});
