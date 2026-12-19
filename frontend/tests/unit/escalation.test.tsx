import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import { EscalationView } from "@/features/escalation/escalation-view";
import { TeamView } from "@/features/escalation/team-view";
import type { AdminCategory, Me, RoutingRule, TeamLeadView } from "@/types/api";

import { failure, junior, mockApi, show } from "./helpers";

const admin: Me = {
  ...junior,
  id: "admin-1",
  roles: ["admin"],
  permissions: ["assistant.use", "tickets.create", "users.manage", "escalation.manage"],
};
const lead: Me = {
  ...junior,
  id: "reviewer-1",
  roles: ["reviewer"],
  permissions: ["assistant.use", "tickets.create", "team.lead"],
};

const meera = { id: "mentor-1", name: "Meera Iyer", job_title: null };
const tomas = { id: "mentor-2", name: "Tomas Silva", job_title: null };

const category = (fields: Partial<AdminCategory> = {}): AdminCategory => ({
  id: "cat-db",
  name: "Databases and SQL",
  description: "",
  keywords: [],
  active: true,
  tickets: 4,
  rules: 0,
  ...fields,
});

const rule = (fields: Partial<RoutingRule> = {}): RoutingRule => ({
  id: "rule-1",
  position: 1,
  category: { id: "cat-db", name: "Databases and SQL", active: true },
  tag: null,
  mentor: tomas,
  active: true,
  created_at: "2026-12-19T10:00:00Z",
  ...fields,
});

const SETTINGS = { unresolved_attempts: 3, default_priority: "normal", team_leads_manage: false };

function adminRoutes(extra: Record<string, unknown> = {}) {
  return mockApi({
    "GET /admin/escalation-settings": SETTINGS,
    "GET /admin/categories": [
      category(),
      category({ id: "cat-old", name: "Old tools", active: false, tickets: 2 }),
    ],
    "GET /admin/tags": [
      { id: "tag-pg", name: "pg", tickets: 1, articles: 0 },
      { id: "tag-postgres", name: "postgres", tickets: 3, articles: 2 },
    ],
    "GET /routing-rules": [],
    "GET /admin/users/options": {
      roles: [],
      teams: [],
      departments: [],
      mentors: [meera, tomas],
    },
    ...extra,
  });
}

const section = (name: string) => screen.getByRole("region", { name });

test("an administrator changes the escalation settings", async () => {
  const calls = adminRoutes({ "PUT /admin/escalation-settings": SETTINGS });
  show(<EscalationView />, admin);
  const form = await screen.findByRole("form", { name: "Escalation settings" });
  const save = within(form).getByRole("button", { name: "Save settings" });
  expect(save).toBeDisabled();
  const attempts = within(form).getByLabelText("Unclear answers before suggesting a mentor");
  await userEvent.clear(attempts);
  await userEvent.type(attempts, "1");
  expect(save).toBeDisabled();
  await userEvent.clear(attempts);
  await userEvent.type(attempts, "4");
  await userEvent.selectOptions(within(form).getByLabelText("Default ticket priority"), "high");
  await userEvent.click(
    within(form).getByRole("checkbox", { name: /Team leads choose mentors and routing rules/ }),
  );
  await userEvent.click(save);
  await waitFor(() =>
    expect(calls.find((call) => call.method === "PUT")?.body).toEqual({
      unresolved_attempts: 4,
      default_priority: "high",
      team_leads_manage: true,
    }),
  );
});

test("an inactive category is marked and a new one is created with keywords", async () => {
  const calls = adminRoutes({
    "POST /admin/categories": () => ({ status: 201, body: category({ id: "cat-new" }) }),
  });
  show(<EscalationView />, admin);
  const categories = await screen.findByRole("table");
  const old = within(categories).getByText("Old tools").closest("tr") as HTMLElement;
  expect(within(old).getByText("Inactive")).toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: "New category" }));
  const dialog = await screen.findByRole("dialog");
  await userEvent.type(within(dialog).getByLabelText("Name"), "Payroll systems");
  await userEvent.type(within(dialog).getByLabelText(/Keywords/), "payslip, salary run, ");
  await userEvent.click(within(dialog).getByRole("button", { name: "Create category" }));
  await waitFor(() =>
    expect(
      calls.find((call) => call.path === "/admin/categories" && call.method === "POST")?.body,
    ).toEqual({ name: "Payroll systems", description: "", keywords: ["payslip", "salary run"] }),
  );
});

test("deactivating a category says its tickets keep it", async () => {
  const calls = adminRoutes({ "PATCH /admin/categories/cat-db": category({ active: false }) });
  show(<EscalationView />, admin);
  await userEvent.click(
    await screen.findByRole("button", { name: "Change the category Databases and SQL" }),
  );
  const dialog = await screen.findByRole("dialog");
  expect(within(dialog).getByText(/Its 4 tickets keep it/)).toBeInTheDocument();
  await userEvent.click(within(dialog).getByRole("checkbox", { name: /Active/ }));
  await userEvent.click(within(dialog).getByRole("button", { name: "Save category" }));
  await waitFor(() =>
    expect(calls.find((call) => call.method === "PATCH")?.body).toMatchObject({ active: false }),
  );
});

test("a routing rule is added with a category and a mentor", async () => {
  const calls = adminRoutes({
    "POST /routing-rules": () => ({ status: 201, body: rule() }),
  });
  show(<EscalationView />, admin);
  const rules = await waitFor(() => section("Routing rules"));
  expect(await within(rules).findByText("No routing rules")).toBeInTheDocument();
  await userEvent.click(within(rules).getByRole("button", { name: "New rule" }));
  const form = within(rules).getByRole("form", { name: "New routing rule" });
  const add = within(form).getByRole("button", { name: "Add rule" });
  expect(add).toBeDisabled();
  // Inactive categories are not offered.
  const choice = within(form).getByLabelText("Category");
  expect(within(choice).queryByRole("option", { name: "Old tools" })).toBeNull();
  await userEvent.selectOptions(choice, "cat-db");
  await userEvent.selectOptions(within(form).getByLabelText("Send to"), "mentor-2");
  await userEvent.click(add);
  await waitFor(() =>
    expect(
      calls.find((call) => call.path === "/routing-rules" && call.method === "POST")?.body,
    ).toEqual({ category_id: "cat-db", tag: null, mentor_user_id: "mentor-2" }),
  );
});

test("rules are listed in order and moved by renumbering", async () => {
  const calls = adminRoutes({
    "GET /routing-rules": [
      rule(),
      rule({ id: "rule-2", position: 2, category: null, tag: "pg", mentor: meera, active: false }),
    ],
    "PATCH /routing-rules/rule-1": rule({ position: 2 }),
    "PATCH /routing-rules/rule-2": rule({ id: "rule-2", position: 1 }),
  });
  show(<EscalationView />, admin);
  const list = await screen.findByRole("list", { name: "Routing rules in order" });
  const items = within(list).getAllByRole("listitem");
  expect(items[0]).toHaveTextContent("Category Databases and SQL → Tomas Silva");
  expect(items[1]).toHaveTextContent("tag pg → Meera Iyer");
  expect(within(items[1]!).getByText("Off")).toBeInTheDocument();
  await userEvent.click(within(list).getByRole("button", { name: "Move up: tag pg" }));
  await waitFor(() =>
    expect(
      calls.filter((call) => call.method === "PATCH").map((call) => [call.path, call.body]),
    ).toEqual([
      ["/routing-rules/rule-2", { position: 1 }],
      ["/routing-rules/rule-1", { position: 2 }],
    ]),
  );
});

test("a tag is merged into another", async () => {
  const calls = adminRoutes({
    "POST /admin/tags/tag-pg/merge": {
      id: "tag-postgres",
      name: "postgres",
      tickets: 4,
      articles: 2,
    },
  });
  show(<EscalationView />, admin);
  await userEvent.click(await screen.findByRole("button", { name: "Change the tag pg" }));
  const dialog = await screen.findByRole("dialog");
  const merge = within(dialog).getByRole("form", { name: "Merge" });
  await userEvent.selectOptions(within(merge).getByLabelText("Merge into"), "tag-postgres");
  await userEvent.click(within(merge).getByRole("button", { name: "Merge" }));
  await waitFor(() =>
    expect(calls.find((call) => call.path === "/admin/tags/tag-pg/merge")?.body).toEqual({
      into_id: "tag-postgres",
    }),
  );
});

test("renaming to an existing tag is explained", async () => {
  adminRoutes({
    "PATCH /admin/tags/tag-pg": failure(
      409,
      "TAG_EXISTS",
      "This tag exists already. Merge the two instead.",
    ),
  });
  show(<EscalationView />, admin);
  await userEvent.click(await screen.findByRole("button", { name: "Change the tag pg" }));
  const dialog = await screen.findByRole("dialog");
  const rename = within(dialog).getByRole("form", { name: "Rename" });
  const name = within(rename).getByLabelText("New name");
  await userEvent.clear(name);
  await userEvent.type(name, "postgres");
  await userEvent.click(within(rename).getByRole("button", { name: "Rename" }));
  expect(await within(dialog).findByText(/Merge the two instead/)).toBeInTheDocument();
});

// --- Team leads --------------------------------------------------------------------------------

const TEAM: TeamLeadView = {
  team: { id: "team-payments", name: "Payments", department: "Engineering" },
  members: [{ id: "junior-1", name: "Arun Kumar", job_title: null, mentor: meera }],
  mentors: [
    { ...meera, in_team: true },
    { ...tomas, in_team: false },
  ],
  categories: [{ id: "cat-db", name: "Databases and SQL" }],
};

test("a team lead chooses a mentor for a junior of their team", async () => {
  const calls = mockApi({
    "GET /team": TEAM,
    "GET /routing-rules": [],
    "PUT /team/members/junior-1/mentor": TEAM,
  });
  show(<TeamView />, lead);
  expect(await screen.findByRole("heading", { name: "My team: Payments" })).toBeInTheDocument();
  const select = screen.getByRole("combobox", { name: "Mentor of Arun Kumar" });
  expect(within(select).getByRole("option", { name: "Tomas Silva (other team)" })).toBeVisible();
  await userEvent.selectOptions(select, "mentor-2");
  await waitFor(() =>
    expect(calls.find((call) => call.method === "PUT")?.body).toEqual({
      mentor_user_id: "mentor-2",
    }),
  );
});

test("a team lead's rules may only send tickets to mentors of their team", async () => {
  mockApi({ "GET /team": TEAM, "GET /routing-rules": [] });
  show(<TeamView />, lead);
  const rules = await waitFor(() => section("Routing rules"));
  await userEvent.click(within(rules).getByRole("button", { name: "New rule" }));
  const mentors = within(rules).getByLabelText("Send to");
  expect(
    within(mentors)
      .getAllByRole("option")
      .map((option) => option.textContent),
  ).toEqual(["Meera Iyer"]);
});

test("a team lead whom the organisation does not allow sees why", async () => {
  mockApi({
    "GET /team": failure(403, "PERMISSION_DENIED", "You do not have permission to do this."),
    "GET /routing-rules": [],
  });
  show(<TeamView />, lead);
  expect(await screen.findByText(/You do not have permission/)).toBeInTheDocument();
});
