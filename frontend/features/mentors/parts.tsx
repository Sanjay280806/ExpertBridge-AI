"use client";

import { Clock } from "lucide-react";
import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatDateTime } from "@/lib/format";
import { scheduleText } from "@/lib/time-zones";
import type { Availability, MentorProfile, MentorRequest, MentorRequestStatus } from "@/types/api";

import { AVAILABILITY, useCancelRequest } from "./queries";

export function AvailabilityBadge({ status }: { status: Availability }) {
  return (
    <Badge variant={status === "available" ? "default" : "secondary"}>{AVAILABILITY[status]}</Badge>
  );
}

/** Team, availability, working hours and whether they take requests. */
export function MentorFacts({ mentor }: { mentor: MentorProfile }) {
  const hours = mentor.working_hours || (mentor.schedule && scheduleText(mentor.schedule));
  return (
    <span className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted-foreground">
      <AvailabilityBadge status={mentor.availability_status} />
      {mentor.team && <span>{mentor.team} team</span>}
      {hours && (
        <span className="inline-flex items-center gap-1">
          <Clock aria-hidden className="size-3.5" /> {hours}
        </span>
      )}
      {!mentor.accepting_requests && <span>Not taking requests</span>}
    </span>
  );
}

export function ExpertiseTags({ tags }: { tags: string[] }) {
  if (tags.length === 0) return null;
  return (
    <ul aria-label="Expertise" className="mt-2 flex flex-wrap gap-1.5">
      {tags.map((tag) => (
        <li key={tag}>
          <Badge variant="outline">{tag}</Badge>
        </li>
      ))}
    </ul>
  );
}

export function MentorRows({ mentors }: { mentors: MentorProfile[] }) {
  return (
    <ul className="divide-y rounded-xl border bg-card">
      {mentors.map((mentor) => (
        <li key={mentor.id}>
          <Link
            href={`/mentors/${mentor.id}`}
            className="block rounded-xl px-4 py-3 outline-none hover:bg-muted/60 focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            <span className="block font-medium">{mentor.name}</span>
            {mentor.job_title && (
              <span className="block text-sm text-muted-foreground">{mentor.job_title}</span>
            )}
            <MentorFacts mentor={mentor} />
            <ExpertiseTags tags={mentor.expertise_tags} />
          </Link>
        </li>
      ))}
    </ul>
  );
}

export const REQUEST_STATUS: Record<MentorRequestStatus, string> = {
  pending: "Waiting for an answer",
  accepted: "Accepted",
  declined: "Declined",
  cancelled: "Cancelled",
};

/** Requests you sent, with the reason of a declined one, and Cancel for the open one. */
export function MyRequestRows({ requests }: { requests: MentorRequest[] }) {
  const cancel = useCancelRequest();
  return (
    <ul className="divide-y rounded-xl border bg-card">
      {requests.map((request) => (
        <li key={request.id} className="px-4 py-3 text-sm">
          <span className="flex flex-wrap items-center justify-between gap-2">
            <span>
              <span className="font-medium">{request.mentor.name}</span>
              <Badge
                variant={request.status === "accepted" ? "default" : "secondary"}
                className="ml-2"
              >
                {REQUEST_STATUS[request.status]}
              </Badge>
            </span>
            {request.status === "pending" && (
              <Button
                size="sm"
                variant="outline"
                disabled={cancel.isPending}
                onClick={() => cancel.mutate(request)}
                aria-label={`Cancel the request to ${request.mentor.name}`}
              >
                Cancel request
              </Button>
            )}
          </span>
          <span className="mt-0.5 block text-muted-foreground">
            Sent {formatDateTime(request.created_at)}
          </span>
          {request.decision_reason && (
            <span className="mt-1 block">
              Reason: <span className="italic">“{request.decision_reason}”</span>
            </span>
          )}
        </li>
      ))}
    </ul>
  );
}
