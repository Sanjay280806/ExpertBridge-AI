"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { CircleCheck, Hand, MessagesSquare, SearchX, UserRound } from "lucide-react";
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
import { Textarea } from "@/components/ui/textarea";
import { AIAnswer } from "@/features/assistant/ai-answer";
import { useCurrentUser } from "@/features/auth/session";
import { isNotFound } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { SharedContext, Ticket, TicketMessage } from "@/types/api";

import {
  useClaimTicket,
  useReplyToTicket,
  useResolveTicket,
  useTicket,
  useTicketMessages,
} from "./queries";
import { TicketPriorityLabel, TicketStatus } from "./ticket-list";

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
        {isOwnWaitingTicket && (
          <p className="rounded-xl border bg-card p-4 text-sm">
            This is your own ticket, so another mentor has to claim it.
          </p>
        )}
        {actions.includes("resolve") && <ResolveDialog ticket={ticket} />}
        <dl className="grid grid-cols-2 gap-4 rounded-xl border bg-card p-4 text-sm lg:grid-cols-1">
          <Fact label="Status">
            <TicketStatus status={ticket.status} />
          </Fact>
          <Fact label="Priority">
            <TicketPriorityLabel priority={ticket.priority} />
          </Fact>
          <Fact label="Asked by">{ticket.created_by.name}</Fact>
          <Fact label="Senior mentor">{ticket.assigned_to?.name ?? "Nobody yet"}</Fact>
          <Fact label="Created">{formatDateTime(ticket.created_at)}</Fact>
        </dl>
      </aside>

      <div className="min-w-0 space-y-6 lg:col-start-1 lg:row-start-2">
        {ticket.resolution_summary && (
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
        </section>

        {ticket.shared_context && <SharedConversation context={ticket.shared_context} />}

        <Replies ticket={ticket} />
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

function SharedConversation({ context }: { context: SharedContext }) {
  return (
    <section aria-labelledby="shared" className="space-y-3">
      <div>
        <h2 id="shared" className="font-semibold">
          Shared from the AI conversation
        </h2>
        <p className="text-sm text-muted-foreground">
          A copy made when the ticket was created. It cannot be changed, and the rest of the
          conversation stays private.
        </p>
      </div>
      {context.question && (
        <div className="rounded-xl bg-secondary px-4 py-2.5">
          <p className="text-xs text-muted-foreground">Question to the AI</p>
          <p className="mt-1 wrap-break-word whitespace-pre-wrap">{context.question}</p>
        </div>
      )}
      {context.answer ? (
        <AIAnswer answer={context.answer} question={context.question} />
      ) : (
        <p className="text-sm text-muted-foreground">The AI gave no answer to this question.</p>
      )}
    </section>
  );
}

function noRepliesText({ status, created_by, assigned_to }: Ticket, userId: string): string {
  const isOwn = created_by.id === userId;
  if (status === "resolved") return "The ticket was resolved without a separate reply.";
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
              <Reply key={message.id} message={message} ticket={ticket} />
            ))}
          </ol>
        </>
      )}
      <ReplyForm ticketId={ticket.id} canReply={ticket.allowed_actions.includes("reply")} />
    </section>
  );
}

function Reply({ message, ticket }: { message: TicketMessage; ticket: Ticket }) {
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
    </li>
  );
}

const text = (minimum: string) =>
  z.object({
    text: z.string().trim().min(3, minimum).max(5000, "Keep the text under 5000 characters"),
  });
const replySchema = z.object({
  text: z
    .string()
    .trim()
    .min(1, "Write a reply first")
    .max(5000, "Keep the reply under 5000 characters"),
});
const resolveSchema = text("Write a short summary of the solution");

function ReplyForm({ ticketId, canReply }: { ticketId: string; canReply: boolean }) {
  const reply = useReplyToTicket(ticketId);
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
      onSubmit={form.handleSubmit((values) =>
        reply.mutate(values.text, { onSuccess: () => form.reset() }),
      )}
    >
      <FieldGroup className="gap-3">
        <Field data-invalid={!!error}>
          <FieldLabel htmlFor="reply">Your reply</FieldLabel>
          <Textarea
            id="reply"
            rows={4}
            className="max-h-96"
            readOnly={reply.isPending}
            aria-invalid={!!error}
            aria-describedby="reply-help reply-error"
            {...form.register("text")}
          />
          <FieldDescription id="reply-help">
            Put three backticks (```) on the line before and after code to keep its layout.
          </FieldDescription>
          <FieldError id="reply-error" errors={[error]} />
        </Field>
        {reply.error && <ErrorState error={reply.error} />}
        <Button type="submit" className="w-fit" disabled={reply.isPending}>
          {reply.isPending ? "Sending…" : "Send reply"}
        </Button>
      </FieldGroup>
    </form>
  );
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

function ResolveDialog({ ticket }: { ticket: Ticket }) {
  const [open, setOpen] = useState(false);
  const resolve = useResolveTicket(ticket.id);
  const form = useForm({ resolver: zodResolver(resolveSchema), defaultValues: { text: "" } });
  const error = form.formState.errors.text;

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button className="w-full">
          <CircleCheck aria-hidden /> Resolve ticket
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto p-5 sm:max-w-lg">
        <DialogHeader>
          <DialogTitle className="text-lg">Resolve {ticket.ticket_number}</DialogTitle>
          <DialogDescription>
            {ticket.created_by.name} sees this summary at the top of the ticket. Replies are closed
            afterwards.
          </DialogDescription>
        </DialogHeader>
        <form
          noValidate
          onSubmit={form.handleSubmit((values) =>
            resolve.mutate(values.text, { onSuccess: () => setOpen(false) }),
          )}
        >
          <FieldGroup>
            {resolve.error && <ErrorState error={resolve.error} />}
            <Field data-invalid={!!error}>
              <FieldLabel htmlFor="resolution-summary">Summary of the solution</FieldLabel>
              <Textarea
                id="resolution-summary"
                rows={5}
                className="max-h-60"
                aria-invalid={!!error}
                aria-describedby="resolution-error"
                {...form.register("text")}
              />
              <FieldError id="resolution-error" errors={[error]} />
            </Field>
            <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
              <Button type="button" variant="outline" onClick={() => setOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={resolve.isPending}>
                {resolve.isPending ? "Saving…" : "Resolve ticket"}
              </Button>
            </div>
          </FieldGroup>
        </form>
      </DialogContent>
    </Dialog>
  );
}
