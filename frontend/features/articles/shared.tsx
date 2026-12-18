import {
  Archive,
  BadgeCheck,
  CircleCheck,
  FilePen,
  Hourglass,
  type LucideIcon,
  MessageSquareWarning,
  ShieldAlert,
  ThumbsDown,
  UserRound,
} from "lucide-react";
import type { ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { ArticleProblem, ArticleReview, ArticleStatus } from "@/types/api";

type Status = { label: string; icon: LucideIcon; className: string };

// Every status has a label and an icon, so it never depends on colour alone.
const STATUS: Record<ArticleStatus, Status> = {
  draft: { label: "Draft", icon: FilePen, className: "bg-secondary text-secondary-foreground" },
  pending_review: {
    label: "Waiting for review",
    icon: Hourglass,
    className: "bg-warning-soft text-warning",
  },
  approved: { label: "Approved", icon: CircleCheck, className: "bg-success-soft text-success" },
  rejected: {
    label: "Rejected",
    icon: ThumbsDown,
    className: "bg-destructive/10 text-destructive",
  },
  archived: {
    label: "Archived",
    icon: Archive,
    className: "bg-secondary text-secondary-foreground",
  },
};

/** A draft that a reviewer sent back. */
const SENT_BACK: Status = {
  label: "Changes requested",
  icon: MessageSquareWarning,
  className: "bg-warning-soft text-warning",
};

type StatusProps = { status: ArticleStatus; isSentBack?: boolean };

export function ArticleStatusBadge({ status, isSentBack = false }: StatusProps) {
  const { label, icon: Icon, className } = isSentBack ? SENT_BACK : STATUS[status];
  return (
    <Badge className={className}>
      <Icon aria-hidden /> {label}
    </Badge>
  );
}

export const APPROVED_LABEL = "Knowledge-base approved";

/** The label of spec section 7.8 for an article that a reviewer approved. */
export function ApprovedBadge({ className }: { className?: string }) {
  return (
    <Badge variant="outline" className={cn("border-success/30 bg-card text-success", className)}>
      <BadgeCheck aria-hidden /> {APPROVED_LABEL}
    </Badge>
  );
}

const DECISIONS: Record<ArticleReview["decision"], string> = {
  approved: "Approved",
  changes_requested: "Changes requested",
  rejected: "Rejected",
  archived: "Archived",
  restored: "Restored",
};

/** What readers can report. */
export const PROBLEMS: Record<ArticleProblem, { label: string; help: string }> = {
  outdated: { label: "Outdated", help: "It describes an old way of working." },
  incorrect: { label: "Incorrect", help: "It is wrong, or it does not work." },
};

/** One decision about an article, with the comments. */
export function ReviewNote({ review }: { review: ArticleReview }) {
  return (
    <div className="rounded-xl border border-person/20 bg-person-soft px-4 py-3 text-sm">
      <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <UserRound aria-hidden className="size-4 text-person" />
        <span className="font-semibold">
          {DECISIONS[review.decision]} by {review.reviewer.name}
        </span>
        <time dateTime={review.created_at} className="ml-auto text-xs text-muted-foreground">
          {formatDateTime(review.created_at)}
        </time>
      </p>
      {review.comments && (
        <p className="mt-1.5 wrap-break-word whitespace-pre-wrap">{review.comments}</p>
      )}
    </div>
  );
}

/** For authors and reviewers: an approved article leaves the circle of the ticket (spec §14). */
export function PrivacyReminder({ children }: { children: ReactNode }) {
  return (
    <p
      role="note"
      className="flex items-start gap-2 rounded-lg bg-warning-soft px-3 py-2 text-sm text-warning"
    >
      <ShieldAlert aria-hidden className="mt-0.5 size-4 shrink-0" />
      <span>{children}</span>
    </p>
  );
}
