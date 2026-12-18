import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";

import { HomeView } from "@/features/dashboard/home-view";
import { LearningView } from "@/features/learning/learning-view";
import { AttemptView } from "@/features/learning/attempt-view";
import { ModuleView } from "@/features/learning/module-view";
import { ProgressView } from "@/features/learning/progress-view";
import type {
  Dashboard,
  LearningModule,
  LearningModuleDetail,
  LearningProgress,
  MyAssignment,
  QuizResult,
  QuizReview,
  Recommendation,
  Skill,
} from "@/types/api";

import { type Call, failure, junior, mockApi, show } from "./helpers";

// Learning (slice 5.1): rate a skill, see why a module is recommended, learn, and see progress.

const git: Skill = {
  id: "skill-git",
  name: "Git",
  description: "Branches and commits.",
  category: "Git and version control",
  target_level: 3,
  self_assessed_level: null,
  assessed_level: null,
  current_level: null,
  is_learning_goal: false,
};

const basics: LearningModule = {
  id: "module-1",
  title: "Git basics",
  description: "Commits, branches, conflicts and pull requests.",
  skill_id: git.id,
  skill_name: "Git",
  difficulty: "beginner",
  estimated_minutes: 30,
  lesson_count: 2,
  question_count: 2,
  enrollment: null,
};

const recommendation: Recommendation = {
  module: basics,
  skill_id: git.id,
  skill_name: "Git",
  reasons: ["You rated Git as Beginner (2).", "The target is Working knowledge (3)."],
};

const detail: LearningModuleDetail = {
  ...basics,
  lessons: [
    {
      id: "lesson-1",
      title: "Branches",
      content_markdown: "A **branch** is a name.",
      sort_order: 0,
      completed: false,
    },
    {
      id: "lesson-2",
      title: "Conflicts",
      content_markdown: "Markers show a conflict.",
      sort_order: 1,
      completed: false,
    },
  ],
  questions: [
    { id: "q-1", question: "Which command shows changes?", options: ["git log", "git status"] },
    { id: "q-2", question: "Why use a branch?", options: ["Speed", "Stability"] },
  ],
  attempts: [],
  pass_percent: 70,
};

const enrolled: LearningModuleDetail = {
  ...detail,
  enrollment: {
    status: "enrolled",
    enrolled_at: "2026-12-10T09:00:00Z",
    completed_at: null,
    completed_lessons: 0,
  },
};

test("rating a skill saves it and asks for the recommendations again", async () => {
  let recommendations: Recommendation[] = [];
  const calls = mockApi({
    "GET /skills": [git],
    "GET /learning/modules": [basics],
    "GET /learning/recommendations/me": () => ({ body: recommendations }),
    "PUT /users/me/skills/skill-git": () => {
      recommendations = [recommendation];
      return { body: { ...git, self_assessed_level: 2, current_level: 2 } };
    },
  });
  show(<LearningView />, junior);

  expect(await screen.findByText("No recommendations yet")).toBeInTheDocument();
  expect(screen.getByText(/never used for employment decisions/)).toBeInTheDocument();
  await userEvent.selectOptions(await screen.findByLabelText("Git"), "2");

  expect(calls.find((call) => call.method === "PUT")?.body).toEqual({ level: 2 });
  const found = await screen.findByRole("region", { name: "Recommended for you" });
  expect(await within(found).findByRole("link", { name: "Git basics" })).toHaveAttribute(
    "href",
    "/learning/modules/module-1",
  );
  expect(
    within(found).getByText(/You rated Git as Beginner \(2\)\. The target is/),
  ).toBeInTheDocument();
});

test("a module can be read before enrolling, but lessons and the quiz need an enrolment", async () => {
  let current = detail;
  const calls = mockApi({
    "GET /learning/modules/module-1": () => ({ body: current }),
    "POST /learning/modules/module-1/enroll": () => {
      current = enrolled;
      return { body: enrolled };
    },
  });
  show(<ModuleView id="module-1" />, junior);

  expect(await screen.findByRole("heading", { name: "1. Branches" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /as done/ })).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Submit answers" })).toBeDisabled();

  await userEvent.click(screen.getByRole("button", { name: "Enrol" }));
  expect(
    await screen.findByRole("button", { name: "Mark “Branches” as done" }),
  ).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Submit answers" })).toBeEnabled();
  expect(calls.some((call) => call.path === "/learning/modules/module-1/enroll")).toBe(true);
});

test("the quiz sends the chosen options and shows the result with explanations", async () => {
  const result: QuizResult = {
    attempt: {
      id: "attempt-1",
      module_id: basics.id,
      module_title: basics.title,
      number: 1,
      score: 1,
      total_questions: 2,
      percent: 50,
      passed: false,
      attempted_at: "2026-12-10T09:30:00Z",
      can_review: true,
    },
    results: [
      {
        question_id: "q-1",
        question: "Which command shows changes?",
        options: ["git log", "git status"],
        chosen: 1,
        correct_option: 1,
        correct: true,
        explanation: "git status lists changed files.",
      },
      {
        question_id: "q-2",
        question: "Why use a branch?",
        options: ["Speed", "Stability"],
        chosen: null,
        correct_option: 1,
        correct: false,
        explanation: "A branch keeps main stable.",
      },
    ],
    module: enrolled,
    skill: git,
  };
  const calls = mockApi({
    "GET /learning/modules/module-1": enrolled,
    "POST /learning/modules/module-1/quiz-attempts": result,
  });
  show(<ModuleView id="module-1" />, junior);

  await userEvent.click(await screen.findByRole("radio", { name: "git status" }));
  expect(screen.getByText(/1 not answered yet/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Submit answers" }));

  expect(calls.find((call) => call.method === "POST")?.body).toEqual({ answers: { "q-1": 1 } });
  expect(await screen.findByText(/Attempt 1\. Not passed yet: 1 of 2 \(50%\)/)).toBeInTheDocument();
  expect(screen.getByText("git status (your answer, correct)")).toBeInTheDocument();
  expect(screen.getByText("You did not answer this question.")).toBeInTheDocument();
  expect(screen.getByText("Stability (correct answer)")).toBeInTheDocument();
  expect(screen.getByText("A branch keeps main stable.")).toBeInTheDocument();
});

test("the progress page shows counts, levels and attempts", async () => {
  const progress: LearningProgress = {
    skills: [{ ...git, self_assessed_level: 1, assessed_level: 3, current_level: 3 }],
    modules: [{ ...basics, enrollment: { ...enrolled.enrollment!, status: "completed" } }],
    completed_modules: 1,
    in_progress_modules: 0,
    completed_lessons: 2,
    attempts: [
      {
        id: "attempt-2",
        module_id: basics.id,
        module_title: basics.title,
        number: 2,
        score: 2,
        total_questions: 2,
        percent: 100,
        passed: true,
        attempted_at: "2026-12-10T10:00:00Z",
        can_review: true,
      },
    ],
  };
  mockApi({ "GET /learning/progress/me": progress });
  show(<ProgressView />, junior);

  const completed = await screen.findByText("Modules completed");
  expect(completed.nextElementSibling).toHaveTextContent("1");
  expect(screen.getByText("Working knowledge (3) · target 3")).toBeInTheDocument();
  expect(screen.getByText(/2 of 2 \(100%\)/)).toBeInTheDocument();
  expect(screen.getByText("Passed")).toBeInTheDocument();
  expect(screen.getByText("Attempt 2")).toBeInTheDocument();
  expect(
    screen.getByRole("link", { name: "See answers of attempt 2 at Git basics" }),
  ).toHaveAttribute("href", "/learning/attempts/attempt-2");
});

test("the home page shows the recommended learning with its reason", async () => {
  const dashboard: Dashboard = {
    employee: {
      recent_conversations: [],
      open_tickets: { items: [], total: 0 },
      recent_mentor_feedback: [],
      learning_recommendations: [recommendation],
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
  mockApi({ "GET /dashboard": dashboard });
  show(<HomeView />, junior);

  const found = await screen.findByRole("region", { name: /^Recommended learning/ });
  expect(within(found).getByRole("link", { name: "Git basics" })).toBeInTheDocument();
  expect(within(found).getByText(/You rated Git as Beginner/)).toBeInTheDocument();
});

// --- Catalogue search and filters (slice 5.4) ---------------------------------------------------

test("the catalogue asks the server with the search and filters, and can show all again", async () => {
  const calls = mockApi({
    "GET /skills": [git],
    "GET /learning/recommendations/me": [],
    "GET /learning/modules": ({ path }: Call) => ({ body: path.includes("?") ? [] : [basics] }),
  });
  show(<LearningView />, junior);
  const catalogue = await screen.findByRole("region", { name: "All modules" });
  expect(await within(catalogue).findByRole("link", { name: /^Git basics/ })).toBeInTheDocument();

  await userEvent.type(within(catalogue).getByLabelText("Search modules"), "docker");
  await userEvent.selectOptions(within(catalogue).getByLabelText("Level"), "advanced");

  // The search waits for a pause in typing; the result is what the server says.
  await vi.waitFor(() =>
    expect(calls.at(-1)?.path).toBe("/learning/modules?search=docker&difficulty=advanced"),
  );
  expect(await within(catalogue).findByText("No modules match")).toBeInTheDocument();

  await userEvent.click(within(catalogue).getByRole("button", { name: "Show all modules" }));
  expect(await within(catalogue).findByRole("link", { name: /^Git basics/ })).toBeInTheDocument();
  expect(within(catalogue).getByLabelText("Search modules")).toHaveValue("");
});

// --- Reviewing past attempts (slice 5.5) --------------------------------------------------------

const review: QuizReview = {
  attempt: {
    id: "attempt-1",
    module_id: basics.id,
    module_title: basics.title,
    number: 1,
    score: 0,
    total_questions: 1,
    percent: 0,
    passed: false,
    attempted_at: "2026-12-10T09:30:00Z",
    can_review: true,
  },
  results: [
    {
      question_id: "q-1",
      question: "Which command shows changes?",
      options: ["git log", "git status"],
      chosen: 0,
      correct_option: 1,
      correct: false,
      explanation: "git status lists changed files.",
    },
  ],
};

test("a past attempt shows the answers as they were, with a way back to the quiz", async () => {
  mockApi({ "GET /learning/quiz-attempts/attempt-1": review });
  show(<AttemptView id="attempt-1" />, junior);

  expect(
    await screen.findByRole("heading", { level: 1, name: "Attempt 1: Git basics" }),
  ).toBeInTheDocument();
  expect(screen.getByText(/Not passed with 0 of 1 \(0%\)/)).toBeInTheDocument();
  expect(screen.getByLabelText("Wrong")).toBeInTheDocument();
  expect(screen.getByText("git log (your answer)")).toBeInTheDocument();
  expect(screen.getByText("git status (correct answer)")).toBeInTheDocument();
  expect(screen.getByText("git status lists changed files.")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Take the quiz again" })).toHaveAttribute(
    "href",
    "/learning/modules/module-1",
  );
});

test("an attempt without kept answers says so, and someone else's is not found", async () => {
  mockApi({
    "GET /learning/quiz-attempts/attempt-1": {
      ...review,
      attempt: { ...review.attempt, can_review: false },
      results: null,
    },
    "GET /learning/quiz-attempts/other": failure(404, "NOT_FOUND", "Not found."),
  });
  const { unmount } = show(<AttemptView id="attempt-1" />, junior);
  expect(await screen.findByText("The answers of this attempt were not kept")).toBeInTheDocument();
  unmount();

  show(<AttemptView id="other" />, junior);
  expect(await screen.findByRole("heading", { name: "Attempt not found" })).toBeInTheDocument();
  expect(screen.getByText("You can only see your own quiz attempts.")).toBeInTheDocument();
});

test("an attempt list numbers attempts and marks those without kept answers", async () => {
  mockApi({
    "GET /learning/modules/module-1": {
      ...enrolled,
      attempts: [
        { ...review.attempt, id: "attempt-2", number: 2, score: 1, percent: 100, passed: true },
        { ...review.attempt, can_review: false },
      ],
    },
  });
  show(<ModuleView id="module-1" />, junior);

  expect(await screen.findByText(/Best score 100%/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "See answers of attempt 2" })).toHaveAttribute(
    "href",
    "/learning/attempts/attempt-2",
  );
  expect(screen.getByText("Attempt 1")).toBeInTheDocument();
  expect(screen.getByText("Answers not kept")).toBeInTheDocument();
});

// --- Goals, interests, history and mentors (slice 5.6) ------------------------------------------

test("ticking a skill to develop saves it and asks for the recommendations again", async () => {
  let goal = false;
  const calls = mockApi({
    "GET /skills": () => ({ body: [{ ...git, is_learning_goal: goal }] }),
    "GET /learning/modules": [basics],
    "GET /learning/recommendations/me": () => ({
      body: goal ? [{ ...recommendation, reasons: ["You chose Git as a skill to develop."] }] : [],
    }),
    "PUT /users/me/skills/skill-git/goal": () => {
      goal = true;
      return { body: { ...git, is_learning_goal: true } };
    },
  });
  show(<LearningView />, junior);

  await userEvent.click(await screen.findByRole("checkbox", { name: "I want to develop Git" }));
  expect(calls.find((call) => call.method === "PUT")?.body).toEqual({ is_learning_goal: true });
  const found = await screen.findByRole("region", { name: "Recommended for you" });
  expect(
    await within(found).findByText("You chose Git as a skill to develop."),
  ).toBeInTheDocument();
  expect(screen.getByRole("checkbox", { name: "I want to develop Git" })).toBeChecked();
});

test("areas of interest can be changed on the learning page", async () => {
  const categories = [
    { id: "cat-db", name: "Databases and SQL" },
    { id: "cat-git", name: "Git and version control" },
  ];
  let selected = ["cat-git"];
  const calls = mockApi({
    "GET /skills": [git],
    "GET /learning/modules": [],
    "GET /learning/recommendations/me": [],
    "GET /users/me/interests": () => ({ body: { categories, selected } }),
    "PUT /users/me/interests": ({ body }: Call) => {
      selected = (body as { category_ids: string[] }).category_ids;
      return { body: { categories, selected } };
    },
  });
  show(<LearningView />, junior);

  const areas = await screen.findByRole("group", { name: "Areas of interest" });
  expect(within(areas).getByRole("checkbox", { name: "Git and version control" })).toBeChecked();
  await userEvent.click(within(areas).getByRole("checkbox", { name: "Databases and SQL" }));
  await vi.waitFor(() =>
    expect(calls.find((call) => call.method === "PUT")?.body).toEqual({
      category_ids: ["cat-git", "cat-db"],
    }),
  );
  expect(await within(areas).findByRole("checkbox", { name: "Databases and SQL" })).toBeChecked();
});

const fromMentor: MyAssignment = {
  id: "assignment-1",
  module: basics,
  kind: "assigned",
  note: "Before you start on the payments service.",
  due_date: "2027-01-15",
  by: "Your mentor Meera Iyer",
  created_at: "2026-12-10T09:00:00Z",
};

test("modules from a mentor show who sent them, why and when they are due", async () => {
  mockApi({
    "GET /skills": [git],
    "GET /learning/modules": [basics],
    "GET /learning/recommendations/me": [],
    "GET /learning/assignments/me": [fromMentor],
  });
  show(<LearningView />, junior);

  const mentorPart = await screen.findByRole("region", { name: /From your mentor/ });
  expect(within(mentorPart).getByText("Assigned by your mentor Meera Iyer")).toBeInTheDocument();
  expect(
    within(mentorPart).getByText("“Before you start on the payments service.”"),
  ).toBeInTheDocument();
  expect(within(mentorPart).getByText(/Due 15 Jan 2027/)).toBeInTheDocument();
  expect(within(mentorPart).getByRole("link", { name: /^Git basics/ })).toHaveAttribute(
    "href",
    "/learning/modules/module-1",
  );
});

test("without anything from a mentor, the part is left out", async () => {
  mockApi({
    "GET /skills": [git],
    "GET /learning/modules": [basics],
    "GET /learning/recommendations/me": [],
  });
  show(<LearningView />, junior);
  await screen.findByRole("region", { name: "Recommended for you" });
  expect(screen.queryByRole("region", { name: /From your mentor/ })).not.toBeInTheDocument();
});

test("my progress lists each rating I gave", async () => {
  mockApi({
    "GET /learning/progress/me": {
      skills: [],
      modules: [],
      completed_modules: 0,
      in_progress_modules: 0,
      completed_lessons: 0,
      attempts: [],
    },
    "GET /users/me/skill-history": [
      { skill_id: git.id, skill_name: "Git", level: 3, created_at: "2026-12-12T09:00:00Z" },
      { skill_id: git.id, skill_name: "Git", level: 2, created_at: "2026-12-10T09:00:00Z" },
    ],
  });
  show(<ProgressView />, junior);
  const history = await screen.findByRole("region", { name: "Your ratings over time" });
  const rows = await within(history).findAllByRole("listitem");
  expect(rows.map((row) => row.textContent)).toEqual([
    expect.stringContaining("Git: Working knowledge (3)"),
    expect.stringContaining("Git: Beginner (2)"),
  ]);
});
