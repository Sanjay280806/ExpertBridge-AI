import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";

import { OnboardingGate } from "@/features/onboarding/onboarding-gate";
import { WelcomeView } from "@/features/onboarding/welcome-view";
import type { Me, Onboarding, Skill } from "@/types/api";

import { junior, mockApi, show } from "./helpers";
import { routerPush } from "./setup";

// First-login onboarding (slice 5.3): three steps, all optional, finished once.

const newJunior: Me = {
  ...junior,
  name: "Nora Patel",
  job_title: "Graduate Developer",
  experience_level: "New graduate",
  onboarding_completed: false,
};

const skill = (id: string, name: string): Skill => ({
  id,
  name,
  description: null,
  category: null,
  target_level: 3,
  self_assessed_level: null,
  assessed_level: null,
  current_level: null,
  is_learning_goal: false,
});

const options: Onboarding = {
  completed: false,
  mentor: {
    id: "mentor-1",
    name: "Meera Iyer",
    job_title: "Senior Backend Engineer",
    team: "Payments",
    expertise_tags: [],
    availability_status: "available",
    accepting_requests: true,
    bio: "Backend and database work.",
  },
  categories: [
    { id: "cat-git", name: "Git and version control" },
    { id: "cat-db", name: "Databases and SQL" },
  ],
  skills: [skill("skill-git", "Git"), skill("skill-sql", "SQL")],
  interests: [],
  learning_goals: [],
};

beforeEach(() => routerPush.mockClear());

test("the steps show the role, team and mentor, explain help, and send only the choices", async () => {
  const calls = mockApi({
    "GET /users/me/onboarding": options,
    "POST /users/me/complete-onboarding": { ...newJunior, onboarding_completed: true },
  });
  show(<WelcomeView />, newJunior);

  expect(await screen.findByRole("heading", { name: "Welcome, Nora" })).toBeInTheDocument();
  expect(await screen.findByText("Payments, Engineering")).toBeInTheDocument();
  const mentor = screen.getByRole("region", { name: "Your mentor" });
  expect(within(mentor).getByText("Meera Iyer")).toBeInTheDocument();
  expect(within(mentor).getByText("Backend and database work.")).toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: /Next/ }));
  expect(screen.getByText("The AI can be wrong")).toBeInTheDocument();
  expect(screen.getByText("Ask a person for anything sensitive or risky")).toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: /Next/ }));
  const goals = screen.getByRole("group", { name: "Skills you want to develop" });
  await userEvent.click(within(goals).getByRole("checkbox", { name: "Git" }));
  const interests = screen.getByRole("group", { name: "Areas you are interested in" });
  await userEvent.click(within(interests).getByRole("checkbox", { name: "Databases and SQL" }));
  await userEvent.click(screen.getByRole("button", { name: "Finish and go to my home page" }));

  await vi.waitFor(() => expect(routerPush).toHaveBeenCalledWith("/"));
  expect(calls.find((call) => call.method === "POST")?.body).toEqual({
    interests: ["cat-db"],
    learning_goals: ["skill-git"],
  });
});

test("a junior without a mentor is told so, and a changed job title is sent", async () => {
  const calls = mockApi({
    "GET /users/me/onboarding": { ...options, mentor: null },
    "POST /users/me/complete-onboarding": { ...newJunior, onboarding_completed: true },
  });
  show(<WelcomeView />, newJunior);

  expect(await screen.findByText(/No mentor has been assigned to you yet/)).toBeInTheDocument();
  const title = screen.getByLabelText("Job title (optional)");
  await userEvent.clear(title);
  await userEvent.type(title, "Backend Graduate");
  await userEvent.click(screen.getByRole("button", { name: /Next/ }));
  await userEvent.click(screen.getByRole("button", { name: /Next/ }));
  await userEvent.click(screen.getByRole("button", { name: "Finish and go to my home page" }));

  await vi.waitFor(() => expect(routerPush).toHaveBeenCalledWith("/"));
  expect(calls.find((call) => call.method === "POST")?.body).toEqual({
    job_title: "Backend Graduate",
    interests: [],
    learning_goals: [],
  });
});

test("until onboarding is done, pages lead to the welcome steps", () => {
  mockApi({});
  show(
    <OnboardingGate>
      <p>Home page</p>
    </OnboardingGate>,
    newJunior,
  );
  expect(screen.queryByText("Home page")).not.toBeInTheDocument();
  expect(routerPush).toHaveBeenCalledWith("/welcome");
});

test("after onboarding, pages open as usual", () => {
  mockApi({});
  show(
    <OnboardingGate>
      <p>Home page</p>
    </OnboardingGate>,
    junior,
  );
  expect(screen.getByText("Home page")).toBeInTheDocument();
  expect(routerPush).not.toHaveBeenCalled();
});
