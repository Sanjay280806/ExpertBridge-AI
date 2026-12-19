"use client";

import { CalendarCheck, CalendarClock, CalendarPlus } from "lucide-react";
import Link from "next/link";
import { type FormEvent, useId, useState } from "react";
import { toast } from "sonner";

import { EmptyState, ErrorState, LoadingRows, PageHeader, Pager } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, FieldError, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useCurrentUser } from "@/features/auth/session";
import { download, errorMessage } from "@/lib/api";
import { useT } from "@/lib/i18n";
import { formatSlot, slotFrom, useTimeZone } from "@/lib/time-zones";
import type { MentoringSession, SessionAction, SessionSlot } from "@/types/api";

import { type SessionList, SESSIONS_PER_PAGE, useChangeSession, useSessions } from "./queries";
import { LengthField, StartField } from "./time-fields";

/** Your mentoring sessions, as a junior or as a mentor (slice 7.1). */
export function SessionsView() {
  const t = useT();
  const zone = useTimeZone();
  const [when, setWhen] = useState<SessionList>("upcoming");
  return (
    <>
      <PageHeader
        title="Mentoring sessions"
        description={t("Time set aside with a mentor. All times are in {zone}.", { zone })}
      />
      <div role="group" aria-label={t("Sessions")} className="mb-4 flex gap-2">
        {(["upcoming", "past"] as const).map((value) => (
          <Button
            key={value}
            variant={when === value ? "secondary" : "outline"}
            aria-pressed={when === value}
            onClick={() => setWhen(value)}
          >
            {t(value === "upcoming" ? "Upcoming" : "Past")}
          </Button>
        ))}
      </div>
      {/* The other list starts again on its first page. */}
      <Sessions key={when} when={when} />
    </>
  );
}

function Sessions({ when }: { when: SessionList }) {
  const t = useT();
  const user = useCurrentUser();
  const [offset, setOffset] = useState(0);
  const sessions = useSessions(when, offset);
  if (sessions.isPending) return <LoadingRows rows={3} />;
  if (!sessions.data) {
    return <ErrorState error={sessions.error} onRetry={() => sessions.refetch()} />;
  }
  const { items, total } = sessions.data;
  if (total === 0) {
    const asks = user.permissions.includes("mentors.request");
    return when === "past" ? (
      <EmptyState icon={CalendarCheck} title="No past sessions">
        Sessions that are over, declined or cancelled appear here.
      </EmptyState>
    ) : (
      <EmptyState
        icon={CalendarClock}
        title="No upcoming sessions"
        action={
          asks && (
            <Button asChild variant="outline">
              <Link href="/mentors">{t("Find a mentor")}</Link>
            </Button>
          )
        }
      >
        {asks
          ? t("Open a mentor’s profile and ask for a session.")
          : t("When someone asks you for a session, it appears here and you are notified.")}
      </EmptyState>
    );
  }
  return (
    <>
      <ul className="space-y-4">
        {items.map((session) => (
          <SessionCard key={session.id} session={session} />
        ))}
      </ul>
      <Pager offset={offset} limit={SESSIONS_PER_PAGE} total={total} onChange={setOffset} />
    </>
  );
}

function statusText({ status, is_over }: MentoringSession): string {
  if (is_over && status === "confirmed") return "Over";
  if (is_over && (status === "requested" || status === "proposed")) return "No answer in time";
  return {
    requested: "Waiting for an answer",
    proposed: "New time proposed",
    confirmed: "Confirmed",
    declined: "Declined",
    cancelled: "Cancelled",
  }[status];
}

function SessionCard({ session }: { session: MentoringSession }) {
  const t = useT();
  const zone = useTimeZone();
  const user = useCurrentUser();
  const [mode, setMode] = useState<SessionAction | null>(null);
  const change = useChangeSession(session.id);
  const isMentor = session.mentor.id === user.id;
  const other = isMentor ? session.junior : session.mentor;
  const can = (action: SessionAction) => session.allowed_actions.includes(action);
  const open = (action: SessionAction) => {
    change.reset();
    setMode(action);
  };
  const { start_at, end_at } = session;
  const titleId = `session-${session.id}`;
  return (
    <li aria-labelledby={titleId} className="rounded-xl border bg-card p-4">
      <div className="flex flex-wrap items-center gap-2">
        <h2 id={titleId} className="font-medium wrap-break-word">
          {session.topic}
        </h2>
        <Badge variant={session.status === "confirmed" && !session.is_over ? "default" : "outline"}>
          {t(statusText(session))}
        </Badge>
      </div>
      <p className="text-sm text-muted-foreground">
        {t(isMentor ? "Asked by {name}" : "with {name}", { name: other.name })}
        {other.job_title && ` · ${other.job_title}`}
      </p>
      {start_at && end_at ? (
        <p className="mt-2">
          {session.status === "proposed" && (
            <span className="text-muted-foreground">{t("Proposed time")}: </span>
          )}
          <time dateTime={start_at} className="font-medium">
            {formatSlot(start_at, end_at, zone)}
          </time>
        </p>
      ) : (
        <div className="mt-2 text-sm">
          <p className="text-muted-foreground">{t("Preferred times")}</p>
          <ul className="list-inside list-disc">
            {session.slots.map((slot) => (
              <li key={slot.start_at}>{formatSlot(slot.start_at, slot.end_at, zone)}</li>
            ))}
          </ul>
        </div>
      )}
      {session.location && <Place place={session.location} />}
      {session.notes && (
        <p className="mt-2 text-sm wrap-break-word whitespace-pre-line">{session.notes}</p>
      )}
      {session.ticket_id && (
        <Link
          href={`/tickets/${session.ticket_id}`}
          className="mt-2 inline-block text-sm font-medium text-primary underline-offset-4 hover:underline"
        >
          {t("About ticket {number}", { number: session.ticket_number ?? "" })}
        </Link>
      )}
      {session.response_note && (
        <p className="mt-2 text-sm wrap-break-word whitespace-pre-line">
          {t("Message: {text}", { text: session.response_note })}
        </p>
      )}
      {/* In a form, the problem is shown there. */}
      {change.error && mode === null && (
        <div className="mt-3">
          <ErrorState error={change.error} />
        </div>
      )}
      {mode === null ? (
        <div className="mt-3 flex flex-wrap gap-2 empty:hidden">
          {can("accept") && (
            <Button size="sm" onClick={() => open("accept")}>
              {t("Choose a time")}
            </Button>
          )}
          {can("confirm") && (
            <Button
              size="sm"
              disabled={change.isPending}
              onClick={() => change.mutate({ action: "confirm" })}
            >
              {t("Accept this time")}
            </Button>
          )}
          {session.status === "confirmed" && !session.is_over && (
            <Button
              size="sm"
              variant="outline"
              onClick={() =>
                download(`/mentoring-sessions/${session.id}/calendar.ics`).catch((error) =>
                  toast.error(errorMessage(error)),
                )
              }
            >
              <CalendarPlus aria-hidden /> {t("Add to calendar")}
            </Button>
          )}
          {can("set_location") && (
            <Button size="sm" variant="outline" onClick={() => open("set_location")}>
              {t("Change the place")}
            </Button>
          )}
          {can("propose") && (
            <Button size="sm" variant="outline" onClick={() => open("propose")}>
              {t("Propose another time")}
            </Button>
          )}
          {can("decline") && (
            <Button size="sm" variant="outline" onClick={() => open("decline")}>
              {t("Decline")}
            </Button>
          )}
          {can("cancel") && (
            <Button size="sm" variant="ghost" onClick={() => open("cancel")}>
              {t(session.status === "requested" ? "Cancel request" : "Cancel session")}
            </Button>
          )}
        </div>
      ) : (
        <ActionForm
          session={session}
          action={mode}
          otherName={other.name}
          change={change}
          onClose={() => setMode(null)}
        />
      )}
    </li>
  );
}

/** A web address becomes a link. Anything else, such as a room, is shown as text. */
function Place({ place }: { place: string }) {
  const t = useT();
  const isLink = /^https?:\/\/\S+$/i.test(place);
  if (!isLink) {
    return <p className="mt-1 text-sm wrap-break-word">{t("Where: {place}", { place })}</p>;
  }
  return (
    <p className="mt-1 text-sm break-all">
      {t("Where: {place}", { place: "" })}
      <a
        href={place}
        target="_blank"
        rel="noopener noreferrer"
        className="font-medium text-primary underline-offset-4 hover:underline"
      >
        {place}
      </a>
    </p>
  );
}

const SUBMIT: Record<SessionAction, string> = {
  accept: "Confirm session",
  confirm: "Accept this time",
  propose: "Send proposal",
  decline: "Decline",
  cancel: "Cancel session",
  set_location: "Save place",
};

function ActionForm({
  session,
  action,
  otherName,
  change,
  onClose,
}: {
  session: MentoringSession;
  action: SessionAction;
  otherName: string;
  change: ReturnType<typeof useChangeSession>;
  onClose: () => void;
}) {
  const t = useT();
  const id = useId();
  const zone = useTimeZone();
  // Times that are over cannot be chosen any more.
  const [openedAt] = useState(() => new Date().toISOString());
  const possible = session.slots.filter((slot) => slot.start_at > openedAt);
  const [chosen, setChosen] = useState<SessionSlot | undefined>(possible[0]);
  const [start, setStart] = useState("");
  const [minutes, setMinutes] = useState(30);
  const [note, setNote] = useState("");
  const [location, setLocation] = useState(session.location ?? "");
  const [problem, setProblem] = useState<string | null>(null);
  const hasPlace = action === "accept" || action === "propose" || action === "set_location";
  const hasNote = action === "propose" || action === "decline" || action === "cancel";

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const slot = action === "accept" ? chosen : slotFrom(start, minutes, zone);
    const needsSlot = action === "accept" || action === "propose";
    if (needsSlot && (!slot || slot.start_at <= new Date().toISOString())) {
      return setProblem(t("Choose a time in the future."));
    }
    if (action === "decline" && !note.trim()) {
      return setProblem(t("Write why, so that they know what to do next."));
    }
    setProblem(null);
    change.mutate(
      {
        action,
        ...(needsSlot && slot ? { slot } : {}),
        ...(hasNote ? { note: note.trim() } : {}),
        ...(hasPlace ? { location: location.trim() } : {}),
      },
      { onSuccess: onClose },
    );
  }

  return (
    <form onSubmit={submit} noValidate className="mt-3 space-y-3 border-t pt-3">
      {change.error && <ErrorState error={change.error} />}
      {action === "accept" && (
        <fieldset className="space-y-1">
          <legend className="text-sm font-medium">{t("Choose a time")}</legend>
          {possible.map((slot) => (
            <label key={slot.start_at} className="flex items-center gap-2 text-sm">
              <input
                type="radio"
                name={`${id}-slot`}
                className="size-4 accent-primary"
                checked={chosen?.start_at === slot.start_at}
                onChange={() => setChosen(slot)}
              />
              {formatSlot(slot.start_at, slot.end_at, zone)}
            </label>
          ))}
        </fieldset>
      )}
      {action === "propose" && (
        <div className="grid gap-3 sm:grid-cols-2">
          <StartField
            id={`${id}-start`}
            label={t("New start time")}
            value={start}
            invalid={!!problem}
            onChange={setStart}
          />
          <LengthField id={`${id}-length`} minutes={minutes} onChange={setMinutes} />
        </div>
      )}
      {hasPlace && (
        <Field>
          <FieldLabel htmlFor={`${id}-place`}>{t("Meeting link or place (optional)")}</FieldLabel>
          <Input
            id={`${id}-place`}
            value={location}
            maxLength={500}
            onChange={(event) => setLocation(event.target.value)}
          />
        </Field>
      )}
      {hasNote && (
        <Field data-invalid={(action === "decline" && !!problem) || undefined}>
          <FieldLabel htmlFor={`${id}-note`}>
            {t(action === "decline" ? "Reason for {name}" : "Message for {name} (optional)", {
              name: otherName,
            })}
          </FieldLabel>
          <Textarea
            id={`${id}-note`}
            rows={2}
            value={note}
            maxLength={1000}
            onChange={(event) => setNote(event.target.value)}
          />
        </Field>
      )}
      {problem && <FieldError>{problem}</FieldError>}
      <div className="flex flex-wrap gap-2">
        <Button
          type="submit"
          size="sm"
          variant={action === "decline" || action === "cancel" ? "destructive" : "default"}
          disabled={change.isPending || (action === "accept" && possible.length === 0)}
        >
          {change.isPending ? t("Saving…") : t(SUBMIT[action])}
        </Button>
        <Button type="button" size="sm" variant="ghost" onClick={onClose}>
          {t("Back")}
        </Button>
      </div>
    </form>
  );
}
