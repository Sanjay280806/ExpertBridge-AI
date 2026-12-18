import { ChartNoAxesColumn, Inbox, TicketCheck, UserCheck } from "lucide-react";

import { EmptyState } from "@/components/states";
import { formatMinutes } from "@/features/tickets/ticket-filters";
import { PRIORITY_LABEL, STATUS, TicketRows } from "@/features/tickets/ticket-list";
import type { Dashboard, TicketCounts, TicketPriority, TicketStatus } from "@/types/api";

import { Columns, Section } from "./section";

type Mentor = NonNullable<Dashboard["mentor"]>;

const QUEUE = { href: "/queue", label: "Open the mentor queue" };
const PRIORITIES: TicketPriority[] = ["urgent", "high", "normal", "low"];
const STATUSES = Object.keys(STATUS) as TicketStatus[];

/** What needs the mentor first: tickets to accept, then the queue, then their own work. */
export function MentorPart({ mentor }: { mentor: Mentor }) {
  const { awaiting_acceptance, unassigned, assigned, queue_counts, own_counts } = mentor;
  return (
    <>
      <Section
        title="Awaiting your acceptance"
        count={awaiting_acceptance.total}
        description="Sent to you. Open a ticket to accept it, or decline it with a reason."
      >
        {awaiting_acceptance.total > 0 ? (
          <TicketRows tickets={awaiting_acceptance.items} showCreator />
        ) : (
          <EmptyState icon={UserCheck} title="Nothing to accept">
            Tickets that are sent to you wait here until you accept or decline them. You can also
            claim one from the queue below.
          </EmptyState>
        )}
      </Section>
      <Columns>
        <Section title="Waiting for a mentor" count={unassigned.total} link={QUEUE}>
          {unassigned.total > 0 ? (
            <div className="space-y-3">
              <Counts label="Queue counts" counts={queue_counts} byPriority />
              <TicketRows tickets={unassigned.items} showCreator />
            </div>
          ) : (
            <EmptyState icon={Inbox} title="Nobody is waiting">
              When an employee asks for a senior colleague, the ticket appears here for you to
              claim.
            </EmptyState>
          )}
        </Section>
        <Section title="Assigned to you" count={assigned.total} link={QUEUE}>
          <div className="space-y-3">
            <Counts label="Counts of your tickets" counts={own_counts} />
            {assigned.total > 0 ? (
              <TicketRows tickets={assigned.items} showCreator />
            ) : (
              <EmptyState icon={TicketCheck} title="No tickets assigned to you">
                Claim a waiting ticket to start helping.
              </EmptyState>
            )}
          </div>
        </Section>
      </Columns>
      <Workload mentor={mentor} />
    </>
  );
}

/**
 * Plain text, not links: the filters of the queue page are not part of its address, so a link
 * could not open the matching list.
 */
function Counts({
  label,
  counts,
  byPriority = false,
}: {
  label: string;
  counts: TicketCounts;
  byPriority?: boolean;
}) {
  if (counts.total === 0) return null;
  const rows = [
    {
      name: "By status",
      parts: STATUSES.filter((status) => counts.by_status[status]).map(
        (status) => `${STATUS[status].label}: ${counts.by_status[status]}`,
      ),
    },
    {
      name: "By priority",
      parts: byPriority
        ? PRIORITIES.filter((priority) => counts.by_priority[priority]).map(
            (priority) => `${PRIORITY_LABEL[priority]}: ${counts.by_priority[priority]}`,
          )
        : [],
    },
  ].filter(({ parts }) => parts.length > 0);
  return (
    <dl aria-label={label} className="space-y-1 text-sm">
      {rows.map(({ name, parts }) => (
        <div key={name} className="flex gap-x-2">
          <dt className="shrink-0 text-muted-foreground">{name}</dt>
          <dd className="min-w-0 tabular-nums">{parts.join(" · ")}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Only the mentor's own numbers. Nobody else sees them, and they compare nobody. */
function Workload({ mentor }: { mentor: Mentor }) {
  const { workload } = mentor.own_counts;
  if (!workload) return null;
  const { active, resolved_last_30_days: resolved, average_first_response_minutes } = workload;
  const isEmpty = active === 0 && resolved === 0 && average_first_response_minutes === null;
  return (
    <Section title="Your workload" description="Only you see these numbers.">
      {isEmpty ? (
        <EmptyState icon={ChartNoAxesColumn} title="No work to show yet">
          Accept or claim a ticket. Your active tickets and how fast you answer appear here.
        </EmptyState>
      ) : (
        <dl className="grid grid-cols-2 gap-x-6 gap-y-4 rounded-xl border bg-card px-4 py-4 sm:grid-cols-4">
          <Figure name="Active tickets" value={active} />
          <Figure name="Waiting for the employee" value={mentor.waiting_for_employee} />
          <Figure name="Resolved in the last 30 days" value={resolved} />
          <Figure
            name="Average first response, last 30 days"
            value={
              average_first_response_minutes === null
                ? "No replies yet"
                : formatMinutes(average_first_response_minutes)
            }
          />
        </dl>
      )}
    </Section>
  );
}

function Figure({ name, value }: { name: string; value: number | string }) {
  return (
    <div className="flex min-w-0 flex-col-reverse justify-end">
      <dt className="text-xs text-muted-foreground">{name}</dt>
      <dd className="text-lg font-semibold tabular-nums">{value}</dd>
    </div>
  );
}
