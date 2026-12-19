"use client";

import { Inbox, SearchX, TicketCheck } from "lucide-react";
import { useState } from "react";

import { EmptyState, PageHeader } from "@/components/states";
import { TicketSuggestions } from "@/features/escalation/suggestions";
import type { TicketStatus } from "@/types/api";

import { EscalateDialog } from "./escalate-dialog";
import type { TicketFilters } from "./queries";
import { hasFilters, TicketCounts, TicketFilterBar, WorkloadSummary } from "./ticket-filters";
import { TicketList } from "./ticket-list";

const OWN_STATUSES: TicketStatus[] = [
  "draft",
  "open",
  "assigned",
  "in_progress",
  "waiting_for_employee",
  "resolved",
  "closed",
  "cancelled",
  "rejected",
];
const ASSIGNED_STATUSES: TicketStatus[] = [
  "assigned",
  "in_progress",
  "waiting_for_employee",
  "resolved",
  "closed",
];

const noMatch = (
  <EmptyState icon={SearchX} title="No tickets match these filters">
    Change or clear the filters to see more.
  </EmptyState>
);

export function MyTicketsView() {
  const [filters, setFilters] = useState<TicketFilters>({});
  return (
    <>
      <PageHeader
        title="My tickets"
        description="Questions you sent to a senior colleague. Open one to read replies."
        action={<EscalateDialog label="Ask a senior employee" />}
      />
      <div className="space-y-4">
        <TicketCounts view="mine" label="Your tickets" value={filters} onChange={setFilters} />
        <TicketFilterBar
          id="mine"
          value={filters}
          onChange={setFilters}
          statuses={OWN_STATUSES}
          defaultSort="updated"
        />
        <TicketList
          view="mine"
          filters={filters}
          noMatch={hasFilters(filters) ? noMatch : undefined}
          empty={
            <EmptyState icon={TicketCheck} title="You have no tickets">
              Ask the AI first. When it cannot help, choose “Ask a senior employee” under its
              answer, or use the button above.
            </EmptyState>
          }
        />
      </div>
    </>
  );
}

export function MentorQueueView() {
  const [filters, setFilters] = useState<TicketFilters>({});
  // Waiting tickets are all open, so the status filter applies to your own tickets only.
  const waitingFilters: TicketFilters = { ...filters, status: undefined };
  const filtered = hasFilters(filters);
  return (
    <>
      <PageHeader
        title="Mentor queue"
        description="Claim a ticket to answer it. By default the most important come first, then the oldest."
      />
      <div className="space-y-6">
        <WorkloadSummary />
        <TicketSuggestions hideWhenEmpty />
        <TicketFilterBar
          id="queue"
          value={filters}
          onChange={setFilters}
          statuses={ASSIGNED_STATUSES}
          defaultSort="priority"
        />
        <section aria-labelledby="waiting" className="space-y-3">
          <h2 id="waiting" className="text-lg font-semibold">
            Waiting for a mentor
          </h2>
          <TicketCounts
            view="unassigned"
            label="Waiting tickets"
            value={filters}
            onChange={setFilters}
            showStatus={false}
          />
          <TicketList
            view="unassigned"
            filters={waitingFilters}
            noMatch={hasFilters(waitingFilters) ? noMatch : undefined}
            empty={
              <EmptyState icon={Inbox} title="Nobody is waiting">
                New tickets appear here by themselves.
              </EmptyState>
            }
          />
        </section>
        <section aria-labelledby="assigned" className="space-y-3">
          <h2 id="assigned" className="text-lg font-semibold">
            Assigned to you
          </h2>
          <TicketCounts
            view="assigned"
            label="Tickets assigned to you"
            value={filters}
            onChange={setFilters}
          />
          <TicketList
            view="assigned"
            filters={filters}
            noMatch={filtered ? noMatch : undefined}
            empty={
              <EmptyState icon={TicketCheck} title="No tickets assigned to you">
                Claim a waiting ticket to start helping.
              </EmptyState>
            }
          />
        </section>
      </div>
    </>
  );
}
