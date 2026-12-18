import { CircleCheck, ClipboardCheck, type LucideIcon, MessageSquareReply } from "lucide-react";
import Link from "next/link";

import { ReviewLabelBadge, VERDICTS } from "@/features/assistant/human-review";
import { formatDateTime } from "@/lib/format";
import type { MentorFeedback } from "@/types/api";

const KINDS: Record<MentorFeedback["kind"], { did: string; icon: LucideIcon }> = {
  reply: { did: "replied", icon: MessageSquareReply },
  resolution: { did: "resolved your ticket", icon: CircleCheck },
  review: { did: "reviewed the AI answer", icon: ClipboardCheck },
};

/** What mentors did on the user's own tickets: replies, solutions and reviews of AI answers. */
export function MentorFeedbackRows({ feedback }: { feedback: MentorFeedback[] }) {
  return (
    <ul className="divide-y rounded-xl border bg-card">
      {feedback.map((item) => {
        const { did, icon: Icon } = KINDS[item.kind];
        return (
          <li key={`${item.kind}-${item.ticket_id}-${item.created_at}`}>
            <Link
              href={`/tickets/${item.ticket_id}`}
              className="flex gap-3 rounded-xl px-4 py-3 outline-none hover:bg-muted/60 focus-visible:ring-3 focus-visible:ring-ring/50"
            >
              <Icon aria-hidden className="mt-0.5 size-4 shrink-0 text-person" />
              <span className="min-w-0 flex-1 space-y-1">
                <span className="block text-sm">
                  <span className="font-medium">{item.mentor.name}</span> {did}
                </span>
                {item.verdict && (
                  <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
                    <span>Verdict: {VERDICTS[item.verdict].label}</span>
                    {item.label && <ReviewLabelBadge label={item.label} />}
                  </span>
                )}
                {item.excerpt && (
                  <span className="line-clamp-2 text-sm wrap-break-word text-muted-foreground">
                    {item.excerpt}
                  </span>
                )}
                <span className="block truncate text-xs text-muted-foreground">
                  <span className="font-mono">{item.ticket_number}</span> · {item.ticket_title}
                </span>
                <time dateTime={item.created_at} className="block text-xs text-muted-foreground">
                  {formatDateTime(item.created_at)}
                </time>
              </span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
