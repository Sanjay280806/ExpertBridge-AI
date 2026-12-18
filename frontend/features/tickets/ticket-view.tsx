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
  type LucideIcon,
  MessagesSquare,
  Pencil,
  Play,
  RotateCcw,
  SearchX,
  Send,
  Undo2,
  UserRound,
} from "lucide-react";
import Link from "next/link";
import { type ReactNode, useEffect, useRef, useState } from "react";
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
import { useCurrentUser } from "@/features/auth/session";
import { errorMessage, isNotFound } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import type {
  Mentor,
  SharedContext,
  Ticket,
  TicketAttachment,
  TicketEvent,
  TicketMessage,
} from "@/types/api";

import { AttachmentList, FilePicker, refusedText, TicketFiles } from "./attachments";
import {
  type StatusChangeName,
  useAssignTicket,
  useChangeTicketStatus,
  useClaimTicket,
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

export function TicketView({ id }: { id: string }) {
  const ticket = useTicket(id);

  if (isNotFound(ticket.error)) {
    return (
      <div className="mx-auto max-w-lg pt-12">
        <h1 className="sr-only">Ticket not found</h1>
        <EmptyState
          icon={SearchX}
          title="This ticket was not found"
          action={
            <Button asChild variant="outline">
              <Link href="/tickets">Go to my tickets</Link>
            </Button>
          }
        >
          It does not exist, you are not part of it, or another mentor has claimed it.
        </EmptyState>
      </div>
    );
  }
  if (ticket.isPending) return <LoadingRows rows={4} />;
  if (!ticket.data) return <ErrorState error={ticket.error} onRetry={() => ticket.refetch()} />;
  return <TicketDetails ticket={ticket.data} />;
}

function TicketDetails({ ticket }: { ticket: Ticket }) {
  const user = useCurrentUser();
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

        <section aria-labelledby="request" className="rounded-xl border bg-card p-4">
          <h2 id="request" className="mb-2 text-sm font-medium text-muted-foreground">
            What {ticket.created_by.name} needs
          </h2>
          <Markdown keepLines>{ticket.description}</Markdown>
          <Details ticket={ticket} />
        </section>

        <TicketFiles ticket={ticket} />

        {ticket.shared_context && <SharedConversation context={ticket.shared_context} />}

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

function SharedConversation({ context }: { context: SharedContext }) {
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
          <AIAnswer key={message.id ?? index} answer={message.answer} question={question} />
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
    ? `${assigned_to?.name ?? "A senior mentor"} has your ticket and will reply here. Refresh the page later to see the reply.`
    : "Write the first reply below.";
}

function Replies({ ticket }: { ticket: Ticket }) {
  const user = useCurrentUser();
  const messages = useTicketMessages(ticket.id);
  const attachments = useTicketAttachments(ticket.id);
  const filesOf = (message: TicketMessage) =>
    attachments.data?.filter((item) => item.message_id === message.id) ?? [];

  return (
    <section aria-labelledby="replies" className="space-y-3">
      <h2 id="replies" className="font-semibold">
        Replies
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
            {messages.data.map((message) => (
              <Reply key={message.id} message={message} ticket={ticket} files={filesOf(message)} />
            ))}
          </ol>
        </>
      )}
      <ReplyForm
        ticketId={ticket.id}
        canReply={ticket.allowed_actions.includes("reply")}
        canAttach={ticket.allowed_actions.includes("attach")}
      />
    </section>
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

type ReplyFormProps = { ticketId: string; canReply: boolean; canAttach: boolean };

function ReplyForm({ ticketId, canReply, canAttach }: ReplyFormProps) {
  const reply = useReplyToTicket(ticketId);
  const queryClient = useQueryClient();
  const [files, setFiles] = useState<File[]>([]);
  const [refused, setRefused] = useState("");
  const [uploading, setUploading] = useState(false);
  const busy = reply.isPending || uploading;
  const form = useForm({ resolver: zodResolver(replySchema), defaultValues: { text: "" } });
  const error = form.formState.errors.text;
  const draft = useWatch({ control: form.control, name: "text" });

  // After claiming, the claim button is gone, so keyboard users continue in the reply field.
  const couldReply = useRef(canReply);
  useEffect(() => {
    if (canReply && !couldReply.current) {
      document.getElementById("reply")?.focus({ preventScroll: true });
    }
    couldReply.current = canReply;
  }, [canReply]);

  if (!canReply) {
    // The ticket was closed while someone was still writing, so the text must not just vanish.
    if (!draft.trim()) return null;
    return (
      <Field>
        <FieldLabel htmlFor="unsent-reply">Your reply was not sent</FieldLabel>
        <Textarea
          id="unsent-reply"
          rows={4}
          className="max-h-60"
          readOnly
          value={draft}
          aria-describedby="unsent-reply-help"
        />
        <FieldDescription id="unsent-reply-help" role="alert">
          Replies to this ticket are closed. Copy your text if you still need it.
        </FieldDescription>
      </Field>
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
            Put three backticks (```) on the line before and after code to keep its layout.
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

/** The buttons for the changes the user may make now. The backend decides which ones those are. */
function TicketActions({ ticket }: { ticket: Ticket }) {
  const actions = ticket.allowed_actions;
  const asker = ticket.created_by.name;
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
      {buttons}
    </div>
  );
}

/** Says what happens next, so nobody waits without knowing why. */
function StatusNotice({ ticket }: { ticket: Ticket }) {
  const user = useCurrentUser();
  const events = useTicketEvents(ticket.id);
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
}: Omit<TextDialogProps, "mutation" | "id"> & { ticket: Ticket; name: StatusChangeName }) {
  const change = useChangeTicketStatus(ticket.id, name);
  return <TextDialog mutation={change} id={`${name}-text`} {...props} />;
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
      <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto p-5 sm:max-w-lg">
        <DialogHeader>
          <DialogTitle className="text-lg">{title}</DialogTitle>
          <DialogDescription>{description}</DialogDescription>
        </DialogHeader>
        <form
          noValidate
          onSubmit={form.handleSubmit((values) =>
            mutation.mutate(values.text || undefined, {
              onSuccess: () => {
                setOpen(false);
                form.reset();
              },
            }),
          )}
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
  const events = useTicketEvents(ticket.id);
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
