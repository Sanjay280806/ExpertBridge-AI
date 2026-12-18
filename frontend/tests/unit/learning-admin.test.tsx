import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

import { ModuleEditor } from "@/features/learning-admin/module-editor";
import { ModulesAdminView } from "@/features/learning-admin/modules-admin-view";
import type { ManagedModule, Me, Skill } from "@/types/api";

import { type Call, failure, junior, mockApi, show } from "./helpers";
import { routerPush } from "./setup";

// Learning content management (slice 5.4): a learning manager writes, orders and publishes.

const admin: Me = { ...junior, roles: ["admin"], permissions: ["learning.manage"] };

const sql: Skill = {
  id: "skill-sql",
  name: "SQL",
  description: null,
  category: "Databases and SQL",
  target_level: 3,
  self_assessed_level: null,
  assessed_level: null,
  current_level: null,
  is_learning_goal: false,
};

const draft: ManagedModule = {
  id: "module-9",
  title: "Docker for beginners",
  description: "Images and containers.",
  skill_id: sql.id,
  skill_name: "SQL",
  difficulty: "beginner",
  estimated_minutes: 20,
  status: "draft",
  lesson_count: 0,
  question_count: 0,
  enrolled: 0,
  completed: 0,
  updated_at: "2026-12-18T10:00:00Z",
  lessons: [],
  questions: [],
};

const lessons = [
  {
    id: "lesson-a",
    title: "Images",
    content_markdown: "An **image** is a template.",
    sort_order: 0,
  },
  { id: "lesson-b", title: "Containers", content_markdown: "A running image.", sort_order: 1 },
];

afterEach(() => {
  vi.restoreAllMocks();
});

test("the list shows every module with its status and counts only", async () => {
  mockApi({
    "GET /skills": [sql],
    "GET /learning/manage/modules": [
      { ...draft, lesson_count: 2, question_count: 1 },
      {
        ...draft,
        id: "module-1",
        title: "SQL fundamentals",
        status: "published",
        lesson_count: 4,
        question_count: 4,
        enrolled: 5,
        completed: 3,
      },
    ],
  });
  show(<ModulesAdminView />, admin);

  const row = (await screen.findByRole("link", { name: "SQL fundamentals" })).closest("tr")!;
  const cells = within(row as HTMLElement).getAllByRole("cell");
  expect(cells.map((cell) => cell.textContent)).toEqual([
    "SQL fundamentalsSQL · Beginner",
    "Published",
    "4",
    "4",
    "5",
    "3",
  ]);
  expect(screen.getByRole("link", { name: "Docker for beginners" })).toHaveAttribute(
    "href",
    "/admin/learning/module-9",
  );
  expect(screen.getByText("Draft")).toBeInTheDocument();
});

test("a new module is checked, created as a draft, and opened in the editor", async () => {
  const calls = mockApi({
    "GET /skills": [sql],
    "GET /learning/manage/modules": [],
    "POST /learning/modules": () => ({ status: 201, body: draft }),
  });
  show(<ModulesAdminView />, admin);
  await userEvent.click(await screen.findByRole("button", { name: "New module" }));

  await userEvent.click(await screen.findByRole("button", { name: "Create draft" }));
  expect(screen.getByText("Enter a title of at least 3 characters")).toBeInTheDocument();
  expect(screen.getByText("Choose the skill this module teaches")).toBeInTheDocument();
  expect(calls.some((call) => call.method === "POST")).toBe(false);

  await userEvent.type(screen.getByLabelText("Title"), "Docker for beginners");
  await userEvent.selectOptions(screen.getByLabelText("Skill"), "skill-sql");
  await userEvent.clear(screen.getByLabelText("Minutes"));
  await userEvent.type(screen.getByLabelText("Minutes"), "20");
  await userEvent.click(screen.getByRole("button", { name: "Create draft" }));

  await vi.waitFor(() => expect(routerPush).toHaveBeenCalledWith("/admin/learning/module-9"));
  expect(calls.find((call) => call.method === "POST")?.body).toEqual({
    title: "Docker for beginners",
    description: "",
    skill_id: "skill-sql",
    difficulty: "beginner",
    estimated_minutes: 20,
  });
});

test("a title already in use is explained above the form", async () => {
  mockApi({
    "GET /skills": [sql],
    "GET /learning/manage/modules": [],
    "POST /learning/modules": failure(409, "NAME_TAKEN", "Another module already has this title."),
  });
  show(<ModulesAdminView />, admin);
  await userEvent.click(await screen.findByRole("button", { name: "New module" }));
  await userEvent.type(await screen.findByLabelText("Title"), "SQL fundamentals");
  await userEvent.selectOptions(screen.getByLabelText("Skill"), "skill-sql");
  await userEvent.click(screen.getByRole("button", { name: "Create draft" }));

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Another module already has this title.",
  );
  expect(routerPush).not.toHaveBeenCalled();
});

test("a module cannot be published until it has a lesson", async () => {
  let current: ManagedModule = draft;
  const calls = mockApi({
    "GET /skills": [sql],
    "GET /learning/manage/modules": [],
    "GET /learning/manage/modules/module-9": () => ({ body: current }),
    "POST /learning/modules/module-9/lessons": ({ body }: Call) => {
      const fields = body as { title: string; content_markdown: string };
      current = { ...current, lessons: [{ id: "lesson-a", sort_order: 0, ...fields }] };
      return { status: 201, body: current };
    },
    "PATCH /learning/modules/module-9": ({ body }: Call) => {
      current = { ...current, ...(body as object), updated_at: "2026-12-18T11:00:00Z" };
      return { body: current };
    },
  });
  show(<ModuleEditor id="module-9" />, admin);

  expect(await screen.findByText("Add at least one lesson to publish.")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Publish" })).toBeDisabled();

  await userEvent.click(screen.getByRole("button", { name: "Add a lesson" }));
  await userEvent.type(screen.getByLabelText("Lesson title"), "Images");
  await userEvent.type(screen.getByLabelText("Lesson text"), "An image is a template.");
  await userEvent.click(screen.getByRole("button", { name: "Add lesson" }));

  const publish = await screen.findByRole("button", { name: "Publish" });
  await vi.waitFor(() => expect(publish).toBeEnabled());
  await userEvent.click(publish);

  expect(
    await screen.findByText("Learners can find, enrol in and complete this module."),
  ).toBeInTheDocument();
  expect(calls.find((call) => call.method === "PATCH")?.body).toEqual({ status: "published" });
  expect(screen.getByRole("button", { name: "Archive" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Move to draft" })).toBeInTheDocument();
});

test("lessons move up and down, and a lesson in use cannot be deleted", async () => {
  vi.spyOn(window, "confirm").mockReturnValue(true);
  const current = { ...draft, lessons, lesson_count: 2 };
  const calls = mockApi({
    "GET /skills": [sql],
    "GET /learning/manage/modules": [],
    "GET /learning/manage/modules/module-9": current,
    "PUT /learning/modules/module-9/lesson-order": current,
    "DELETE /learning/lessons/lesson-a": failure(
      409,
      "LESSON_IN_USE",
      "Someone has completed this lesson, so it cannot be deleted.",
    ),
  });
  show(<ModuleEditor id="module-9" />, admin);

  expect(await screen.findByRole("button", { name: "Move “Images” up" })).toBeDisabled();
  await userEvent.click(screen.getByRole("button", { name: "Move “Images” down" }));
  await vi.waitFor(() =>
    expect(calls.find((call) => call.method === "PUT")?.body).toEqual({
      ids: ["lesson-b", "lesson-a"],
    }),
  );

  await userEvent.click(screen.getByRole("button", { name: "Delete “Images”" }));
  expect(
    await screen.findByText("Someone has completed this lesson, so it cannot be deleted."),
  ).toBeInTheDocument();
});

test("a quiz question needs distinct answers and a marked correct one", async () => {
  let current: ManagedModule = { ...draft, lessons };
  const calls = mockApi({
    "GET /skills": [sql],
    "GET /learning/manage/modules": [],
    "GET /learning/manage/modules/module-9": () => ({ body: current }),
    "POST /learning/modules/module-9/questions": ({ body }: Call) => {
      const fields = body as ManagedModule["questions"][number];
      current = { ...current, questions: [{ ...fields, id: "question-1", sort_order: 0 }] };
      return { status: 201, body: current };
    },
  });
  show(<ModuleEditor id="module-9" />, admin);

  await userEvent.click(await screen.findByRole("button", { name: "Add a question" }));
  await userEvent.type(screen.getByLabelText("Question"), "What runs an image?");
  await userEvent.type(screen.getByLabelText("Answer 1"), "A container");
  await userEvent.type(screen.getByLabelText("Answer 2"), "a container");
  await userEvent.click(screen.getByRole("button", { name: "Add question" }));
  expect(screen.getByText("Each answer must be different")).toBeInTheDocument();
  expect(screen.getByText("Choose the correct answer")).toBeInTheDocument();

  await userEvent.clear(screen.getByLabelText("Answer 2"));
  await userEvent.type(screen.getByLabelText("Answer 2"), "A volume");
  await userEvent.click(screen.getByRole("button", { name: "Add an answer" }));
  await userEvent.type(screen.getByLabelText("Answer 3"), "A network");
  await userEvent.click(screen.getByRole("radio", { name: "Answer 1 is correct" }));
  await userEvent.click(screen.getByRole("button", { name: "Add question" }));

  await vi.waitFor(() =>
    expect(calls.find((call) => call.method === "POST")?.body).toEqual({
      question: "What runs an image?",
      options: ["A container", "A volume", "A network"],
      correct_option: 0,
      explanation: "",
    }),
  );
  const quiz = await screen.findByRole("region", { name: /Quiz/ });
  expect(await within(quiz).findByText("(correct answer)")).toBeInTheDocument();
  expect(within(quiz).getByText("A volume")).toBeInTheDocument();
});

test("a new skill is added with its target level", async () => {
  const calls = mockApi({
    "GET /skills": [sql],
    "GET /learning/manage/modules": [],
    "POST /skills": () => ({ status: 201, body: { ...sql, id: "skill-docker", name: "Docker" } }),
  });
  show(<ModulesAdminView />, admin);
  await userEvent.click(await screen.findByRole("button", { name: "Add skill" }));
  expect(screen.getByText("Enter the skill's name")).toBeInTheDocument();

  await userEvent.type(screen.getByLabelText("New skill"), "Docker");
  await userEvent.selectOptions(screen.getByLabelText("Target level"), "4");
  await userEvent.click(screen.getByRole("button", { name: "Add skill" }));
  await vi.waitFor(() =>
    expect(calls.find((call) => call.method === "POST")?.body).toEqual({
      name: "Docker",
      description: "",
      target_level: 4,
    }),
  );
});
