import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test } from "vitest";

import { PersonalView } from "@/features/analytics/personal-view";
import { OrganisationView } from "@/features/analytics/organisation-view";
import { AnnouncementsAdmin } from "@/features/announcements/announcements-admin";
import { AuditView } from "@/features/audit/audit-view";
import { ConfigView } from "@/features/audit/config-view";
import { Announcements } from "@/features/dashboard/announcements";
import { PrivacyView } from "@/features/privacy/privacy-view";
import { SearchBox } from "@/features/search/search-box";
import { SearchView } from "@/features/search/search-view";
import type {
  AdminAnnouncement,
  Configuration,
  Me,
  OrganisationAnalytics,
  PersonalAnalytics,
} from "@/types/api";

import { junior, mentor, mockApi, show } from "./helpers";
import { routerPush } from "./setup";

beforeEach(() => routerPush.mockClear());

const admin: Me = {
  ...junior,
  id: "admin-1",
  name: "Priya Raman",
  roles: ["admin"],
  team: null,
  permissions: [
    "assistant.use",
    "users.manage",
    "announcements.manage",
    "audit.view",
    "privacy.manage",
    "analytics.view",
  ],
};
const lead: Me = {
  ...junior,
  id: "reviewer-1",
  roles: ["reviewer"],
  permissions: ["assistant.use"],
};

const priya = { id: "admin-1", name: "Priya Raman", job_title: null };

// --- Announcements (slice 6.5) ------------------------------------------------------------------

const announcement = (fields: Partial<AdminAnnouncement> = {}): AdminAnnouncement => ({
  id: "ann-1",
  title: "Office closed on Friday",
  body: "The Payments floor is closed for maintenance.",
  starts_at: "2026-12-19T09:00:00Z",
  ends_at: null,
  author: priya,
  status: "showing",
  notified_at: "2026-12-19T09:00:00Z",
  withdrawn_at: null,
  created_at: "2026-12-19T09:00:00Z",
  ...fields,
});

test("the home page shows announcements with their author", () => {
  show(<Announcements items={[announcement()]} />, junior);
  const item = screen.getByRole("article", { name: "Office closed on Friday" });
  expect(within(item).getByText(/closed for maintenance/)).toBeInTheDocument();
  expect(within(item).getByText(/Priya Raman/)).toBeInTheDocument();
});

test("an administrator publishes an announcement that starts now", async () => {
  const calls = mockApi({
    "GET /admin/announcements": [],
    "POST /admin/announcements": () => ({ status: 201, body: announcement() }),
  });
  show(<AnnouncementsAdmin />, admin);
  expect(await screen.findByText("No announcements yet")).toBeInTheDocument();
  const form = screen.getByRole("form", { name: "New announcement" });
  const publish = within(form).getByRole("button", { name: "Publish" });
  expect(publish).toBeDisabled();
  await userEvent.type(within(form).getByLabelText("Title"), "Office closed on Friday");
  await userEvent.type(within(form).getByLabelText("Text"), "Closed for maintenance.");
  await userEvent.click(publish);
  await waitFor(() =>
    expect(calls.find((call) => call.method === "POST")?.body).toEqual({
      title: "Office closed on Friday",
      body: "Closed for maintenance.",
      starts_at: null,
      ends_at: null,
    }),
  );
});

test("only scheduled and showing announcements can be withdrawn", async () => {
  const calls = mockApi({
    "GET /admin/announcements": [
      announcement(),
      announcement({ id: "ann-2", title: "Old news", status: "ended" }),
    ],
    "POST /admin/announcements/ann-1/withdraw": announcement({ status: "withdrawn" }),
  });
  show(<AnnouncementsAdmin />, admin);
  await screen.findByText("Old news");
  expect(screen.queryByRole("button", { name: "Withdraw Old news" })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Withdraw Office closed on Friday" }));
  await waitFor(() =>
    expect(calls.some((call) => call.path === "/admin/announcements/ann-1/withdraw")).toBe(true),
  );
});

// --- Audit log and configuration (slice 6.6) ----------------------------------------------------

test("the audit log names who approved a document, and filters by kind of action", async () => {
  const calls = mockApi({
    "GET /admin/audit/filters": {
      actions: ["document.approved", "document.uploaded", "user.roles_changed"],
      entity_types: ["knowledge_source", "user"],
    },
    "GET /admin/audit": {
      items: [
        {
          id: "log-1",
          action: "document.approved",
          entity_type: "knowledge_source",
          entity_id: "doc-1",
          entity_name: "Database connection guide",
          actor: { id: "admin-1", name: "Priya Raman" },
          facts: { version: 2 },
          created_at: "2026-12-19T10:00:00Z",
        },
      ],
      total: 1,
      limit: 25,
      offset: 0,
    },
  });
  show(<AuditView />, admin);
  const row = (await screen.findByText("Database connection guide")).closest("tr") as HTMLElement;
  expect(within(row).getByText("Priya Raman")).toBeInTheDocument();
  expect(within(row).getByText("document.approved")).toBeInTheDocument();
  expect(within(row).getByText("version: 2")).toBeInTheDocument();

  await userEvent.selectOptions(screen.getByLabelText("Action"), "document.");
  await waitFor(() =>
    expect(calls.some((call) => call.path.includes("action=document."))).toBe(true),
  );
});

test("the configuration page says whether a secret is set, never its value", async () => {
  const config: Configuration = {
    environment: "development",
    ai: { provider: "local", model: "demo-model", mode: "normal", prompt_version: "answer-v7" },
    file_storage: "local",
    secrets: [
      { name: "SECRET_KEY", set: true },
      { name: "GEMINI_API_KEY", set: false },
    ],
    limits: { chat_per_minute: 10 },
    settings: { "escalation.unresolved_attempts": 3 },
  };
  mockApi({ "GET /admin/config": config });
  show(<ConfigView />, admin);
  expect(await screen.findByText("SECRET_KEY")).toBeInTheDocument();
  expect(screen.getByText("answer-v7")).toBeInTheDocument();
  expect(screen.getByText("GEMINI_API_KEY")).toBeInTheDocument();
  expect(screen.getAllByText(/^(set|not set)$/)).toHaveLength(2);
});

// --- Privacy and retention (slice 6.7) ----------------------------------------------------------

const POLICY = {
  conversation_days: 0,
  notification_days: 0,
  closed_ticket_days: 0,
  audit_days: 0,
  admin_private_access: false,
};
const NONE = { dry_run: true, conversations: 0, notifications: 0, tickets: 0, audit_entries: 0 };

test("retention is off by default and nothing would be removed", async () => {
  mockApi({ "GET /admin/privacy": POLICY, "GET /admin/privacy/retention-preview": NONE });
  show(<PrivacyView />, admin);
  expect(await screen.findByText("Nothing is past its period.")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Run now" })).toBeDisabled();
  expect(screen.getByRole("checkbox", { name: /Administrators may read/ })).not.toBeChecked();
  expect(screen.queryByRole("form", { name: "Read a conversation" })).not.toBeInTheDocument();
});

test("a retention period is saved", async () => {
  const calls = mockApi({
    "GET /admin/privacy": POLICY,
    "GET /admin/privacy/retention-preview": NONE,
    "PUT /admin/privacy": { ...POLICY, notification_days: 90 },
  });
  show(<PrivacyView />, admin);
  const form = await screen.findByRole("form", { name: "Privacy settings" });
  const save = within(form).getByRole("button", { name: "Save privacy settings" });
  expect(save).toBeDisabled();
  const days = within(form).getByLabelText("Notifications (days)");
  await userEvent.clear(days);
  await userEvent.type(days, "90");
  await userEvent.click(save);
  await waitFor(() =>
    expect(calls.find((call) => call.method === "PUT")?.body).toEqual({
      ...POLICY,
      notification_days: 90,
    }),
  );
});

// --- Analytics (slices 6.8 and 6.9) -------------------------------------------------------------

const personal: PersonalAnalytics = {
  employee: {
    tickets: { by_status: { submitted: 1, resolved: 2 }, open: 1, resolved: 2 },
    learning: {
      enrolled: 2,
      completed: 1,
      in_progress: 1,
      average_quiz_score: 80,
      quiz_attempts: 2,
    },
    feedback: {
      helpful: 3,
      not_helpful: 1,
      reports: 0,
      recent: [
        { created_at: "2026-12-19T10:00:00Z", rating: "helpful", conversation: "Staging database" },
      ],
    },
  },
  mentor: null,
};

test("a junior sees only their own figures and no link to the organisation", async () => {
  mockApi({ "GET /analytics/me": personal });
  show(<PersonalView />, junior);
  expect(await screen.findByText("Staging database")).toBeInTheDocument();
  expect(screen.queryByRole("region", { name: "Tickets I handle" })).not.toBeInTheDocument();
  expect(screen.queryByRole("link", { name: /figures/ })).not.toBeInTheDocument();
});

test("a mentor also sees the tickets they handle", async () => {
  mockApi({
    "GET /analytics/me": {
      ...personal,
      mentor: {
        tickets: { by_status: { in_progress: 2 }, open: 2, resolved: 5 },
        average_first_response_hours: 1.5,
        average_resolution_hours: 20,
        mentoring: { active_mentees: 2, requests_received: 1, requests_accepted: 1 },
        common_categories: [{ name: "Databases and SQL", tickets: 3 }],
      },
    },
  });
  show(<PersonalView />, mentor);
  expect(await screen.findByRole("region", { name: "Tickets I handle" })).toBeInTheDocument();
  expect(screen.getByText("Databases and SQL")).toBeInTheDocument();
});

const organisation = (fields: Partial<OrganisationAnalytics> = {}): OrganisationAnalytics => ({
  period: "30d",
  since: "2026-11-19T00:00:00Z",
  team: null,
  min_group: 5,
  measures: [
    {
      key: "rated_helpful",
      label: "Rated helpful",
      unit: "%",
      value: 75,
      hidden: false,
      numerator: 6,
      denominator: 8,
    },
    { key: "reopen_rate", label: "Reopen rate", unit: "%", value: null, hidden: true },
  ],
  weekly: [{ week: "2026-12-14", questions: 9, escalations: 2, helpful: 6, not_helpful: 2 }],
  unresolved: { count: 1, by_age: [{ age: "under 1 day", tickets: 1 }] },
  articles: { uses: [], helpful: { value: null, hidden: true } },
  ingestion: null,
  ai_quality: [],
  ...fields,
});

test("organisation figures hide small groups instead of showing a value", async () => {
  mockApi({ "GET /analytics/organisation": organisation(), "GET /admin/teams": [] });
  show(<OrganisationView />, admin);
  expect(await screen.findByText("75%")).toBeInTheDocument();
  expect(screen.getByText("6 of 8", { exact: false })).toBeInTheDocument();
  expect(screen.getByText("Fewer than 5 records, so it is not shown.")).toBeInTheDocument();
});

test("a team lead gets their own team's figures and no team choice", async () => {
  const calls = mockApi({
    "GET /analytics/organisation": organisation({
      team: { id: "team-payments", name: "Payments" },
    }),
  });
  show(<OrganisationView />, lead);
  expect(await screen.findByRole("heading", { name: "Figures for Payments" })).toBeInTheDocument();
  expect(screen.queryByLabelText("Team")).not.toBeInTheDocument();
  expect(calls.some((call) => call.path.startsWith("/admin/teams"))).toBe(false);
});

// --- Search everything (slice 6.10) -------------------------------------------------------------

test("the menu's search box opens the search page", async () => {
  show(<SearchBox />, junior);
  await userEvent.type(
    screen.getByRole("searchbox", { name: "Search everything" }),
    "staging{Enter}",
  );
  expect(routerPush).toHaveBeenCalledWith("/search?q=staging");
});

test("search results are grouped, and empty groups are left out", async () => {
  mockApi({
    "GET /search": {
      query: "staging",
      groups: [
        {
          kind: "articles",
          label: "Articles",
          total: 3,
          items: [
            {
              id: "art-1",
              title: "Connect to staging",
              detail: "Knowledge-base approved",
              href: "/articles/art-1",
            },
          ],
        },
        { kind: "tickets", label: "Tickets", total: 0, items: [] },
      ],
      suggestions: ["staging database"],
    },
  });
  show(<SearchView query="staging" />, junior);
  const articles = await screen.findByRole("region", { name: /Articles/ });
  expect(within(articles).getByRole("link", { name: /Connect to staging/ })).toHaveAttribute(
    "href",
    "/articles/art-1",
  );
  expect(within(articles).getByRole("link", { name: /See all/ })).toHaveAttribute(
    "href",
    "/articles?search=staging",
  );
  expect(screen.queryByRole("region", { name: /Tickets/ })).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: "staging database" })).toBeInTheDocument();
});

test("one character is not searched", () => {
  const calls = mockApi({});
  show(<SearchView query="a" />, junior);
  expect(screen.getByText("Type at least two characters.")).toBeInTheDocument();
  expect(calls).toHaveLength(0);
});
