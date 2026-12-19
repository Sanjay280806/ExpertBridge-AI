"use client";

import { CalendarPlus, Plus, X } from "lucide-react";
import Link from "next/link";
import { type FormEvent, useId, useState } from "react";

import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Field, FieldError, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { Section } from "@/features/dashboard/section";
import { useTickets } from "@/features/tickets/queries";
import { useT } from "@/lib/i18n";
import { scheduleText, slotFrom, useTimeZone } from "@/lib/time-zones";
import type { MentorProfile } from "@/types/api";

import { useAskForSession } from "./queries";
import { LengthField, StartField } from "./time-fields";

const MAX_TIMES = 3;

type Problems = { topic?: string; times?: string; bad?: number[] };

/** On a mentor's profile: ask for a session with one to three times (slice 7.1). */
export function AskForSession({ mentor }: { mentor: MentorProfile }) {
  const t = useT();
  return (
    <Section
      title="Ask for a session"
      description={t(
        "Choose one to three times that suit you. {name} chooses one, proposes another or declines.",
        { name: mentor.name },
      )}
    >
      <AskForm mentor={mentor} />
    </Section>
  );
}

function AskForm({ mentor }: { mentor: MentorProfile }) {
  const t = useT();
  const id = useId();
  const zone = useTimeZone();
  const ask = useAskForSession();
  const tickets = useTickets("mine", 0);
  const [topic, setTopic] = useState("");
  const [notes, setNotes] = useState("");
  const [ticketId, setTicketId] = useState("");
  const [times, setTimes] = useState([""]);
  const [minutes, setMinutes] = useState(30);
  const [problems, setProblems] = useState<Problems>({});
  // Only tickets that this mentor works on: nobody else may open them.
  const shared = (tickets.data?.items ?? []).filter(({ assigned_to }) => {
    return assigned_to?.id === mentor.id;
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const slots = times.map((time) => slotFrom(time, minutes, zone));
    const now = new Date().toISOString();
    const bad = slots.flatMap((slot, index) => (!slot || slot.start_at <= now ? [index] : []));
    const found: Problems = {};
    if (!topic.trim()) found.topic = t("Enter a topic.");
    if (bad.length > 0) Object.assign(found, { times: t("Choose a time in the future."), bad });
    setProblems(found);
    if (Object.keys(found).length > 0) return;
    ask.mutate(
      {
        mentor_id: mentor.id,
        topic: topic.trim(),
        notes: notes.trim(),
        slots: slots.filter((slot) => slot !== null),
        time_zone: zone,
        ticket_id: ticketId || null,
      },
      {
        onSuccess: () => {
          setTopic("");
          setNotes("");
          setTicketId("");
          setTimes([""]);
        },
      },
    );
  }

  return (
    <form onSubmit={submit} noValidate className="space-y-4 rounded-xl border bg-card p-4">
      {ask.error && <ErrorState error={ask.error} />}
      <Field data-invalid={!!problems.topic || undefined}>
        <FieldLabel htmlFor={`${id}-topic`}>{t("Topic")}</FieldLabel>
        <Input
          id={`${id}-topic`}
          value={topic}
          maxLength={200}
          placeholder={t("What you want to talk about")}
          aria-invalid={!!problems.topic || undefined}
          onChange={(event) => setTopic(event.target.value)}
        />
        {problems.topic && <FieldError>{problems.topic}</FieldError>}
      </Field>
      <fieldset className="space-y-3">
        <legend className="text-sm font-medium">{t("Preferred times")}</legend>
        <p className="text-sm text-muted-foreground">
          {t("Times are in {zone}. Change it in your profile.", { zone })}{" "}
          {mentor.schedule &&
            t("{name} works {hours}.", {
              name: mentor.name,
              hours: scheduleText(mentor.schedule),
            })}
        </p>
        {times.map((time, index) => (
          <div key={index} className="flex items-end gap-2">
            <div className="flex-1">
              <StartField
                id={`${id}-time-${index}`}
                label={t("Start time {number}", { number: index + 1 })}
                value={time}
                invalid={problems.bad?.includes(index)}
                onChange={(value) =>
                  setTimes(times.map((item, at) => (at === index ? value : item)))
                }
              />
            </div>
            {times.length > 1 && (
              <Button
                type="button"
                variant="ghost"
                size="icon"
                aria-label={t("Remove time {number}", { number: index + 1 })}
                onClick={() => setTimes(times.filter((_, at) => at !== index))}
              >
                <X aria-hidden />
              </Button>
            )}
          </div>
        ))}
        {problems.times && <FieldError>{problems.times}</FieldError>}
        {times.length < MAX_TIMES && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => setTimes([...times, ""])}
          >
            <Plus aria-hidden /> {t("Add another time")}
          </Button>
        )}
        <LengthField id={`${id}-length`} minutes={minutes} onChange={setMinutes} />
      </fieldset>
      {shared.length > 0 && (
        <Field>
          <FieldLabel htmlFor={`${id}-ticket`}>{t("Ticket (optional)")}</FieldLabel>
          <NativeSelect
            id={`${id}-ticket`}
            value={ticketId}
            onChange={(event) => setTicketId(event.target.value)}
          >
            <NativeSelectOption value="">{t("No ticket")}</NativeSelectOption>
            {shared.map((ticket) => (
              <NativeSelectOption key={ticket.id} value={ticket.id}>
                {ticket.ticket_number}: {ticket.title}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
      )}
      <Field>
        <FieldLabel htmlFor={`${id}-notes`}>{t("Notes (optional)")}</FieldLabel>
        <Textarea
          id={`${id}-notes`}
          rows={3}
          value={notes}
          maxLength={2000}
          onChange={(event) => setNotes(event.target.value)}
        />
      </Field>
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={ask.isPending}>
          <CalendarPlus aria-hidden /> {ask.isPending ? t("Sending…") : t("Send request")}
        </Button>
        <Link
          href="/sessions"
          className="text-sm font-medium text-primary underline-offset-4 hover:underline"
        >
          {t("Mentoring sessions")}
        </Link>
      </div>
    </form>
  );
}
