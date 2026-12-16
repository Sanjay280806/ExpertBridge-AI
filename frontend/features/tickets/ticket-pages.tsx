"use client";

import { Inbox, TicketCheck } from "lucide-react";

import { EmptyState, PageHeader } from "@/components/states";

import { EscalateDialog } from "./escalate-dialog";
import { TicketList } from "./ticket-list";

export function MyTicketsView() {
  return (
    <>
      <PageHeader
        title="My tickets"
        description="Questions you sent to a senior colleague. Open one to read replies."
        action={<EscalateDialog label="Ask a senior employee" />}
      />
      <TicketList
        view="mine"
        empty={
          <EmptyState icon={TicketCheck} title="You have no tickets">
            Ask the AI first. When it cannot help, choose “Ask a senior employee” under its answer,
            or use the button above.
          </EmptyState>
        }
      />
    </>
  );
}

export function MentorQueueView() {
  return (
    <>
      <PageHeader
        title="Mentor queue"
        description="Claim a ticket to answer it. High priority comes first, then the oldest."
      />
      <div className="space-y-10">
        <section aria-labelledby="waiting">
          <h2 id="waiting" className="mb-3 text-lg font-semibold">
            Waiting for a mentor
          </h2>
          <TicketList
            view="unassigned"
            empty={
              <EmptyState icon={Inbox} title="Nobody is waiting">
                New tickets appear here as soon as an employee asks for help.
              </EmptyState>
            }
          />
        </section>
        <section aria-labelledby="assigned">
          <h2 id="assigned" className="mb-3 text-lg font-semibold">
            Assigned to you
          </h2>
          <TicketList
            view="assigned"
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
