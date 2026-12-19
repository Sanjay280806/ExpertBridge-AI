"use client";

import { Inbox } from "lucide-react";
import { type FormEvent, useId, useState } from "react";

import { EmptyState, ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { Columns, Section } from "@/features/dashboard/section";
import { ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { DAYS, timeZones, useTimeZone } from "@/lib/time-zones";
import type { Availability, MentorProfile, MentorRequest } from "@/types/api";

import { REQUEST_STATUS } from "./parts";
import {
  AVAILABILITY,
  useAcceptRequest,
  useDeclineRequest,
  useIncomingRequests,
  useMyMentorProfile,
  useSaveMentorProfile,
} from "./queries";

const MAX_TAGS = 15;
const MAX_TAG = 50;
const MAX_BIO = 1000;
const MAX_HOURS = 100;
const MAX_REASON = 500;

/** For mentors (slice 5.8): requests to mentor someone, and your profile in the directory. */
export function MentoringView() {
  return (
    <>
      <PageHeader
        title="Mentoring"
        description="Juniors ask you to become their mentor. Accept, or decline with a reason they can read."
      />
      <Columns>
        <IncomingRequests />
        <ProfileEditor />
      </Columns>
    </>
  );
}

function IncomingRequests() {
  const requests = useIncomingRequests();
  const open = requests.data?.filter((item) => item.status === "pending") ?? [];
  const answered = requests.data?.filter((item) => item.status !== "pending") ?? [];
  return (
    <div className="space-y-10">
      <Section title="Requests to you" count={open.length} description="Oldest first.">
        {requests.isPending && <LoadingRows rows={2} />}
        {requests.isError && (
          <ErrorState error={requests.error} onRetry={() => requests.refetch()} />
        )}
        {requests.data &&
          (open.length > 0 ? (
            <ul className="space-y-4">
              {open.map((request) => (
                <RequestCard key={request.id} request={request} />
              ))}
            </ul>
          ) : (
            <EmptyState icon={Inbox} title="No open requests">
              When a junior asks you to become their mentor, it appears here and you are notified.
            </EmptyState>
          ))}
      </Section>
      {answered.length > 0 && (
        <Section title="Answered" description="Your latest answers.">
          <ul className="divide-y rounded-xl border bg-card">
            {answered.map((request) => (
              <li key={request.id} className="px-4 py-3 text-sm">
                <span className="font-medium">{request.junior.name}</span>
                <Badge variant="secondary" className="ml-2">
                  {REQUEST_STATUS[request.status]}
                </Badge>
                {request.decided_at && (
                  <span className="mt-0.5 block text-muted-foreground">
                    {formatDateTime(request.decided_at)}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </Section>
      )}
    </div>
  );
}

function RequestCard({ request }: { request: MentorRequest }) {
  const id = useId();
  const accept = useAcceptRequest();
  const decline = useDeclineRequest();
  const [declining, setDeclining] = useState(false);
  const [reason, setReason] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const name = request.junior.name;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = reason.trim();
    if (!text) return setProblem("Write why, so that they know what to do next");
    if (text.length > MAX_REASON) return setProblem(`Use at most ${MAX_REASON} characters`);
    setProblem(null);
    decline.mutate({ request, reason: text });
  }

  return (
    <li className="rounded-xl border bg-card p-4">
      <p className="font-medium">{name}</p>
      <p className="text-sm text-muted-foreground">
        {[request.junior.job_title, `asked ${formatDateTime(request.created_at)}`]
          .filter(Boolean)
          .join(" · ")}
      </p>
      {request.message && <p className="mt-2 whitespace-pre-line">“{request.message}”</p>}
      {!declining ? (
        <div className="mt-3 flex flex-wrap gap-2">
          <Button
            disabled={accept.isPending}
            onClick={() => accept.mutate(request)}
            aria-label={`Accept ${name}`}
          >
            {accept.isPending ? "Accepting…" : "Accept"}
          </Button>
          <Button
            variant="outline"
            onClick={() => setDeclining(true)}
            aria-label={`Decline ${name}`}
          >
            Decline
          </Button>
        </div>
      ) : (
        <form onSubmit={submit} noValidate className="mt-3 space-y-3">
          <Field data-invalid={!!problem || undefined}>
            <FieldLabel htmlFor={`${id}-reason`}>Reason for {name}</FieldLabel>
            <Textarea
              id={`${id}-reason`}
              rows={3}
              value={reason}
              aria-invalid={!!problem || undefined}
              onChange={(event) => setReason(event.target.value)}
            />
            <FieldDescription>Only {name} sees it, on their Find a mentor page.</FieldDescription>
            {problem && <FieldError>{problem}</FieldError>}
          </Field>
          {decline.error && (
            <p role="alert" className="text-sm text-destructive">
              {decline.error instanceof ApiError
                ? decline.error.message
                : "The answer could not be sent."}
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            <Button type="submit" variant="destructive" disabled={decline.isPending}>
              {decline.isPending ? "Declining…" : "Decline request"}
            </Button>
            <Button type="button" variant="ghost" onClick={() => setDeclining(false)}>
              Back
            </Button>
          </div>
        </form>
      )}
    </li>
  );
}

function ProfileEditor() {
  const profile = useMyMentorProfile();
  return (
    <Section
      title="Your mentor profile"
      description="What juniors see in Find a mentor. Never your email, workload or tickets."
    >
      {profile.isPending && <LoadingRows rows={4} />}
      {profile.isError && <ErrorState error={profile.error} onRetry={() => profile.refetch()} />}
      {profile.data && <ProfileForm profile={profile.data} />}
    </Section>
  );
}

type Problems = Partial<Record<"bio" | "expertise_tags" | "working_hours", string>>;

function ProfileForm({ profile }: { profile: MentorProfile }) {
  const id = useId();
  const save = useSaveMentorProfile();
  const [bio, setBio] = useState(profile.bio);
  const [tags, setTags] = useState(profile.expertise_tags.join(", "));
  const [availability, setAvailability] = useState<Availability>(profile.availability_status);
  const [hours, setHours] = useState(profile.working_hours ?? "");
  const zone = useTimeZone();
  const [hasSchedule, setHasSchedule] = useState(!!profile.schedule);
  const [schedule, setSchedule] = useState(
    profile.schedule ?? { days: [0, 1, 2, 3, 4], start: "09:00", end: "17:00", time_zone: zone },
  );
  const scheduleProblem =
    hasSchedule &&
    (schedule.days.length === 0 ||
      !schedule.start ||
      !schedule.end ||
      schedule.start === schedule.end);
  const [accepting, setAccepting] = useState(profile.accepting_requests);
  const [problems, setProblems] = useState<Problems>({});

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const list = tags
      .split(",")
      .map((tag) => tag.trim())
      .filter(Boolean);
    const found: Problems = {};
    if (bio.trim().length > MAX_BIO) found.bio = `Use at most ${MAX_BIO} characters`;
    if (list.length > MAX_TAGS) found.expertise_tags = `Use at most ${MAX_TAGS} areas`;
    else if (list.some((tag) => tag.length > MAX_TAG))
      found.expertise_tags = `Keep each area to ${MAX_TAG} characters`;
    if (hours.trim().length > MAX_HOURS)
      found.working_hours = `Use at most ${MAX_HOURS} characters`;
    setProblems(found);
    if (Object.keys(found).length > 0 || scheduleProblem) return;
    save.mutate({
      bio: bio.trim(),
      expertise_tags: list,
      availability_status: availability,
      working_hours: hours.trim() || null,
      schedule: hasSchedule ? schedule : null,
      accepting_requests: accepting,
    });
  }

  return (
    <form onSubmit={submit} noValidate className="space-y-4 rounded-xl border bg-card p-4">
      <Field data-invalid={!!problems.bio || undefined}>
        <FieldLabel htmlFor={`${id}-bio`}>About you</FieldLabel>
        <Textarea
          id={`${id}-bio`}
          rows={4}
          value={bio}
          aria-invalid={!!problems.bio || undefined}
          onChange={(event) => setBio(event.target.value)}
        />
        {problems.bio && <FieldError>{problems.bio}</FieldError>}
      </Field>
      <Field data-invalid={!!problems.expertise_tags || undefined}>
        <FieldLabel htmlFor={`${id}-tags`}>Expertise</FieldLabel>
        <Input
          id={`${id}-tags`}
          value={tags}
          aria-invalid={!!problems.expertise_tags || undefined}
          onChange={(event) => setTags(event.target.value)}
        />
        <FieldDescription>
          Separate with commas, for example “Databases and SQL, PostgreSQL”. Juniors find you by
          these words.
        </FieldDescription>
        {problems.expertise_tags && <FieldError>{problems.expertise_tags}</FieldError>}
      </Field>
      <Field>
        <FieldLabel htmlFor={`${id}-availability`}>Availability</FieldLabel>
        <NativeSelect
          id={`${id}-availability`}
          value={availability}
          onChange={(event) => setAvailability(event.target.value as Availability)}
        >
          {Object.entries(AVAILABILITY).map(([value, label]) => (
            <NativeSelectOption key={value} value={value}>
              {label}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      </Field>
      <Field data-invalid={!!problems.working_hours || undefined}>
        <FieldLabel htmlFor={`${id}-hours`}>Working hours</FieldLabel>
        <Input
          id={`${id}-hours`}
          value={hours}
          placeholder="Mon–Fri, 9:00–17:00"
          aria-invalid={!!problems.working_hours || undefined}
          onChange={(event) => setHours(event.target.value)}
        />
        <FieldDescription>In your own words, for juniors to read.</FieldDescription>
        {problems.working_hours && <FieldError>{problems.working_hours}</FieldError>}
      </Field>
      <fieldset className="space-y-3">
        <label className="flex w-fit items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="size-4 accent-primary"
            checked={hasSchedule}
            aria-describedby={`${id}-schedule-help`}
            onChange={(event) => setHasSchedule(event.target.checked)}
          />
          I have regular working hours
        </label>
        <p id={`${id}-schedule-help`} className="text-sm text-muted-foreground">
          Shown to juniors who ask for a session. If your organisation chooses so, new tickets go
          first to mentors who are at work.
        </p>
        {hasSchedule && (
          <>
            <div role="group" aria-label="Working days" className="flex flex-wrap gap-3">
              {DAYS.map((name, day) => (
                <label key={name} className="flex items-center gap-1.5 text-sm">
                  <input
                    type="checkbox"
                    className="size-4 accent-primary"
                    checked={schedule.days.includes(day)}
                    onChange={(event) =>
                      setSchedule({
                        ...schedule,
                        days: event.target.checked
                          ? [...schedule.days, day].toSorted()
                          : schedule.days.filter((item) => item !== day),
                      })
                    }
                  />
                  {name}
                </label>
              ))}
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              {(["start", "end"] as const).map((part) => (
                <Field key={part}>
                  <FieldLabel htmlFor={`${id}-${part}`}>
                    {part === "start" ? "From" : "Until"}
                  </FieldLabel>
                  <Input
                    id={`${id}-${part}`}
                    type="time"
                    value={schedule[part]}
                    onChange={(event) => setSchedule({ ...schedule, [part]: event.target.value })}
                  />
                </Field>
              ))}
            </div>
            <Field>
              <FieldLabel htmlFor={`${id}-zone`}>Time zone</FieldLabel>
              <NativeSelect
                id={`${id}-zone`}
                value={schedule.time_zone}
                onChange={(event) => setSchedule({ ...schedule, time_zone: event.target.value })}
              >
                {timeZones([schedule.time_zone]).map((name) => (
                  <NativeSelectOption key={name} value={name}>
                    {name.replaceAll("_", " ")}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            {scheduleProblem && (
              <FieldError>Choose at least one day, and two different times.</FieldError>
            )}
          </>
        )}
      </fieldset>
      <label className="flex w-fit items-center gap-2 text-sm">
        <input
          type="checkbox"
          className="size-4 accent-primary"
          checked={accepting}
          onChange={(event) => setAccepting(event.target.checked)}
        />
        I take new mentee requests
      </label>
      {save.error && (
        <p role="alert" className="text-sm text-destructive">
          {save.error instanceof ApiError ? save.error.message : "Your profile could not be saved."}
        </p>
      )}
      <Button type="submit" disabled={save.isPending}>
        {save.isPending ? "Saving…" : "Save profile"}
      </Button>
    </form>
  );
}
