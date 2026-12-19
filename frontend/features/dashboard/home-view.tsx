"use client";

import { useQuery } from "@tanstack/react-query";
import {
  Bell,
  BookText,
  ClipboardList,
  FileText,
  GraduationCap,
  MessageCircleQuestion,
  TicketCheck,
  UserCheck,
  Users,
} from "lucide-react";
import Link from "next/link";

import { EmptyState, ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { Button } from "@/components/ui/button";
import { useCurrentUser } from "@/features/auth/session";
import { AssignmentRows } from "@/features/learning/choices";
import { RecommendationRows } from "@/features/learning/parts";
import { ExpertiseTags, MentorFacts } from "@/features/mentors/parts";
import { NotificationRows } from "@/features/notifications/notification-list";
import { EscalateDialog } from "@/features/tickets/escalate-dialog";
import { TicketRows } from "@/features/tickets/ticket-list";
import { api } from "@/lib/api";
import { formatDateTime, roleNames } from "@/lib/format";
import { useT } from "@/lib/i18n";
import { unlessLive } from "@/lib/live";
import { pollEvery } from "@/lib/polling";
import type { Conversation, Dashboard } from "@/types/api";

import { Announcements } from "./announcements";
import { MentorFeedbackRows } from "./mentor-feedback";
import { MentorPart } from "./mentor-part";
import { ReportedAnswers } from "./reported-answers";
import { ReviewerPart } from "./reviewer-part";
import { Columns, Section } from "./section";

/** One home page built from parts. The API sends only the parts that the user's roles allow. */
export function HomeView() {
  const user = useCurrentUser();
  const t = useT();
  const dashboard = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api<Dashboard>("/dashboard"),
    // A notification refreshes it at once. Not all news has one, such as a review.
    refetchInterval: pollEvery(() => unlessLive(60_000)),
  });

  return (
    <>
      <PageHeader
        title={t("Hello, {name}", { name: user.name.split(" ")[0] })}
        description={[
          roleNames(user.roles),
          user.job_title,
          user.team && `${user.team.name} team, ${user.team.department}`,
        ]
          .filter(Boolean)
          .join(" · ")}
        action={
          <Button asChild size="lg">
            <Link href="/assistant">
              <MessageCircleQuestion aria-hidden /> {t("Ask ExpertBridge")}
            </Link>
          </Button>
        }
      />
      <QuickLinks />
      {dashboard.isPending && <LoadingRows rows={4} />}
      {/* When only a refresh fails, the last data stays on the page below the message. */}
      {dashboard.isError && (
        <div className="mb-6">
          <ErrorState error={dashboard.error} onRetry={() => dashboard.refetch()} />
        </div>
      )}
      {dashboard.data && (
        <div className="space-y-10">
          {!!dashboard.data.announcements?.length && (
            <Announcements items={dashboard.data.announcements} />
          )}
          {dashboard.data.mentor && <MentorPart mentor={dashboard.data.mentor} />}
          {dashboard.data.reviewer && <ReviewerPart reviewer={dashboard.data.reviewer} />}
          {user.permissions.includes("answers.review") && <ReportedAnswers />}
          {dashboard.data.knowledge && <KnowledgePart knowledge={dashboard.data.knowledge} />}
          <EmployeePart employee={dashboard.data.employee} />
        </div>
      )}
    </>
  );
}

/** These work without the dashboard data, so asking for help is possible even when it fails. */
function QuickLinks() {
  const { permissions } = useCurrentUser();
  return (
    <nav aria-label="Quick links" className="mb-8">
      <ul className="flex flex-wrap gap-2">
        <li>
          <Button asChild variant="outline">
            <Link href="/assistant">
              <MessageCircleQuestion aria-hidden /> Ask the AI
            </Link>
          </Button>
        </li>
        <li>
          <EscalateDialog label="Ask a senior employee" variant="outline" />
        </li>
        <li>
          <Button asChild variant="outline">
            <Link href="/articles">
              <BookText aria-hidden /> Knowledge base
            </Link>
          </Button>
        </li>
        <li>
          <Button asChild variant="outline">
            <Link href="/tickets">
              <TicketCheck aria-hidden /> My tickets
            </Link>
          </Button>
        </li>
        <li>
          <Button asChild variant="outline">
            <Link href="/notifications">
              <Bell aria-hidden /> Notifications
            </Link>
          </Button>
        </li>
        {permissions.includes("mentors.request") && (
          <li>
            <Button asChild variant="outline">
              <Link href="/mentors">
                <Users aria-hidden /> Find a mentor
              </Link>
            </Button>
          </li>
        )}
      </ul>
    </nav>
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
  const {
    open_tickets,
    recent_mentor_feedback,
    recent_conversations,
    notifications,
    learning_recommendations,
    learning_assignments,
    learning_counts,
  } = employee;
  return (
    <Columns>
      <YourMentor employee={employee} />
      <Section
        title="Your open tickets"
        count={open_tickets.total}
        description="Questions you sent to a senior colleague."
        link={{ href: "/tickets", label: "All my tickets" }}
      >
        {open_tickets.total > 0 ? (
          <TicketRows tickets={open_tickets.items} />
        ) : (
          <EmptyState icon={TicketCheck} title="No open tickets">
            When the AI cannot help, choose “Ask a senior employee” under its answer.
          </EmptyState>
        )}
      </Section>
      <Section
        title="Recent mentor feedback"
        description="Replies, solutions and reviews on your tickets."
      >
        {recent_mentor_feedback.length > 0 ? (
          <MentorFeedbackRows feedback={recent_mentor_feedback} />
        ) : (
          <EmptyState icon={UserCheck} title="No feedback yet">
            When a mentor replies to your ticket, solves it or reviews the AI answer you shared, you
            see it here. Ask a senior employee to start.
          </EmptyState>
        )}
      </Section>
      <Section
        title="Recent conversations"
        link={{ href: "/assistant", label: "New conversation" }}
      >
        {recent_conversations.length > 0 ? (
          <ConversationRows conversations={recent_conversations} />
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
      <Section
        title="Notifications"
        count={notifications.unread > 0 ? `${notifications.unread} unread` : undefined}
        link={{ href: "/notifications", label: "All notifications" }}
      >
        {notifications.latest.length > 0 ? (
          <NotificationRows notifications={notifications.latest} />
        ) : (
          <EmptyState icon={Bell} title="No notifications yet">
            You are told here when something changes on one of your tickets. Choose what you want to
            hear about under “All notifications”.
          </EmptyState>
        )}
      </Section>
      <Section
        title="Recommended learning"
        description="From your ratings, quiz results, the skills and areas you chose, and your mentor."
        link={{ href: "/learning", label: "Learning" }}
      >
        {learning_recommendations.length > 0 ? (
          <RecommendationRows recommendations={learning_recommendations} />
        ) : (
          <EmptyState
            icon={GraduationCap}
            title="No recommendations yet"
            action={
              <Button asChild variant="outline">
                <Link href="/learning">Rate your skills</Link>
              </Button>
            }
          >
            Rate your skills, and modules that close a gap appear here with the reason.
          </EmptyState>
        )}
      </Section>
      <Section
        title="Your learning"
        count={learning_counts.open_assignments}
        description={`${learning_counts.in_progress_modules} in progress, ${learning_counts.completed_modules} completed. Only you see your progress.`}
        link={{ href: "/learning/progress", label: "My progress" }}
      >
        {learning_assignments.length > 0 ? (
          <AssignmentRows assignments={learning_assignments} />
        ) : (
          <EmptyState icon={ClipboardList} title="Nothing assigned to you">
            When your mentor recommends or assigns a module, it appears here with their reason.
          </EmptyState>
        )}
      </Section>
    </Columns>
  );
}

/** Your mentor (slice 5.8), or how to find one. Left out for people who neither have nor seek one. */
function YourMentor({ employee }: { employee: Dashboard["employee"] }) {
  const { permissions } = useCurrentUser();
  const { my_mentor: mentor, mentor_request: request } = employee;
  if (!mentor && !permissions.includes("mentors.request")) return null;
  return (
    <Section title="Your mentor" link={{ href: "/mentors", label: "Find a mentor" }}>
      {mentor ? (
        <Link
          href={`/mentors/${mentor.id}`}
          className="block rounded-xl border bg-card px-4 py-3 outline-none hover:bg-muted/60 focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <span className="block font-medium">{mentor.name}</span>
          {mentor.job_title && (
            <span className="block text-sm text-muted-foreground">{mentor.job_title}</span>
          )}
          <MentorFacts mentor={mentor} />
          <ExpertiseTags tags={mentor.expertise_tags} />
          {request && (
            <span className="mt-2 block text-sm text-muted-foreground">
              You asked {request.mentor.name} to become your mentor. Waiting for an answer.
            </span>
          )}
        </Link>
      ) : (
        <EmptyState
          icon={Users}
          title={request ? `Waiting for ${request.mentor.name}` : "No mentor yet"}
          action={
            <Button asChild variant="outline">
              <Link href="/mentors">Find a mentor</Link>
            </Button>
          }
        >
          {request
            ? "You are told when they accept or decline your request."
            : "Find a senior colleague by skill, area or team, and ask them to become your mentor."}
        </EmptyState>
      )}
    </Section>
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
