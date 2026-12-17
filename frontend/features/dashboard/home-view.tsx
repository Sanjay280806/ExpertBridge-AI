"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowRight, FileText, Inbox, MessageCircleQuestion, TicketCheck } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { EmptyState, ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { Button } from "@/components/ui/button";
import { useCurrentUser } from "@/features/auth/session";
import { TicketRows } from "@/features/tickets/ticket-list";

import { ReportedAnswers } from "./reported-answers";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { Conversation, Dashboard } from "@/types/api";

/** One home page built from parts. The API sends only the parts that the user's roles allow. */
export function HomeView() {
  const user = useCurrentUser();
  const dashboard = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api<Dashboard>("/dashboard"),
  });

  return (
    <>
      <PageHeader
        title={`Hello, ${user.name.split(" ")[0]}`}
        description={[
          user.job_title,
          user.team && `${user.team.name} team, ${user.team.department}`,
        ]
          .filter(Boolean)
          .join(" · ")}
        action={
          <Button asChild size="lg">
            <Link href="/assistant">
              <MessageCircleQuestion aria-hidden /> Ask the AI
            </Link>
          </Button>
        }
      />
      {dashboard.isPending ? (
        <LoadingRows rows={4} />
      ) : dashboard.isError ? (
        <ErrorState error={dashboard.error} onRetry={() => dashboard.refetch()} />
      ) : (
        <div className="space-y-10">
          {dashboard.data.mentor && <MentorPart mentor={dashboard.data.mentor} />}
          {dashboard.data.knowledge && <KnowledgePart knowledge={dashboard.data.knowledge} />}
          {user.permissions.includes("answers.review") && <ReportedAnswers />}
          <EmployeePart employee={dashboard.data.employee} />
        </div>
      )}
    </>
  );
}

function Section({
  title,
  count,
  link,
  children,
}: {
  title: string;
  count?: number;
  link: { href: string; label: string };
  children: ReactNode;
}) {
  return (
    <section>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-4">
        <h2 className="text-lg font-semibold">
          {title}
          {!!count && (
            <span className="ml-2 text-base font-normal text-muted-foreground tabular-nums">
              {count}
            </span>
          )}
        </h2>
        <Link
          href={link.href}
          className="inline-flex items-center gap-1 text-sm font-medium text-primary underline-offset-4 hover:underline"
        >
          {link.label} <ArrowRight aria-hidden className="size-3.5" />
        </Link>
      </div>
      {children}
    </section>
  );
}

function MentorPart({ mentor }: { mentor: NonNullable<Dashboard["mentor"]> }) {
  const queue = { href: "/queue", label: "Open the mentor queue" };
  return (
    <>
      <Section title="Waiting for a mentor" count={mentor.unassigned.total} link={queue}>
        {mentor.unassigned.total > 0 ? (
          <TicketRows tickets={mentor.unassigned.items} showCreator />
        ) : (
          <EmptyState icon={Inbox} title="Nobody is waiting">
            When an employee asks for a senior colleague, the ticket appears here for you to claim.
          </EmptyState>
        )}
      </Section>
      <Section title="Assigned to you" count={mentor.assigned.total} link={queue}>
        {mentor.assigned.total > 0 ? (
          <TicketRows tickets={mentor.assigned.items} showCreator />
        ) : (
          <EmptyState icon={TicketCheck} title="No tickets assigned to you">
            Claim a waiting ticket to start helping.
          </EmptyState>
        )}
      </Section>
    </>
  );
}

function KnowledgePart({ knowledge }: { knowledge: NonNullable<Dashboard["knowledge"]> }) {
  const { in_use, awaiting_approval, failed } = knowledge;
  return (
    <Section
      title="Company documents"
      link={{ href: "/admin/knowledge", label: "Manage documents" }}
    >
      <p className="mb-3 text-sm text-muted-foreground">
        The AI uses {in_use === 1 ? "1 document" : `${in_use} documents`}.
        {awaiting_approval.total > 0 && ` ${awaiting_approval.total} waiting for approval.`}
        {failed > 0 &&
          ` ${failed} ${failed === 1 ? "upload" : "uploads"} failed. The reason is on the documents page.`}
      </p>
      {awaiting_approval.total > 0 ? (
        <ul className="divide-y rounded-xl border bg-card">
          {awaiting_approval.items.map((source) => (
            <li key={source.id} className="px-4 py-3">
              <p className="font-medium">{source.title}</p>
              <p className="text-xs text-muted-foreground">
                Ready for approval · added by {source.owner.name},{" "}
                {formatDateTime(source.uploaded_at)}
              </p>
            </li>
          ))}
        </ul>
      ) : (
        <EmptyState
          icon={FileText}
          title="Nothing needs approval"
          action={
            <Button asChild variant="outline">
              <Link href="/admin/knowledge">Add a document</Link>
            </Button>
          }
        >
          {in_use === 0
            ? "The AI has no documents yet, so it cannot answer questions. Add the first one."
            : "New documents wait here until someone approves them."}
        </EmptyState>
      )}
    </Section>
  );
}

function EmployeePart({ employee }: { employee: Dashboard["employee"] }) {
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-10 lg:grid-cols-2 lg:gap-6">
      <Section
        title="Your open tickets"
        count={employee.open_tickets.total}
        link={{ href: "/tickets", label: "All my tickets" }}
      >
        {employee.open_tickets.total > 0 ? (
          <TicketRows tickets={employee.open_tickets.items} />
        ) : (
          <EmptyState icon={TicketCheck} title="No open tickets">
            When the AI cannot help, choose “Ask a senior employee” under its answer.
          </EmptyState>
        )}
      </Section>
      <Section
        title="Recent conversations"
        link={{ href: "/assistant", label: "New conversation" }}
      >
        {employee.recent_conversations.length > 0 ? (
          <ConversationRows conversations={employee.recent_conversations} />
        ) : (
          <EmptyState
            icon={MessageCircleQuestion}
            title="You have not asked anything yet"
            action={
              <Button asChild variant="outline">
                <Link href="/assistant">Ask your first question</Link>
              </Button>
            }
          >
            The AI answers from company documents and shows its sources.
          </EmptyState>
        )}
      </Section>
    </div>
  );
}

function ConversationRows({ conversations }: { conversations: Conversation[] }) {
  return (
    <ul className="divide-y rounded-xl border bg-card">
      {conversations.map(({ id, title, updated_at }) => (
        <li key={id}>
          <Link
            href={`/assistant/${id}`}
            className="block rounded-xl px-4 py-3 outline-none hover:bg-muted/60 focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            <span className="block truncate font-medium">{title}</span>
            <span className="text-xs text-muted-foreground">{formatDateTime(updated_at)}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
