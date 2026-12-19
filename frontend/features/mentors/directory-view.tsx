"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Search, Send, Users } from "lucide-react";
import Link from "next/link";
import { type FormEvent, useId, useState } from "react";

import { EmptyState, ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { useCurrentUser } from "@/features/auth/session";
import { Columns, Section } from "@/features/dashboard/section";
import { AskForSession } from "@/features/sessions/ask-form";
import { api, ApiError, isNotFound } from "@/lib/api";
import type { Dashboard, MentorFilters, MentorProfile } from "@/types/api";

import { ExpertiseTags, MentorFacts, MentorRows, MyRequestRows } from "./parts";
import {
  NO_MENTOR_FILTERS,
  useMentor,
  useMentorDirectory,
  useMentorFilterOptions,
  useMyRequests,
  useSendRequest,
} from "./queries";

const MAX_MESSAGE = 1000;

/** The mentor directory (slice 5.8): search by a word, a skill, an area or a team. */
export function MentorDirectoryView() {
  const user = useCurrentUser();
  const canRequest = user.permissions.includes("mentors.request");
  const [filters, setFilters] = useState<MentorFilters>(NO_MENTOR_FILTERS);
  const mentors = useMentorDirectory(filters);
  return (
    <>
      <PageHeader
        title="Find a mentor"
        description="Senior colleagues who mentor juniors. Ask one to become your mentor; they accept or decline with a reason."
      />
      <Columns>
        <div className="space-y-6">
          <MentorSearch filters={filters} onChange={setFilters} />
          <Section title="Mentors" count={mentors.data?.length}>
            {mentors.isPending && <LoadingRows rows={3} />}
            {mentors.isError && (
              <ErrorState error={mentors.error} onRetry={() => mentors.refetch()} />
            )}
            {mentors.data &&
              (mentors.data.length > 0 ? (
                <MentorRows mentors={mentors.data} />
              ) : (
                <EmptyState
                  icon={Users}
                  title="No mentor matches"
                  action={
                    <Button variant="outline" onClick={() => setFilters(NO_MENTOR_FILTERS)}>
                      Show all mentors
                    </Button>
                  }
                >
                  Try another skill, area or team, or ask a senior employee with a ticket.
                </EmptyState>
              ))}
          </Section>
        </div>
        {canRequest && <MyRequests />}
      </Columns>
    </>
  );
}

function MentorSearch({
  filters,
  onChange,
}: {
  filters: MentorFilters;
  onChange: (filters: MentorFilters) => void;
}) {
  const id = useId();
  const options = useMentorFilterOptions();
  const set = (field: keyof MentorFilters) => (value: string) =>
    onChange({ ...filters, [field]: value });
  const selects: [keyof MentorFilters, string, { id: string; name: string }[]][] = [
    ["skillId", "Skill", options.data?.skills ?? []],
    ["categoryId", "Area", options.data?.categories ?? []],
    ["teamId", "Team", options.data?.teams ?? []],
  ];
  return (
    <div role="search" className="grid gap-3 rounded-xl border bg-card p-4 sm:grid-cols-2">
      <Field className="sm:col-span-2">
        <FieldLabel htmlFor={`${id}-search`}>Search</FieldLabel>
        <div className="relative">
          <Search
            aria-hidden
            className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground"
          />
          <Input
            id={`${id}-search`}
            type="search"
            className="pl-8"
            placeholder="Name, job or expertise"
            value={filters.search}
            onChange={(event) => set("search")(event.target.value)}
          />
        </div>
      </Field>
      {selects.map(([field, label, items]) => (
        <Field key={field}>
          <FieldLabel htmlFor={`${id}-${field}`}>{label}</FieldLabel>
          <NativeSelect
            id={`${id}-${field}`}
            value={filters[field]}
            onChange={(event) => set(field)(event.target.value)}
          >
            <NativeSelectOption value="">Any</NativeSelectOption>
            {items.map((item) => (
              <NativeSelectOption key={item.id} value={item.id}>
                {item.name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
      ))}
    </div>
  );
}

function MyRequests() {
  const requests = useMyRequests();
  return (
    <Section title="Your requests" description="Newest first. You can have one open request.">
      {requests.isPending && <LoadingRows rows={2} />}
      {requests.isError && <ErrorState error={requests.error} onRetry={() => requests.refetch()} />}
      {requests.data &&
        (requests.data.length > 0 ? (
          <MyRequestRows requests={requests.data} />
        ) : (
          <EmptyState icon={Send} title="No requests yet">
            Open a mentor’s profile and choose “Ask to be my mentor”.
          </EmptyState>
        ))}
    </Section>
  );
}

function BackLink() {
  return (
    <Link
      href="/mentors"
      className="mb-4 inline-flex items-center gap-1 text-sm font-medium text-primary underline-offset-4 hover:underline"
    >
      <ArrowLeft aria-hidden className="size-3.5" /> Find a mentor
    </Link>
  );
}

/** One mentor's profile, and the request form for juniors. */
export function MentorProfileView({ id }: { id: string }) {
  const mentor = useMentor(id);
  const user = useCurrentUser();
  if (mentor.isPending) return <LoadingRows rows={4} />;
  if (mentor.isError) {
    return isNotFound(mentor.error) ? (
      <>
        <BackLink />
        <PageHeader title="Mentor not found" description="They may no longer be a mentor." />
      </>
    ) : (
      <ErrorState error={mentor.error} onRetry={() => mentor.refetch()} />
    );
  }
  const data = mentor.data;
  return (
    <>
      <BackLink />
      <PageHeader title={data.name} description={data.job_title ?? undefined} />
      <div className="space-y-8">
        <section aria-label="About" className="rounded-xl border bg-card p-4">
          <MentorFacts mentor={data} />
          {data.bio && <p className="mt-3 whitespace-pre-line">{data.bio}</p>}
          <ExpertiseTags tags={data.expertise_tags} />
        </section>
        {user.permissions.includes("mentors.request") && (
          <>
            <SessionPanel mentor={data} />
            <RequestPanel mentor={data} />
          </>
        )}
      </div>
    </>
  );
}

/** Your own mentor can always be asked for a session; others while they take requests (7.1). */
function SessionPanel({ mentor }: { mentor: MentorProfile }) {
  const home = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api<Dashboard>("/dashboard"),
  });
  const isMine = home.data?.employee.my_mentor?.id === mentor.id;
  return isMine || mentor.accepting_requests ? <AskForSession mentor={mentor} /> : null;
}

function RequestPanel({ mentor }: { mentor: MentorProfile }) {
  const requests = useMyRequests();
  const home = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api<Dashboard>("/dashboard"),
  });
  if (requests.isPending || home.isPending) return <LoadingRows rows={1} />;
  if (requests.isError) {
    return <ErrorState error={requests.error} onRetry={() => requests.refetch()} />;
  }
  const open = requests.data.find((item) => item.status === "pending");
  let notice: string | null = null;
  if (home.data?.employee.my_mentor?.id === mentor.id) {
    notice = `${mentor.name} is your mentor.`;
  } else if (open?.mentor.id === mentor.id) {
    notice = `You asked ${mentor.name}. You are told when they answer.`;
  } else if (open) {
    notice = `You have an open request to ${open.mentor.name}. Cancel it on Find a mentor before you ask someone else.`;
  } else if (!mentor.accepting_requests) {
    notice = `${mentor.name} is not taking requests right now.`;
  }
  return (
    <Section
      title="Ask to be my mentor"
      description="Your mentor helps you grow, recommends learning and can see your progress if you choose to share it."
    >
      {notice ? (
        <p role="status" className="rounded-xl border bg-card p-4 text-sm">
          {notice}
        </p>
      ) : (
        <RequestForm mentor={mentor} />
      )}
    </Section>
  );
}

function RequestForm({ mentor }: { mentor: MentorProfile }) {
  const id = useId();
  const send = useSendRequest();
  const [message, setMessage] = useState("");
  const tooLong = message.length > MAX_MESSAGE;
  const error = send.error;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (tooLong) return;
    send.mutate({ mentor_id: mentor.id, message: message.trim() });
  }

  return (
    <form onSubmit={submit} noValidate className="space-y-3 rounded-xl border bg-card p-4">
      <Field data-invalid={tooLong || undefined}>
        <FieldLabel htmlFor={`${id}-message`}>Message (optional)</FieldLabel>
        <Textarea
          id={`${id}-message`}
          rows={4}
          value={message}
          aria-invalid={tooLong || undefined}
          onChange={(event) => setMessage(event.target.value)}
          placeholder="What you would like help with"
        />
        <FieldDescription>
          {mentor.name} sees this message with your name and job title.
        </FieldDescription>
        {tooLong && <FieldError>Use at most {MAX_MESSAGE} characters.</FieldError>}
      </Field>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error instanceof ApiError ? error.message : "The request could not be sent."}
        </p>
      )}
      <Button type="submit" disabled={send.isPending}>
        <Send aria-hidden /> {send.isPending ? "Sending…" : "Ask to be my mentor"}
      </Button>
    </form>
  );
}
