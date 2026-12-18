"use client";

import {
  Bot,
  MessageCircleQuestion,
  Pencil,
  Plus,
  RotateCw,
  TriangleAlert,
  UserRound,
} from "lucide-react";
import Link from "next/link";
import {
  type Dispatch,
  type SetStateAction,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";

import { Markdown } from "@/components/markdown";
import { EmptyState, ErrorState, LoadingRows, LoadMore } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { useAIMode } from "@/components/app-shell";
import { EscalateDialog } from "@/features/tickets/escalate-dialog";
import { errorMessage, isNotFound } from "@/lib/api";
import { formatDateTime, shorten } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Message } from "@/types/api";

import { AIAnswer } from "./ai-answer";
import { AnswerFeedback } from "./answer-feedback";
import { Composer } from "./composer";
import { ConversationHeader } from "./conversation-header";
import { ConversationList } from "./conversation-list";
import { HumanReviewCard } from "./human-review";
import { isFromTicket } from "./message-kinds";
import {
  ticketNewsInterval,
  useAnswerPreview,
  useAsk,
  useConversation,
  useFollowTickets,
  useLatestAsk,
  useMessages,
} from "./queries";
import { MentorAnswer, TicketNotice } from "./ticket-messages";

export function AssistantView({ conversationId }: { conversationId?: string }) {
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-[14rem_minmax(0,1fr)] lg:gap-8">
      <div className="lg:border-r lg:pr-5">
        <Button asChild variant="outline" className="mb-3 w-full">
          <Link href="/assistant">
            <Plus aria-hidden /> New conversation
          </Link>
        </Button>
        <details className="lg:hidden">
          <summary className="cursor-pointer py-1 text-sm font-medium text-muted-foreground">
            Your conversations
          </summary>
          <ConversationList currentId={conversationId} idPrefix="small" />
        </details>
        <div className="hidden lg:block">
          <h2 className="px-2 py-1 text-xs font-medium text-muted-foreground">
            Your conversations
          </h2>
          <ConversationList currentId={conversationId} idPrefix="wide" />
        </div>
      </div>
      <div className="mx-auto w-full max-w-3xl">
        {conversationId ? (
          <ExistingConversation key={conversationId} id={conversationId} />
        ) : (
          <NewConversation />
        )}
      </div>
    </div>
  );
}

const EXAMPLES = [
  "How should I name a branch for a bug fix?",
  "What should I check when an API returns 401?",
  "How do I ask for a code review?",
];

function NewConversation() {
  const { send, isStarting } = useAsk();
  const aiMode = useAIMode();

  return (
    <div className="flex flex-col gap-6 lg:pt-10">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">What are you stuck on?</h1>
        <p className="mt-1 text-muted-foreground">
          The AI answers from approved company documents and shows where each answer comes from.
          Other employees cannot open your conversations.
        </p>
      </div>
      <Composer onSend={send} busy={isStarting} />
      {aiMode === "not_configured" ? (
        <EmptyState
          icon={MessageCircleQuestion}
          title="The AI cannot answer yet"
          action={<EscalateDialog label="Ask a senior employee" />}
        >
          No AI model is connected. A senior employee can still help you.
        </EmptyState>
      ) : (
        <section aria-label="Example questions">
          <h2 className="mb-2 text-sm text-muted-foreground">Try one of these</h2>
          <ul className="flex flex-col items-start gap-2">
            {EXAMPLES.map((example) => (
              <li key={example}>
                <Button
                  variant="outline"
                  disabled={isStarting}
                  className="h-auto min-h-8 py-1.5 text-left whitespace-normal"
                  onClick={() => void send(example)}
                >
                  {example}
                </Button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

function ExistingConversation({ id }: { id: string }) {
  const conversation = useConversation(id);
  const latest = useLatestAsk(id);
  const isAsking = latest?.status === "pending";
  const messages = useMessages(id, {
    // Not while an answer is being written: the stream brings its own news.
    newsEvery: !isAsking && ticketNewsInterval(conversation.data),
  });
  useFollowTickets(id, conversation.data, isAsking);
  const preview = useAnswerPreview(id);
  const { send } = useAsk(id);
  // Questions about which the user has started to write to a senior employee.
  const [writingAbout, setWritingAbout] = useState<Message[]>([]);
  const end = useRef<HTMLDivElement>(null);
  const newest = useRef<HTMLDivElement>(null);
  /** The newest question or answer on the page, and whether it still waited for an answer. */
  const shown = useRef<{ id?: string; isQuestion: boolean } | null>(null);
  const asked = useRef(false);

  const items = messages.data ?? [];
  const sentText = latest?.question?.content;
  const isSent = (item: Message) => item.sender_type === "user" && item.content === sentText;
  // The question is saved before the AI starts, so a refresh can already include it, also when
  // the connection was lost in the meantime.
  const before = items.findIndex(({ id }) => id === latest?.question?.lastMessageId);
  const questionIsSaved = items.slice(before + 1).some(isSent);

  // Notices and resolutions from a ticket are not replies to a question, so they are skipped.
  const lastOfChat = items.findLast((item) => !isFromTicket(item));
  const unanswered = !isAsking && lastOfChat?.sender_type === "user" ? lastOfChat : null;
  const archived = conversation.data?.status === "archived";
  // Only the latest question can be edited or asked again, and only when nothing is on its way.
  const latestQuestion = items.findLast((item) => item.sender_type === "user" && !item.superseded);
  const canChange = !isAsking && !archived && latestQuestion !== undefined;
  // Their box stays on the page, because an answer may arrive while the user is writing.
  const openQuestions =
    unanswered && !writingAbout.some(({ id }) => id === unanswered.id)
      ? [...writingAbout, unanswered]
      : writingAbout;

  useEffect(() => {
    if (!isAsking) return;
    asked.current = true;
    end.current?.scrollIntoView({ block: "end" });
  }, [isAsking]);

  const isLoaded = messages.data !== undefined;
  const lastId = lastOfChat?.id;
  const lastIsQuestion = lastOfChat?.sender_type === "user";
  useEffect(() => {
    if (!isLoaded) return;
    const before = shown.current;
    if (before && before.id === lastId) return;
    shown.current = { id: lastId, isQuestion: lastIsQuestion };
    // Only what the user waits for moves the page. News from a ticket, or from another tab, must
    // not take the reader away from where they are.
    const isExpected = !before || before.isQuestion || asked.current;
    if (!isExpected) return;
    if (!lastIsQuestion) asked.current = false;
    // A new answer is shown from its beginning, everything else from the end.
    if (before && !lastIsQuestion) newest.current?.scrollIntoView({ block: "start" });
    else end.current?.scrollIntoView({ block: "end" });
  }, [isLoaded, lastId, lastIsQuestion]);

  const error = conversation.error ?? messages.error;
  if (isNotFound(error)) {
    return (
      <EmptyState
        icon={MessageCircleQuestion}
        title="This conversation was not found"
        action={
          <Button asChild variant="outline">
            <Link href="/assistant">Start a new conversation</Link>
          </Button>
        }
      >
        It does not exist, or it belongs to someone else. Conversations are private.
      </EmptyState>
    );
  }
  if (error && items.length === 0) {
    return <ErrorState error={error} onRetry={() => messages.refetch()} />;
  }
  if (messages.isPending) return <LoadingRows rows={4} />;

  return (
    <div className="flex min-h-[calc(100dvh-10rem)] flex-col">
      <ConversationHeader id={id} conversation={conversation.data} />
      <LoadMore list={messages} label="Show older messages" className="mb-4" />

      <div role="log" aria-label="Messages" className="flex flex-1 flex-col gap-5 pb-6">
        {items.map((message) => (
          <div
            key={message.id}
            ref={message === lastOfChat ? newest : undefined}
            className="flex scroll-mt-20 flex-col"
          >
            {message.sender_type === "user" ? (
              <Question
                message={message}
                onChange={
                  canChange && message.id === latestQuestion.id
                    ? (content) => send(content, message.id)
                    : undefined
                }
              />
            ) : (
              <MessageItem
                conversationId={id}
                message={message}
                question={items.find((item) => item.id === message.question_id)}
                onRetry={isAsking || archived ? undefined : send}
              />
            )}
          </div>
        ))}
        {isAsking && !questionIsSaved && sentText && <QuestionText text={sentText} />}
        {isAsking && (preview ? <AnswerPreview text={preview} /> : <Thinking />)}
        {latest?.status === "error" && !questionIsSaved && sentText && (
          <NotSent text={sentText} error={latest.error} onRetry={() => void send(sentText)} />
        )}
        {openQuestions.map((item) => (
          <OpenQuestion
            key={item.id}
            question={item}
            isWaiting={item.id === unanswered?.id}
            error={latest?.status === "error" && questionIsSaved ? latest.error : null}
            onRetry={() => void send(item.content)}
            setWritingAbout={setWritingAbout}
          />
        ))}
        <div ref={end} className="scroll-mb-40" />
      </div>

      <div className="sticky bottom-0 bg-linear-to-t from-background via-background to-transparent pt-4 pb-4">
        {archived ? (
          <p className="rounded-xl border bg-card px-4 py-3 text-sm text-muted-foreground">
            This conversation is archived. Restore it to ask more questions.
          </p>
        ) : (
          <Composer onSend={send} busy={isAsking} />
        )}
      </div>
    </div>
  );
}

function MessageItem({
  conversationId,
  message,
  question,
  onRetry,
}: {
  conversationId: string;
  message: Message;
  question?: Message;
  onRetry?: (content: string) => Promise<boolean>;
}) {
  // "Not helpful" and a report open the same form as the button.
  const [escalating, setEscalating] = useState(false);
  if (message.sender_type === "user") {
    return <QuestionText text={message.content} time={message.created_at} />;
  }
  // From a ticket: shown apart from the AI, and without the AI's controls (slice 3.6).
  if (message.kind === "ticket_update") return <TicketNotice message={message} />;
  if (isFromTicket(message)) return <MentorAnswer message={message} />;
  const escalate = (primary: boolean) => (
    <EscalateDialog
      label="Ask a senior employee"
      variant={primary ? "default" : "outline"}
      share={{ message, question: question?.content }}
      conversationId={conversationId}
      open={escalating}
      onOpenChange={setEscalating}
    />
  );
  if (message.sender_type === "assistant") {
    // A report or "not helpful" is one more reason to ask a mentor (spec section 13.3).
    const disliked = message.report
      ? "You reported this answer."
      : message.feedback?.rating === "not_helpful"
        ? "You said this answer did not help."
        : null;
    const recommended = message.recommend_escalation || !!disliked;
    const shown = disliked
      ? {
          ...message,
          recommend_escalation: true,
          escalation_reasons: [disliked, ...(message.escalation_reasons ?? [])],
        }
      : message;
    const review = message.human_review;
    return (
      <>
        {/* A junior can always ask a mentor. When one is recommended, the button sits beside the
            reasons instead of in the footer. */}
        <AIAnswer
          answer={shown}
          question={question?.content}
          reviewLabel={message.review_label}
          escalate={recommended ? escalate(true) : undefined}
          actions={recommended ? undefined : escalate(message.evidence_status !== "supported")}
          feedback={
            <AnswerFeedback
              conversationId={conversationId}
              message={message}
              onEscalate={() => setEscalating(true)}
            />
          }
        />
        {/* By the mentor of one of the employee's tickets, or by a reviewer of their report. */}
        {review && (
          <HumanReviewCard
            className="mt-2 ml-4 sm:ml-8"
            by={review.ticket_id ? "senior employee" : "reviewer"}
            review={{
              ...review,
              reviewer: review.reviewer_name,
              ticket:
                review.ticket_id && review.ticket_number
                  ? { id: review.ticket_id, number: review.ticket_number }
                  : undefined,
            }}
          />
        )}
      </>
    );
  }
  return (
    <section
      aria-label="System message"
      className="rounded-xl border border-warning/25 bg-warning-soft px-4 py-3"
    >
      <p className="flex items-center gap-1.5 text-sm font-semibold text-warning">
        <TriangleAlert aria-hidden className="size-4" /> No AI answer
      </p>
      <div className="mt-1.5">
        <Markdown>{message.content}</Markdown>
      </div>
      <div className="mt-3 flex flex-wrap gap-2">
        {escalate(true)}
        {question && onRetry && message.kind === "ai_unavailable" && (
          <Button variant="outline" onClick={() => void onRetry(question.content)}>
            <RotateCw aria-hidden /> Ask the AI again
          </Button>
        )}
      </div>
    </section>
  );
}

/** A saved question. The latest one can be edited or asked again; earlier versions stay. */
function Question({
  message,
  onChange,
}: {
  message: Message;
  onChange?: (content: string) => Promise<boolean>;
}) {
  const [editing, setEditing] = useState(false);
  if (editing && onChange) {
    return (
      <div className="ml-auto w-full max-w-[85%]">
        <EditQuestion
          initial={message.content}
          onCancel={() => setEditing(false)}
          onSave={async (content) => {
            const sent = await onChange(content);
            if (sent) setEditing(false);
            return sent;
          }}
        />
      </div>
    );
  }
  return (
    <div className="ml-auto flex w-full flex-col items-end gap-1">
      <QuestionText
        text={message.content}
        time={message.created_at}
        note={message.superseded ? "Earlier version" : message.replaces ? "Edited" : undefined}
      />
      {onChange && (
        <div className="flex gap-1">
          <Button variant="ghost" size="sm" onClick={() => setEditing(true)}>
            <Pencil aria-hidden /> Edit
          </Button>
          <Button variant="ghost" size="sm" onClick={() => void onChange(message.content)}>
            <RotateCw aria-hidden /> Ask again
          </Button>
        </div>
      )}
    </div>
  );
}

function EditQuestion({
  initial,
  onSave,
  onCancel,
}: {
  initial: string;
  onSave: (content: string) => Promise<boolean>;
  onCancel: () => void;
}) {
  const [text, setText] = useState(initial);
  const content = text.trim();
  return (
    <form
      aria-label="Edit your question"
      className="flex flex-col gap-2 rounded-xl border bg-card p-2"
      onSubmit={(event) => {
        event.preventDefault();
        if (content) void onSave(content);
      }}
    >
      <label htmlFor="edit-question" className="sr-only">
        Your question
      </label>
      <Textarea
        id="edit-question"
        value={text}
        maxLength={4000}
        autoFocus
        onChange={(event) => setText(event.target.value)}
        className="min-h-20"
      />
      <p className="px-1 text-xs text-muted-foreground">
        The earlier version and its answer stay in the conversation.
      </p>
      <div className="flex justify-end gap-2">
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
        <Button type="submit" disabled={!content}>
          Ask this instead
        </Button>
      </div>
    </form>
  );
}

function QuestionText({ text, time, note }: { text: string; time?: string; note?: string }) {
  return (
    <section
      aria-label="Your question"
      className={cn(
        "ml-auto max-w-[85%] rounded-xl rounded-br-sm bg-secondary px-4 py-2.5",
        note === "Earlier version" && "opacity-70",
      )}
    >
      <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
        <UserRound aria-hidden className="size-3.5" /> You
        {time && <time dateTime={time}>{formatDateTime(time)}</time>}
        {note && <span className="font-medium">· {note}</span>}
      </p>
      <p className="mt-1 text-[0.95rem] leading-relaxed wrap-break-word whitespace-pre-wrap">
        {text}
      </p>
    </section>
  );
}

/** The answer while the AI writes it. Sources become clickable once it is checked (D2). */
function AnswerPreview({ text }: { text: string }) {
  return (
    <article
      aria-label="AI answer being written"
      className="rounded-xl border border-ai/20 bg-ai-soft"
    >
      <header className="flex items-center gap-1.5 px-4 pt-3 text-sm font-semibold text-ai">
        <Bot aria-hidden className="size-4 animate-pulse" /> AI answer
        <span className="font-normal text-muted-foreground">· writing</span>
      </header>
      <div className="px-4 py-3">
        <Markdown>{text}</Markdown>
      </div>
      <p role="status" className="border-t border-ai/15 px-4 py-2.5 text-xs text-muted-foreground">
        Not checked yet. The sources are checked when the answer is complete.
      </p>
    </article>
  );
}

function Thinking() {
  return (
    <div role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
      <Bot aria-hidden className="size-4 animate-pulse text-ai" />
      Searching company documents and writing an answer. This can take a few minutes.
    </div>
  );
}

function NotSent({ text, error, onRetry }: { text: string; error: unknown; onRetry: () => void }) {
  return (
    <section
      role="alert"
      className="ml-auto max-w-[85%] rounded-xl border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm"
    >
      <p className="font-medium text-destructive">This question was not sent</p>
      <p className="mt-1 wrap-break-word whitespace-pre-wrap">{text}</p>
      <p className="mt-1 text-muted-foreground">{errorMessage(error)}</p>
      <div className="mt-2 flex flex-wrap gap-2">
        <Button variant="outline" size="sm" onClick={onRetry}>
          <RotateCw aria-hidden /> Send again
        </Button>
        {/* Help from a person does not depend on the AI, or on this question being saved. */}
        <EscalateDialog label="Ask a senior employee" variant="outline" draft={text} />
      </div>
    </section>
  );
}

/** A question without an answer, or one about which the user still writes to a senior employee. */
function OpenQuestion({
  question,
  isWaiting,
  error,
  onRetry,
  setWritingAbout,
}: {
  question: Message;
  isWaiting: boolean;
  error: unknown;
  onRetry: () => void;
  setWritingAbout: Dispatch<SetStateAction<Message[]>>;
}) {
  const onInUseChange = useCallback(
    (inUse: boolean) =>
      setWritingAbout((questions) => {
        if (!inUse) return questions.filter(({ id }) => id !== question.id);
        return questions.some(({ id }) => id === question.id)
          ? questions
          : [...questions, question];
      }),
    [question, setWritingAbout],
  );
  return (
    <section aria-label="System message" className="rounded-xl border border-dashed px-4 py-3">
      <p className="text-sm wrap-break-word">
        {isWaiting
          ? "There is no answer to this question yet. It may still arrive, or the connection was lost."
          : `You started to write to a senior employee about “${shorten(question.content, 80)}”. Your text is still here.`}
      </p>
      {isWaiting && error !== null && (
        <p role="alert" className="mt-1 text-sm text-destructive">
          {errorMessage(error)}
        </p>
      )}
      <div className="mt-2 flex flex-wrap gap-2">
        {isWaiting && (
          <Button variant="outline" size="sm" onClick={onRetry}>
            <RotateCw aria-hidden /> Ask the AI again
          </Button>
        )}
        <EscalateDialog
          label={isWaiting ? "Ask a senior employee" : "Continue writing"}
          variant="outline"
          share={{ message: question, question: question.content }}
          onInUseChange={onInUseChange}
        />
        {!isWaiting && (
          <Button variant="ghost" onClick={() => onInUseChange(false)}>
            Delete my text
          </Button>
        )}
      </div>
    </section>
  );
}
