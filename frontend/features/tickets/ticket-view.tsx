"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import {
  Archive,
  ArrowRightLeft,
  Ban,
  Check,
  CircleCheck,
  CircleQuestionMark,
  CircleX,
  Hand,
  History,
  Lock,
  type LucideIcon,
  MessagesSquare,
  Pencil,
  Play,
  Reply as ReplyIcon,
  RotateCcw,
  SearchX,
  Send,
  Undo2,
  UserRound,
} from "lucide-react";
import Link from "next/link";
import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import { Markdown } from "@/components/markdown";
import { EmptyState, ErrorState, LoadingRows, LoadMore } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { AIAnswer } from "@/features/assistant/ai-answer";
import { HumanReviewCard, VERDICTS } from "@/features/assistant/human-review";
import { useCurrentUser } from "@/features/auth/session";
import { ConfidenceCard } from "@/features/learning-progress/parts";
import { errorMessage, isNotFound } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import type {
  AnswerReview,
  Mentor,
  ReviewLabel,
  SharedAnswer,
  SharedContext,
  Ticket,
  TicketAction,
  TicketAttachment,
  TicketEvent,
  TicketMessage,
} from "@/types/api";

import { ReviewPanel } from "./answer-review";
import { AttachmentList, FilePicker, refusedText, TicketFiles } from "./attachments";
import {
  type StatusChangeName,
  useAddNote,
  useAssignTicket,
  useChangeTicketStatus,
  useClaimTicket,
  useFollowStatus,
  useHasOpenedTicket,
  useMentors,
  useReplyToTicket,
  useResolveTicket,
  useTicket,
  uploadAll,
  useTicketAttachments,
  useTicketEvents,
  useTicketMessages,
} from "./queries";
import { EscalateDialog } from "./escalate-dialog";
import { STATUS, TicketPriorityLabel, TicketStatus } from "./ticket-list";

type UnsentText = { label: string; text: string };
const KeepUnsent = createContext<(label: string, text: string) => void>(() => {});

/**
 * The page looks for news by itself, so a ticket can disappear while someone is typing, for
 * example when another mentor claims it. What was typed then stays on the page.
 */
function useKeepUnsent(label: string, text: string) {
  const keep = useContext(KeepUnsent);
  const latest = useRef(text);
  useEffect(() => {
    latest.current = text;
  }, [text]);
  useEffect(() => () => keep(label, latest.current), [keep, label]);
}

/**
 * Puts the cursor in a field that opens after the user's own change, such as claiming: the button
 * they used is gone then. A field that opens because of someone else leaves the cursor alone.
 */
function useFocusWhenOpened(ticketId: string, fieldId: string, isOpen: boolean, isShown: boolean) {
  const hasOpened = useHasOpenedTicket(ticketId);
  const closedAt = useRef<number | null>(null);
  useEffect(() => {
    if (!isOpen) {
      closedAt.current ??= Date.now();
      return;
    }
    if (closedAt.current !== null && isShown && hasOpened(closedAt.current)) {
      document.getElementById(fieldId)?.focus({ preventScroll: true });
    }
    closedAt.current = null;
  }, [fieldId, hasOpened, isOpen, isShown]);
}

export function TicketView({ id }: { id: string }) {
  const ticket = useTicket(id);
  const { permissions } = useCurrentUser();
  const [unsent, setUnsent] = useState<UnsentText[]>([]);
  const keepUnsent = useCallback((label: string, text: string) => {
    if (!text.trim()) return;
    setUnsent((list) => [...list.filter((item) => item.label !== label), { label, text }]);
  }, []);

  if (isNotFound(ticket.error)) {
    const isMentor = permissions.includes("tickets.work");
    return (
      <div className="mx-auto max-w-lg space-y-6 pt-12">
        <h1 className="sr-only">Ticket not found</h1>
        <EmptyState
          icon={SearchX}
          title="This ticket was not found"
          action={
            <div className="flex flex-wrap justify-center gap-2">
              <Button asChild variant="outline">
                <Link href="/tickets">Go to my tickets</Link>
              </Button>
              {isMentor && (
                <Button asChild variant="outline">
                  <Link href="/queue">Go to the mentor queue</Link>
                </Button>
              )}
            </div>
          }
        >
          It is not available to you. It does not exist, you are not part of it, or another mentor
          has it now.
        </EmptyState>
        {unsent.map(({ label, text }) => (
          <UnsentField key={label} label={`${label} was not sent`} text={text}>
            Copy your text if you still need it.
          </UnsentField>
        ))}
      </div>
    );
  }
  if (ticket.isPending) return <LoadingRows rows={4} />;
  if (!ticket.data) return <ErrorState error={ticket.error} onRetry={() => ticket.refetch()} />;
  return (
    <KeepUnsent value={keepUnsent}>
      <TicketDetails ticket={ticket.data} />
    </KeepUnsent>
  );
}

/** Text that can no longer be sent, so that it can still be copied. */
function UnsentField({
  label,
  text,
  children,
}: {
  label: string;
  text: string;
  children: ReactNode;
}) {
  const id = `unsent-${label.toLowerCase().replaceAll(/[^a-z]+/g, "-")}`;
  return (
    <Field>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <Textarea
        id={id}
        rows={4}
        className="max-h-60"
        readOnly
        value={text}
        aria-describedby={`${id}-help`}
      />
      <FieldDescription id={`${id}-help`} role="alert">
        {children}
      </FieldDescription>
    </Field>
  );
}

function TicketDetails({ ticket }: { ticket: Ticket }) {
  const user = useCurrentUser();
  useFollowStatus(ticket);
  const actions = ticket.allowed_actions;
  const isOwnWaitingTicket =
    ticket.status === "open" &&
    ticket.created_by.id === user.id &&
    user.permissions.includes("tickets.work");
  return (
    <div className="grid items-start gap-x-8 gap-y-6 lg:grid-cols-[minmax(0,1fr)_16rem]">
      <header className="min-w-0">
        <p className="font-mono text-sm text-muted-foreground">{ticket.ticket_number}</p>
        <h1 className="mt-0.5 text-2xl font-semibold tracking-tight wrap-break-word">
          {ticket.title}
        </h1>
        {/* Only the employee who asked gets the ID: the conversation is private (D14). */}
        {ticket.conversation_id && (
          <Link
            href={`/assistant/${ticket.conversation_id}`}
            className="mt-1.5 inline-flex items-center gap-1.5 text-sm font-medium text-primary underline-offset-3 hover:underline"
          >
            <MessagesSquare aria-hidden className="size-4" /> Open the original conversation
          </Link>
        )}
      </header>
      <aside className="space-y-4 lg:sticky lg:top-8 lg:col-start-2 lg:row-start-2">
        {actions.includes("claim") && <ClaimButton ticket={ticket} />}
        {actions.includes("accept") && <AcceptCard ticket={ticket} />}
        {isOwnWaitingTicket && (
          <p className="rounded-xl border bg-card p-4 text-sm">
            This is your own ticket, so another mentor has to claim it.
          </p>
        )}
        <StatusNotice ticket={ticket} />
        <TicketActions ticket={ticket} />
        <dl className="grid grid-cols-2 gap-4 rounded-xl border bg-card p-4 text-sm lg:grid-cols-1">
          <Fact label="Status">
            <TicketStatus status={ticket.status} />
          </Fact>
          <Fact label="Priority">
            <TicketPriorityLabel priority={ticket.priority} />
            {ticket.priority === "urgent" && (
              <span className="mt-1 block text-xs text-muted-foreground">
                Not a guaranteed immediate response.
              </span>
            )}
          </Fact>
          <Fact label="Category">{ticket.category?.name ?? "Not chosen"}</Fact>
          {ticket.tags.length > 0 && <Fact label="Tags">{ticket.tags.join(", ")}</Fact>}
          <Fact label="Asked by">{ticket.created_by.name}</Fact>
          <Fact label="Senior mentor">
            {ticket.assigned_to?.name ?? "Nobody yet"}
            {ticket.routing_reason && (
              <span className="mt-1 block text-xs text-muted-foreground">
                {ticket.routing_reason}
              </span>
            )}
          </Fact>
          {(ticket.preferred_mentor || ticket.preferred_team) && (
            <Fact label="Preferred">
              {[ticket.preferred_mentor?.name, ticket.preferred_team?.name]
                .filter(Boolean)
                .join(", ")}
            </Fact>
          )}
          <Fact label="Created">{formatDateTime(ticket.created_at)}</Fact>
        </dl>
      </aside>

      <div className="min-w-0 space-y-6 lg:col-start-1 lg:row-start-2">
        {ticket.resolution_summary &&
          (ticket.status === "resolved" || ticket.status === "closed") && (
            <section
              aria-labelledby="resolution"
              className="rounded-xl border border-success/25 bg-success-soft p-4"
            >
              <h2 id="resolution" className="flex items-center gap-1.5 font-semibold text-success">
                <CircleCheck aria-hidden className="size-4" /> Resolution
              </h2>
              <p className="mt-0.5 mb-2 text-xs text-muted-foreground">
                Written by {ticket.assigned_to?.name ?? "a senior mentor"}
                {ticket.resolved_at && `, ${formatDateTime(ticket.resolved_at)}`}
              </p>
              <Markdown keepLines>{ticket.resolution_summary}</Markdown>
            </section>
          )}

        {ticket.created_by.id === user.id && (
          <ConfidenceCard
            subjectType="ticket"
            subjectId={ticket.id}
            finished={ticket.status === "resolved" || ticket.status === "closed"}
          />
        )}

        <section aria-labelledby="request" className="rounded-xl border bg-card p-4">
          <h2 id="request" className="mb-2 text-sm font-medium text-muted-foreground">
            What {ticket.created_by.name} needs
          </h2>
          <Markdown keepLines>{ticket.description}</Markdown>
          <Details ticket={ticket} />
        </section>

        <TicketFiles ticket={ticket} />

        {ticket.shared_context && (
          <SharedConversation ticket={ticket} context={ticket.shared_context} />
        )}

        <Replies ticket={ticket} />
        <Activity ticket={ticket} />
      </div>
    </div>
  );
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="mb-0.5 text-xs text-muted-foreground">{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

/** The optional parts of the escalation form, only when they were filled in. */
function Details({ ticket }: { ticket: Ticket }) {
  const parts: [string, string | null][] = [
    ["Why it is urgent", ticket.urgent_reason],
    ["What was tried", ticket.attempted_steps],
    ["What should happen", ticket.expected_outcome],
  ];
  const filled = parts.filter(([, text]) => text);
  if (filled.length === 0) return null;
  return (
    <dl className="mt-4 space-y-3 border-t pt-3">
      {filled.map(([name, text]) => (
        <div key={name}>
          <dt className="text-sm font-medium text-muted-foreground">{name}</dt>
          <dd className="mt-0.5 wrap-break-word whitespace-pre-wrap">{text}</dd>
        </div>
      ))}
    </dl>
  );
}

function SharedConversation({ ticket, context }: { ticket: Ticket; context: SharedContext }) {
  const canReview = ticket.allowed_actions.includes("review_answer");
  return (
    <section aria-labelledby="shared" className="space-y-3">
      <div>
        <h2 id="shared" className="font-semibold">
          Shared from the AI conversation
        </h2>
        <p className="text-sm text-muted-foreground">
          Only the messages chosen when the ticket was created, copied then. They cannot be changed,
          and the rest of the conversation stays private.
        </p>
      </div>
      {context.messages.map((message, index) => {
        const question = context.messages
          .slice(0, index)
          .findLast((earlier) => earlier.sender_type === "user")?.content;
        return message.answer ? (
          <ReviewedAnswer
            key={message.id ?? index}
            ticket={ticket}
            messageId={message.id}
            answer={message.answer}
            label={message.review_label}
            question={question}
            canReview={canReview}
          />
        ) : (
          <div key={message.id ?? index} className="rounded-xl bg-secondary px-4 py-2.5">
            <p className="text-xs text-muted-foreground">Question to the AI</p>
            <p className="mt-1 wrap-break-word whitespace-pre-wrap">{message.content}</p>
          </div>
        );
      })}
    </section>
  );
}

type ReviewedAnswerProps = {
  ticket: Ticket;
  messageId: string | null;
  answer: SharedAnswer;
  label: ReviewLabel | null;
  question?: string;
  canReview: boolean;
};

/**
 * A shared AI answer exactly as it was copied, with its calculated label. Mentors' reviews follow
 * it, clearly apart, and the assigned mentor gets the review panel (slice 3.7).
 */
function ReviewedAnswer({
  ticket,
  messageId,
  answer,
  label,
  question,
  canReview,
}: ReviewedAnswerProps) {
  // Newest first, so the first one is the review that counts.
  const reviews = messageId
    ? ticket.answer_reviews.filter((review) => review.message_id === messageId)
    : [];
  const [latest, ...earlier] = reviews;
  // A review that is being written stays, also when the ticket changes in the meantime.
  const [isStarted, setIsStarted] = useState(false);
  return (
    <div className="space-y-2">
      <AIAnswer answer={answer} question={question} reviewLabel={label} />
      {latest && (
        <div className="ml-4 space-y-2 sm:ml-8">
          <HumanReviewCard review={{ ...latest, reviewer: latest.reviewer.name }} />
          {earlier.length > 0 && <EarlierReviews reviews={earlier} />}
        </div>
      )}
      {(canReview || isStarted) && messageId && (
        <div onChange={() => setIsStarted(true)}>
          <ReviewPanel ticket={ticket} messageId={messageId} answer={answer} latest={latest} />
        </div>
      )}
    </div>
  );
}

/** Every review is kept. Older ones are listed briefly; the latest one counts. */
function EarlierReviews({ reviews }: { reviews: AnswerReview[] }) {
  return (
    <details className="rounded-lg border bg-card px-3 py-2 text-sm">
      <summary className="cursor-pointer font-medium">
        {reviews.length === 1 ? "1 earlier review" : `${reviews.length} earlier reviews`}
      </summary>
      <ol className="mt-2 space-y-1">
        {reviews.map((review) => (
          <li key={review.id} className="wrap-break-word">
            {VERDICTS[review.verdict].label} · {review.reviewer.name} ·{" "}
            <time dateTime={review.created_at} className="text-muted-foreground">
              {formatDateTime(review.created_at)}
            </time>
          </li>
        ))}
      </ol>
    </details>
  );
}

function noRepliesText({ status, created_by, assigned_to }: Ticket, userId: string): string {
  const isOwn = created_by.id === userId;
  if (status === "resolved" || status === "closed") {
    return "The ticket was resolved without a separate reply.";
  }
  if (status === "cancelled" || status === "rejected") return "No replies were written.";
  if (status === "draft") return "This is a draft. Send it, and a senior mentor can reply here.";
  if (status === "open") {
    return isOwn
      ? "A senior mentor will reply here after claiming the ticket. You can add details in the meantime."
      : "Claim the ticket to write the first reply.";
  }
  return isOwn
    ? `${assigned_to?.name ?? "A senior mentor"} has your ticket and will reply here. New replies appear by themselves.`
    : "Write the first reply below.";
}

function Replies({ ticket }: { ticket: Ticket }) {
  const user = useCurrentUser();
  const messages = useTicketMessages(ticket);
  const attachments = useTicketAttachments(ticket.id, ticket.status);
  const filesOf = (message: TicketMessage) =>
    attachments.data?.filter((item) => item.message_id === message.id) ?? [];
  // Whoever may write notes also receives them. The API never sends a note to anyone else.
  const withNotes = ticket.allowed_actions.includes("note");

  return (
    <section aria-labelledby="replies" className="space-y-3">
      <h2 id="replies" className="font-semibold">
        {withNotes ? "Replies and internal notes" : "Replies"}
      </h2>
      {messages.isPending ? (
        <LoadingRows rows={2} />
      ) : !messages.data ? (
        <ErrorState error={messages.error} onRetry={() => messages.refetch()} />
      ) : messages.data.length === 0 ? (
        <EmptyState icon={MessagesSquare} title="No replies yet">
          {noRepliesText(ticket, user.id)}
        </EmptyState>
      ) : (
        <>
          <LoadMore list={messages} label="Show older replies" />
          <ol className="space-y-3">
            {messages.data.map((message) =>
              message.visibility === "internal" ? (
                <InternalNote key={message.id} message={message} ticket={ticket} />
              ) : (
                <Reply
                  key={message.id}
                  message={message}
                  ticket={ticket}
                  files={filesOf(message)}
                />
              ),
            )}
          </ol>
        </>
      )}
      <Composer ticket={ticket} />
    </section>
  );
}

/** A note between mentors. It looks different from a reply and always says who cannot see it. */
function InternalNote({ message, ticket }: { message: TicketMessage; ticket: Ticket }) {
  const user = useCurrentUser();
  return (
    <li className="rounded-xl border border-dashed border-foreground/30 bg-muted px-4 py-3">
      <div className="mb-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
        <Lock aria-hidden className="size-4 text-muted-foreground" />
        <span className="font-semibold">{message.sender.name}</span>
        {message.sender.id === user.id && <span className="text-muted-foreground">(you)</span>}
        {/* May wrap: with a long name the label is wider than a phone screen. */}
        <Badge variant="outline" className="h-auto bg-card whitespace-normal">
          Internal note — not visible to {ticket.created_by.name}
        </Badge>
        <time dateTime={message.created_at} className="ml-auto text-xs text-muted-foreground">
          {formatDateTime(message.created_at)}
        </time>
      </div>
      <Markdown keepLines>{message.body}</Markdown>
    </li>
  );
}

type Mode = "reply" | "note";

/**
 * Where replies and notes are written. Mentors on the ticket choose between a reply to the
 * employee and an internal note; everyone else gets the reply form only.
 */
function Composer({ ticket }: { ticket: Ticket }) {
  const actions = ticket.allowed_actions;
  const canReply = actions.includes("reply");
  const canNote = actions.includes("note");
  const [choice, setChoice] = useState<Mode>("reply");
  const [noteStarted, setNoteStarted] = useState(false);
  // When replies open up, for example after claiming from the queue, a note that is being written
  // stays in view. Switching on its own would put the cursor in the reply to the employee.
  const [couldReply, setCouldReply] = useState(canReply);
  if (couldReply !== canReply) {
    setCouldReply(canReply);
    if (canReply && noteStarted) setChoice("note");
  }
  const mode: Mode = !canNote ? "reply" : !canReply ? "note" : choice;

  // After claiming, keyboard users continue in the form shown: the note here, or the reply.
  useFocusWhenOpened(ticket.id, "note", canReply, mode === "note");

  const replyForm = (
    <ReplyForm
      ticketId={ticket.id}
      canReply={canReply}
      canAttach={actions.includes("attach")}
      shown={mode === "reply"}
    />
  );
  if (!canNote) return replyForm;
  const asker = ticket.created_by.name;
  return (
    <div className="space-y-3">
      {canReply && (
        <fieldset>
          <legend className="sr-only">Write a reply or an internal note</legend>
          <div className="inline-flex flex-wrap gap-1 rounded-lg border bg-muted p-1">
            <ModeOption
              name={`compose-${ticket.id}`}
              value="reply"
              checked={mode === "reply"}
              onSelect={setChoice}
              icon={ReplyIcon}
            >
              Reply to {asker}
            </ModeOption>
            <ModeOption
              name={`compose-${ticket.id}`}
              value="note"
              checked={mode === "note"}
              onSelect={setChoice}
              icon={Lock}
            >
              Internal note
            </ModeOption>
          </div>
        </fieldset>
      )}
      {/* Both forms stay on the page, so switching never loses what was typed. A reply that could
          no longer be sent stays visible too. */}
      <div hidden={canReply && mode !== "reply"}>{replyForm}</div>
      <div hidden={mode !== "note"}>
        <NoteForm ticket={ticket} onStarted={setNoteStarted} />
      </div>
    </div>
  );
}

function ModeOption({
  name,
  value,
  checked,
  onSelect,
  icon: Icon,
  children,
}: {
  name: string;
  value: Mode;
  checked: boolean;
  onSelect: (mode: Mode) => void;
  icon: LucideIcon;
  children: ReactNode;
}) {
  return (
    <label
      className={cn(
        "flex cursor-pointer items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium has-focus-visible:ring-[3px] has-focus-visible:ring-ring/50",
        checked ? "bg-card shadow-xs" : "text-muted-foreground hover:text-foreground",
      )}
    >
      <input
        type="radio"
        name={name}
        value={value}
        checked={checked}
        onChange={() => onSelect(value)}
        className="sr-only"
      />
      <Icon aria-hidden className="size-4" /> {children}
    </label>
  );
}

const noteSchema = z.object({
  text: z
    .string()
    .trim()
    .min(1, "Write a note first")
    .max(5000, "Keep the note under 5000 characters"),
});

type NoteFormProps = {
  ticket: Ticket;
  /** Told whether the field holds text, so the composer keeps an unsent note in view. */
  onStarted: (started: boolean) => void;
};

/** Text only: notes have no files, so nothing about them can reach the employee. */
function NoteForm({ ticket, onStarted }: NoteFormProps) {
  const note = useAddNote(ticket.id);
  const form = useForm({ resolver: zodResolver(noteSchema), defaultValues: { text: "" } });
  const error = form.formState.errors.text;
  const text = useWatch({ control: form.control, name: "text" });
  const started = Boolean(text.trim());
  useEffect(() => onStarted(started), [started, onStarted]);
  useKeepUnsent("Your internal note", text);
  return (
    <form
      noValidate
      onSubmit={form.handleSubmit(async (values) => {
        const saved = await note.mutateAsync(values.text).catch(() => null); // Shown below.
        if (saved) form.reset();
      })}
    >
      <FieldGroup className="gap-3">
        <Field data-invalid={!!error}>
          <FieldLabel htmlFor="note">
            <Lock aria-hidden className="size-4" /> Your internal note
          </FieldLabel>
          <Textarea
            id="note"
            rows={4}
            className="max-h-96 border-dashed bg-muted"
            readOnly={note.isPending}
            aria-invalid={!!error}
            aria-describedby="note-help note-error"
            {...form.register("text")}
          />
          <FieldDescription id="note-help">
            Only mentors can see internal notes. {ticket.created_by.name} never sees them, nor that
            they exist. Markdown and code blocks supported.
          </FieldDescription>
          <FieldError id="note-error" errors={[error]} />
        </Field>
        {note.error ? <ErrorState error={note.error} /> : null}
        <Button type="submit" variant="outline" className="w-fit" disabled={note.isPending}>
          <Lock aria-hidden /> {note.isPending ? "Adding…" : "Add internal note"}
        </Button>
      </FieldGroup>
    </form>
  );
}

type ReplyProps = { message: TicketMessage; ticket: Ticket; files: TicketAttachment[] };

function Reply({ message, ticket, files }: ReplyProps) {
  const user = useCurrentUser();
  const fromMentor = message.sender.id !== ticket.created_by.id;
  return (
    <li
      className={cn(
        "rounded-xl border px-4 py-3",
        fromMentor ? "border-person/20 bg-person-soft" : "bg-card",
      )}
    >
      <div className="mb-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
        <UserRound aria-hidden className={cn("size-4", fromMentor && "text-person")} />
        <span className="font-semibold">{message.sender.name}</span>
        {message.sender.id === user.id && <span className="text-muted-foreground">(you)</span>}
        {fromMentor && (
          <Badge variant="outline" className="border-person/30 text-person">
            Senior mentor
          </Badge>
        )}
        <time dateTime={message.created_at} className="ml-auto text-xs text-muted-foreground">
          {formatDateTime(message.created_at)}
        </time>
      </div>
      <Markdown keepLines>{message.body}</Markdown>
      <AttachmentList
        ticketId={ticket.id}
        items={files}
        label={`Files from ${message.sender.name}`}
      />
    </li>
  );
}

const replySchema = z.object({
  text: z
    .string()
    .trim()
    .min(1, "Write a reply first")
    .max(5000, "Keep the reply under 5000 characters"),
});

type ReplyFormProps = {
  ticketId: string;
  canReply: boolean;
  canAttach: boolean;
  /** False while a mentor writes an internal note instead. */
  shown?: boolean;
};

function ReplyForm({ ticketId, canReply, canAttach, shown = true }: ReplyFormProps) {
  const reply = useReplyToTicket(ticketId);
  const queryClient = useQueryClient();
  const [files, setFiles] = useState<File[]>([]);
  const [refused, setRefused] = useState("");
  const [uploading, setUploading] = useState(false);
  const busy = reply.isPending || uploading;
  const form = useForm({ resolver: zodResolver(replySchema), defaultValues: { text: "" } });
  const error = form.formState.errors.text;
  const draft = useWatch({ control: form.control, name: "text" });

  // Not when the reply is hidden behind a note that is still being written.
  useFocusWhenOpened(ticketId, "reply", canReply, shown);
  useKeepUnsent("Your reply", draft);

  if (!canReply) {
    // The ticket was closed while someone was still writing, so the text must not just vanish.
    if (!draft.trim()) return null;
    return (
      <UnsentField label="Your reply was not sent" text={draft}>
        Replies to this ticket are closed. Copy your text if you still need it.
      </UnsentField>
    );
  }
  return (
    <form
      noValidate
      onSubmit={form.handleSubmit(async (values) => {
        setRefused("");
        const message = await reply.mutateAsync(values.text).catch(() => null); // Shown below.
        if (!message) return;
        form.reset();
        if (files.length === 0) return;
        // The reply is sent first, so the files can belong to it.
        setUploading(true);
        try {
          const failed = await uploadAll(ticketId, files, message.id);
          setFiles([]);
          if (failed.length) setRefused(`The reply was sent. ${refusedText(failed)}`);
        } catch (error) {
          setRefused(errorMessage(error));
        } finally {
          setUploading(false);
          await queryClient.invalidateQueries({ queryKey: ["tickets", ticketId] });
        }
      })}
    >
      <FieldGroup className="gap-3">
        <Field data-invalid={!!error}>
          <FieldLabel htmlFor="reply">Your reply</FieldLabel>
          <Textarea
            id="reply"
            rows={4}
            className="max-h-96"
            readOnly={busy}
            aria-invalid={!!error}
            aria-describedby="reply-help reply-error"
            {...form.register("text")}
          />
          <FieldDescription id="reply-help">
            Markdown and code blocks supported. Put three backticks (```) on the lines before and
            after code to keep its layout.
          </FieldDescription>
          <FieldError id="reply-error" errors={[error]} />
        </Field>
        {canAttach && (
          <FilePicker
            id="reply-files"
            label="Files (optional)"
            files={files}
            onChange={setFiles}
            disabled={busy}
          />
        )}
        {reply.error && <ErrorState error={reply.error} />}
        {refused && (
          <p role="alert" className="text-sm text-destructive">
            {refused}
          </p>
        )}
        <Button type="submit" className="w-fit" disabled={busy}>
          {reply.isPending ? "Sending…" : uploading ? "Adding files…" : "Send reply"}
        </Button>
      </FieldGroup>
    </form>
  );
}

/** A routed or assigned ticket waits for its mentor to take it on, or give it back. */
function AcceptCard({ ticket }: { ticket: Ticket }) {
  const accept = useChangeTicketStatus(ticket.id, "accept");
  return (
    <div className="rounded-xl border border-person/20 bg-person-soft p-4">
      <p className="mb-3 text-sm">
        This ticket was given to you. Accept it to start helping {ticket.created_by.name}, or
        decline it so it goes back to the queue.
      </p>
      <Button
        className="w-full"
        disabled={accept.isPending}
        onClick={() => accept.mutate(undefined)}
      >
        <Check aria-hidden /> Accept ticket
      </Button>
      {accept.error ? <ErrorState error={accept.error} /> : null}
    </div>
  );
}

/** Gives a ticket from the queue to a mentor, or passes your own ticket on. */
function AssignDialog({ ticket }: { ticket: Ticket }) {
  const user = useCurrentUser();
  const [open, setOpen] = useState(false);
  const [mentorId, setMentorId] = useState("");
  const [reason, setReason] = useState("");
  const [missing, setMissing] = useState(false);
  const mentors = useMentors(open);
  const assign = useAssignTicket(ticket.id);
  useReportOpen("assign", open);
  useKeepUnsent("Your note for the timeline", assign.isPending ? "" : reason);
  const mine = ticket.assigned_to?.id === user.id;
  const choices = (mentors.data ?? []).filter(
    ({ id }) => id !== user.id && id !== ticket.created_by.id,
  );
  const reset = () => {
    setMentorId("");
    setReason("");
    setMissing(false);
    assign.reset();
  };
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) reset();
      }}
    >
      <DialogTrigger asChild>
        <Button variant="outline" className="w-full">
          <ArrowRightLeft aria-hidden /> {mine ? "Pass to another mentor" : "Assign to a mentor"}
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {mine ? `Pass ${ticket.ticket_number} on` : `Assign ${ticket.ticket_number}`}
          </DialogTitle>
          <DialogDescription>
            The mentor you choose accepts or declines it.
            {mine ? " You will no longer see this ticket." : ""}
          </DialogDescription>
        </DialogHeader>
        <form
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            if (!mentorId) {
              setMissing(true);
              return;
            }
            assign.mutate(
              { mentor_id: mentorId, ...(reason.trim() ? { reason: reason.trim() } : {}) },
              { onSuccess: () => setOpen(false) },
            );
          }}
        >
          <FieldGroup>
            {assign.error ? <ErrorState error={assign.error} /> : null}
            {mentors.error ? <ErrorState error={mentors.error} /> : null}
            <Field data-invalid={missing}>
              <FieldLabel htmlFor="assign-mentor">Senior mentor</FieldLabel>
              <NativeSelect
                id="assign-mentor"
                value={mentorId}
                aria-invalid={missing}
                aria-describedby="assign-mentor-error"
                onChange={(event) => {
                  setMentorId(event.target.value);
                  setMissing(false);
                }}
              >
                <NativeSelectOption value="">Choose a mentor</NativeSelectOption>
                {choices.map((mentor) => (
                  <NativeSelectOption key={mentor.id} value={mentor.id}>
                    {mentorChoice(mentor)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
              <FieldError
                id="assign-mentor-error"
                errors={missing ? [{ message: "Choose a mentor" }] : []}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="assign-reason">Note for the timeline (optional)</FieldLabel>
              <Textarea
                id="assign-reason"
                rows={3}
                maxLength={1000}
                value={reason}
                onChange={(event) => setReason(event.target.value)}
              />
            </Field>
            <Button type="submit" className="w-fit" disabled={assign.isPending}>
              {assign.isPending ? "Assigning…" : "Assign"}
            </Button>
          </FieldGroup>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function mentorChoice(mentor: Mentor): string {
  const expertise = mentor.expertise_tags.slice(0, 3).join(", ");
  const state =
    !mentor.accepting_requests || mentor.availability_status === "away"
      ? " (not taking requests)"
      : mentor.availability_status === "busy"
        ? " (busy)"
        : "";
  return `${mentor.name}${expertise ? `: ${expertise}` : ""}${state}`;
}

function ClaimButton({ ticket }: { ticket: Ticket }) {
  const claim = useClaimTicket(ticket.id);
  return (
    <div className="rounded-xl border border-person/20 bg-person-soft p-4">
      <p className="mb-3 text-sm">
        Nobody is helping {ticket.created_by.name} yet. After you claim the ticket, only you can
        answer it.
      </p>
      <Button className="w-full" disabled={claim.isPending} onClick={() => claim.mutate()}>
        <Hand aria-hidden /> Claim this ticket
      </Button>
    </div>
  );
}

const OpenDialog = createContext<(action: TicketAction | null) => void>(() => {});

/**
 * An open dialog stays when its change is no longer possible, because someone may be typing in it.
 * Sending it then says why it was refused.
 */
function useReportOpen(action: TicketAction, open: boolean) {
  const report = useContext(OpenDialog);
  useEffect(() => {
    if (!open) return;
    report(action);
    return () => report(null);
  }, [action, open, report]);
}

/** The buttons for the changes the user may make now. The backend decides which ones those are. */
function TicketActions({ ticket }: { ticket: Ticket }) {
  const asker = ticket.created_by.name;
  const [openDialog, setOpenDialog] = useState<TicketAction | null>(null);
  const actions = openDialog ? [...ticket.allowed_actions, openDialog] : ticket.allowed_actions;
  const buttons = [
    actions.includes("submit") && <SubmitButton key="submit" ticket={ticket} />,
    actions.includes("edit") && (
      <EscalateDialog key="edit" label="Edit draft" variant="outline" icon={Pencil} edit={ticket} />
    ),
    actions.includes("decline") && (
      <ChangeDialog
        key="decline"
        ticket={ticket}
        name="decline"
        icon={Undo2}
        trigger="Decline"
        title={`Decline ${ticket.ticket_number}`}
        description={`The ticket goes back to the queue, where another senior mentor can claim it. ${asker} sees your reason.`}
        label="Why can you not take it?"
        submit="Decline ticket"
      />
    ),
    actions.includes("assign") && <AssignDialog key="assign" ticket={ticket} />,
    actions.includes("resolve") && <ResolveDialog key="resolve" ticket={ticket} />,
    actions.includes("request_information") && (
      <ChangeDialog
        key="request_information"
        ticket={ticket}
        name="request_information"
        icon={CircleQuestionMark}
        trigger="Ask for information"
        title={`Ask ${asker} for information`}
        description={`Your question is posted as a reply. The ticket then waits for ${asker}'s answer, and goes back to you when they reply.`}
        label="What do you need to know?"
        submit="Send question"
        maxLength={5000}
      />
    ),
    actions.includes("resume") && <ResumeButton key="resume" ticket={ticket} />,
    actions.includes("close") && <CloseButton key="close" ticket={ticket} />,
    actions.includes("reopen") && (
      <ChangeDialog
        key="reopen"
        ticket={ticket}
        name="reopen"
        icon={RotateCcw}
        trigger="Reopen ticket"
        title={`Reopen ${ticket.ticket_number}`}
        description="The ticket goes back to the same senior mentor, or to the queue if they are not available."
        label="Why does it need more work?"
        submit="Reopen ticket"
      />
    ),
    actions.includes("reject") && (
      <ChangeDialog
        key="reject"
        ticket={ticket}
        name="reject"
        icon={Ban}
        trigger="Reject ticket"
        title={`Reject ${ticket.ticket_number}`}
        description={`${asker} sees your reason. Say where they can get help instead.`}
        label="Reason"
        submit="Reject ticket"
        destructive
      />
    ),
    actions.includes("cancel") && (
      <ChangeDialog
        key="cancel"
        ticket={ticket}
        name="cancel"
        icon={CircleX}
        trigger="Cancel ticket"
        title={`Cancel ${ticket.ticket_number}?`}
        description="Use this when you no longer need help. A cancelled ticket cannot be opened again."
        label="Reason (optional)"
        submit="Cancel ticket"
        dismiss="Keep ticket"
        optional
        destructive
      />
    ),
  ].filter(Boolean);
  if (buttons.length === 0) return null;
  return (
    <div role="group" aria-label="Ticket actions" className="flex flex-col gap-2">
      <OpenDialog value={setOpenDialog}>{buttons}</OpenDialog>
    </div>
  );
}

/** Says what happens next, so nobody waits without knowing why. */
function StatusNotice({ ticket }: { ticket: Ticket }) {
  const user = useCurrentUser();
  const events = useTicketEvents(ticket);
  const isOwn = ticket.created_by.id === user.id;
  const last = events.data?.findLast((event) => event.to_status === ticket.status);
  const mentor = ticket.assigned_to?.name ?? "The senior mentor";

  let text: string;
  if (ticket.status === "assigned" && isOwn) {
    text = `${mentor} has been asked to take this ticket. You can add details while you wait.`;
  } else if (ticket.status === "draft") {
    text = "This is a draft. Only you can see it. Send it when it is ready.";
  } else if (ticket.status === "waiting_for_employee") {
    text = isOwn
      ? `${mentor} needs more information. Answer with a reply, and the ticket goes back to them.`
      : `Waiting for ${ticket.created_by.name} to answer your question.`;
  } else if (ticket.status === "closed") {
    text = "This ticket is closed. Reopen it if the problem comes back.";
  } else if (ticket.status === "cancelled") {
    text = `${last?.actor?.name ?? ticket.created_by.name} cancelled this ticket.`;
  } else if (ticket.status === "rejected") {
    text = `${last?.actor?.name ?? "A senior mentor"} rejected this ticket.`;
  } else {
    return null;
  }
  return (
    <div role="status" className="rounded-xl border bg-card p-4 text-sm">
      <p>{text}</p>
      {last?.reason && (
        <p className="mt-2 wrap-break-word whitespace-pre-wrap text-muted-foreground">
          Reason: {last.reason}
        </p>
      )}
    </div>
  );
}

function ResolveDialog({ ticket }: { ticket: Ticket }) {
  const resolve = useResolveTicket(ticket.id);
  return (
    <TextDialog
      mutation={{
        // The summary is required, so the form never sends it empty.
        mutate: (text, options) => resolve.mutate(text ?? "", options),
        isPending: resolve.isPending,
        error: resolve.error,
      }}
      action="resolve"
      icon={CircleCheck}
      trigger="Resolve ticket"
      title={`Resolve ${ticket.ticket_number}`}
      description={`${ticket.created_by.name} sees this summary at the top of the ticket. Replies are closed afterwards.`}
      label="Summary of the solution"
      submit="Resolve ticket"
      id="resolution-summary"
      minimumText="Write a short summary of the solution"
      maxLength={5000}
      primary
    />
  );
}

function ChangeDialog({
  ticket,
  name,
  ...props
}: Omit<TextDialogProps, "mutation" | "id" | "action"> & {
  ticket: Ticket;
  name: StatusChangeName;
}) {
  const change = useChangeTicketStatus(ticket.id, name);
  return <TextDialog mutation={change} action={name} id={`${name}-text`} {...props} />;
}

function SubmitButton({ ticket }: { ticket: Ticket }) {
  const submit = useChangeTicketStatus(ticket.id, "submit");
  return (
    <>
      <Button disabled={submit.isPending} onClick={() => submit.mutate(undefined)}>
        <Send aria-hidden /> Send ticket
      </Button>
      {submit.error ? <ErrorState error={submit.error} /> : null}
    </>
  );
}

function ResumeButton({ ticket }: { ticket: Ticket }) {
  const resume = useChangeTicketStatus(ticket.id, "resume");
  return (
    <Button variant="outline" disabled={resume.isPending} onClick={() => resume.mutate(undefined)}>
      <Play aria-hidden /> Continue without an answer
    </Button>
  );
}

function CloseButton({ ticket }: { ticket: Ticket }) {
  const close = useChangeTicketStatus(ticket.id, "close");
  return (
    <>
      <Button disabled={close.isPending} onClick={() => close.mutate(undefined)}>
        <Archive aria-hidden /> Close ticket
      </Button>
      {close.error && <ErrorState error={close.error} />}
    </>
  );
}

type TextDialogProps = {
  mutation: {
    mutate: (text: string | undefined, options: { onSuccess: () => void }) => void;
    isPending: boolean;
    error: unknown;
  };
  action: TicketAction;
  icon: LucideIcon;
  trigger: string;
  title: string;
  description: string;
  label: string;
  submit: string;
  id: string;
  /** The button that closes the dialog without a change. */
  dismiss?: string;
  optional?: boolean;
  minimumText?: string;
  maxLength?: number;
  /** The main action of the page gets the filled button. */
  primary?: boolean;
  destructive?: boolean;
};

/** A change that needs a text: a summary, a question or a reason. */
function TextDialog({
  mutation,
  action,
  icon: Icon,
  trigger,
  title,
  description,
  label,
  submit,
  id,
  dismiss = "Cancel",
  optional = false,
  minimumText = "Write at least 3 characters",
  maxLength = 1000,
  primary = false,
  destructive = false,
}: TextDialogProps) {
  const [open, setOpen] = useState(false);
  const tooLong = `Keep the text under ${maxLength} characters`;
  const schema = z.object({
    text: optional
      ? z.string().trim().max(maxLength, tooLong)
      : z.string().trim().min(3, minimumText).max(maxLength, tooLong),
  });
  const form = useForm({ resolver: zodResolver(schema), defaultValues: { text: "" } });
  const error = form.formState.errors.text;
  const text = useWatch({ control: form.control, name: "text" });
  const isDone = useRef(false);
  useReportOpen(action, open);
  // Not while it is being sent: rejecting a ticket, for example, also takes it off this page.
  useKeepUnsent(`Your text for “${submit}”`, mutation.isPending ? "" : text);

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) form.reset();
      }}
    >
      <DialogTrigger asChild>
        <Button
          variant={primary ? "default" : destructive ? "destructive" : "outline"}
          className="w-full"
        >
          <Icon aria-hidden /> {trigger}
        </Button>
      </DialogTrigger>
      <DialogContent
        className="max-h-[calc(100dvh-2rem)] overflow-y-auto p-5 sm:max-w-lg"
        onCloseAutoFocus={(event) => {
          // After reopening, its button is gone, so keyboard users continue in the reply.
          const reopened = isDone.current && action === "reopen";
          const reply = reopened ? document.getElementById("reply") : null;
          if (!reply) return;
          event.preventDefault();
          reply.focus({ preventScroll: true });
        }}
      >
        <DialogHeader>
          <DialogTitle className="text-lg">{title}</DialogTitle>
          <DialogDescription>{description}</DialogDescription>
        </DialogHeader>
        <form
          noValidate
          onSubmit={(event) =>
            void form.handleSubmit((values) =>
              mutation.mutate(values.text || undefined, {
                onSuccess: () => {
                  isDone.current = true;
                  setOpen(false);
                  form.reset();
                },
              }),
            )(event)
          }
        >
          <FieldGroup>
            {mutation.error ? <ErrorState error={mutation.error} /> : null}
            <Field data-invalid={!!error}>
              <FieldLabel htmlFor={id}>{label}</FieldLabel>
              <Textarea
                id={id}
                rows={5}
                className="max-h-60"
                aria-invalid={!!error}
                aria-describedby={`${id}-error`}
                {...form.register("text")}
              />
              <FieldError id={`${id}-error`} errors={[error]} />
            </Field>
            <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
              <Button type="button" variant="outline" onClick={() => setOpen(false)}>
                {dismiss}
              </Button>
              <Button
                type="submit"
                variant={destructive ? "destructive" : "default"}
                disabled={mutation.isPending}
              >
                {mutation.isPending ? "Saving…" : submit}
              </Button>
            </div>
          </FieldGroup>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function eventText(event: TicketEvent): string {
  if (event.kind === "created") return "created the ticket";
  if (event.kind === "answer_reviewed") {
    const verdict = event.verdict ? VERDICTS[event.verdict].label.toLowerCase() : "";
    return verdict ? `reviewed the AI answer: ${verdict}` : "reviewed the AI answer";
  }
  if (event.kind === "attachment_added") return `added the file ${event.file_name ?? ""}`;
  if (event.kind === "assigned") {
    return event.mentor
      ? `assigned the ticket to ${event.mentor.name}`
      : "returned the ticket to the queue";
  }
  const to = event.to_status ? STATUS[event.to_status].label.toLowerCase() : "";
  return `changed the status to ${to}`;
}

/** Every change on the ticket, oldest first, with who made it. */
function Activity({ ticket }: { ticket: Ticket }) {
  const user = useCurrentUser();
  const events = useTicketEvents(ticket);
  return (
    <section aria-labelledby="activity" className="space-y-3">
      <h2 id="activity" className="flex items-center gap-1.5 font-semibold">
        <History aria-hidden className="size-4" /> Activity
      </h2>
      {events.isPending ? (
        <LoadingRows rows={2} />
      ) : !events.data ? (
        <ErrorState error={events.error} onRetry={() => events.refetch()} />
      ) : (
        <ol className="space-y-2 border-l pl-4 text-sm">
          {events.data.map((event) => (
            <li key={event.id}>
              <p>
                <span className="font-medium">
                  {event.actor ? event.actor.name : "ExpertBridge"}
                </span>
                {event.actor?.id === user.id && (
                  <span className="text-muted-foreground"> (you)</span>
                )}{" "}
                {eventText(event)}
                <time dateTime={event.created_at} className="ml-2 text-xs text-muted-foreground">
                  {formatDateTime(event.created_at)}
                </time>
              </p>
              {event.reason && (
                <p className="mt-0.5 wrap-break-word whitespace-pre-wrap text-muted-foreground">
                  Reason: {event.reason}
                </p>
              )}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
