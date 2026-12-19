"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { Button } from "@/components/ui/button";
import { useCurrentUser } from "@/features/auth/session";
import { Columns, Figure, Section } from "@/features/dashboard/section";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { PersonalAnalytics } from "@/types/api";

import { BarChart } from "./bar-chart";

const STATUS: Record<string, string> = {
  draft: "Draft",
  submitted: "Submitted",
  open: "Waiting for a mentor",
  assigned: "Assigned",
  in_progress: "In progress",
  waiting_for_employee: "Waiting for you",
  resolved: "Resolved",
  closed: "Closed",
  reopened: "Reopened",
  cancelled: "Cancelled",
  rejected: "Rejected",
};

function byStatus(counts: Record<string, number>) {
  return Object.entries(counts).map(([status, value]) => ({
    label: STATUS[status] ?? status,
    value,
  }));
}

const hours = (value: number | null) => (value === null ? "—" : `${value} h`);

/** Your own figures (slice 6.8). Nobody else's records are counted. */
export function PersonalView() {
  const user = useCurrentUser();
  const figures = useQuery({
    queryKey: ["analytics", "me"],
    queryFn: () => api<PersonalAnalytics>("/analytics/me"),
  });
  const leadsTeam = user.roles.includes("reviewer") && !!user.team;
  const seesOrganisation = user.permissions.includes("analytics.view") || leadsTeam;
  return (
    <>
      <PageHeader
        title="My figures"
        description="Your own tickets, learning and feedback. Only you see these figures."
        action={
          seesOrganisation ? (
            <Button asChild variant="outline">
              <Link href="/analytics/organisation">
                {leadsTeam && !user.permissions.includes("analytics.view")
                  ? "Team figures"
                  : "Organisation figures"}
              </Link>
            </Button>
          ) : undefined
        }
      />
      {figures.isPending && <LoadingRows rows={4} />}
      {figures.isError && <ErrorState error={figures.error} onRetry={() => figures.refetch()} />}
      {figures.data && (
        <div className="space-y-10">
          <Columns>
            <Section title="My tickets">
              <dl className="mb-4 grid grid-cols-2 gap-3">
                <Figure name="Open" value={figures.data.employee.tickets.open} />
                <Figure name="Resolved" value={figures.data.employee.tickets.resolved} />
              </dl>
              <BarChart
                title="My tickets by status"
                unit="tickets"
                data={byStatus(figures.data.employee.tickets.by_status)}
              />
            </Section>
            <Section title="My learning">
              <dl className="grid grid-cols-2 gap-3">
                <Figure name="Modules started" value={figures.data.employee.learning.enrolled} />
                <Figure name="Completed" value={figures.data.employee.learning.completed} />
                <Figure name="In progress" value={figures.data.employee.learning.in_progress} />
                <Figure
                  name="Average best quiz score"
                  value={
                    figures.data.employee.learning.average_quiz_score === null
                      ? "—"
                      : `${figures.data.employee.learning.average_quiz_score}%`
                  }
                />
              </dl>
            </Section>
          </Columns>
          <Section title="My feedback on AI answers">
            <dl className="mb-4 grid grid-cols-3 gap-3">
              <Figure name="Helpful" value={figures.data.employee.feedback.helpful} />
              <Figure name="Not helpful" value={figures.data.employee.feedback.not_helpful} />
              <Figure name="Reported" value={figures.data.employee.feedback.reports} />
            </dl>
            {figures.data.employee.feedback.recent.length > 0 && (
              <ul
                aria-label="Recent ratings"
                className="divide-y rounded-xl border bg-card text-sm"
              >
                {figures.data.employee.feedback.recent.map((item, index) => (
                  <li key={index} className="flex flex-wrap justify-between gap-2 px-4 py-2">
                    <span>{item.conversation}</span>
                    <span className="text-muted-foreground">
                      {item.rating === "helpful" ? "Helpful" : "Not helpful"} ·{" "}
                      {formatDateTime(item.created_at)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Section>
          {figures.data.mentor && (
            <Columns>
              <Section title="Tickets I handle">
                <dl className="mb-4 grid grid-cols-2 gap-3">
                  <Figure name="Open" value={figures.data.mentor.tickets.open} />
                  <Figure name="Resolved" value={figures.data.mentor.tickets.resolved} />
                  <Figure
                    name="Average time to first response"
                    value={hours(figures.data.mentor.average_first_response_hours)}
                  />
                  <Figure
                    name="Average time to resolution"
                    value={hours(figures.data.mentor.average_resolution_hours)}
                  />
                </dl>
                <BarChart
                  title="Tickets I handle by status"
                  unit="tickets"
                  data={byStatus(figures.data.mentor.tickets.by_status)}
                />
              </Section>
              <Section title="Mentoring">
                <dl className="mb-4 grid grid-cols-3 gap-3">
                  <Figure name="Mentees" value={figures.data.mentor.mentoring.active_mentees} />
                  <Figure
                    name="Requests received"
                    value={figures.data.mentor.mentoring.requests_received}
                  />
                  <Figure name="Accepted" value={figures.data.mentor.mentoring.requests_accepted} />
                </dl>
                <h3 className="mb-2 text-sm font-medium">Most common categories</h3>
                {figures.data.mentor.common_categories.length ? (
                  <ol className="divide-y rounded-xl border bg-card text-sm">
                    {figures.data.mentor.common_categories.map((item) => (
                      <li key={item.name} className="flex justify-between px-4 py-2">
                        <span>{item.name}</span>
                        <span className="tabular-nums">{item.tickets}</span>
                      </li>
                    ))}
                  </ol>
                ) : (
                  <p className="text-sm text-muted-foreground">No tickets with a category yet.</p>
                )}
              </Section>
            </Columns>
          )}
        </div>
      )}
    </>
  );
}
