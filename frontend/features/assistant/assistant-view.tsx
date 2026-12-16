"use client";

import { Bot, MessageCircleQuestion, Plus, RotateCw, TriangleAlert, UserRound } from "lucide-react";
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
import { useAIMode } from "@/components/app-shell";
import { EscalateDialog } from "@/features/tickets/escalate-dialog";
import { errorMessage, isNotFound } from "@/lib/api";
import { formatDateTime, shorten } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Message } from "@/types/api";

import { AIAnswer } from "./ai-answer";
import { Composer } from "./composer";
import { useAsk, useConversation, useConversations, useLatestAsk, useMessages } from "./queries";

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
          <ConversationList currentId={conversationId} />
        </details>
        <div className="hidden lg:block">
          <h2 className="px-2 py-1 text-xs font-medium text-muted-foreground">
            Your conversations
          </h2>
          <ConversationList currentId={conversationId} />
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

function ConversationList({ currentId }: { currentId?: string }) {
  const list = useConversations();
  if (list.isPending) return <LoadingRows rows={3} />;
  if (!list.data) return <ErrorState error={list.error} onRetry={() => list.refetch()} />;

  const conversations = list.data.pages.flatMap((page) => page.items);
  if (conversations.length === 0) {
    return (
      <p className="px-2 py-1 text-sm text-muted-foreground">
        Nothing here yet. Your questions are saved, and only you can see them.
      </p>
    );
  }
  return (
    <nav aria-label="Your conversations">
      <ul className="space-y-0.5">
        {conversations.map(({ id, title, updated_at }) => (
          <li key={id}>
            <Link
              href={`/assistant/${id}`}
              aria-current={id === currentId ? "page" : undefined}
              className={cn(
                "block rounded-lg px-2 py-1.5 text-sm outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
                id === currentId ? "bg-accent text-accent-foreground" : "hover:bg-muted",
              )}
            >
              <span className="line-clamp-2 wrap-break-word">{title}</span>
              <span className="text-xs text-muted-foreground">{formatDateTime(updated_at)}</span>
            </Link>
          </li>
        ))}
      </ul>
      <LoadMore list={list} label="Show more" className="mt-1" />
    </nav>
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
  const messages = useMessages(id);
  const latest = useLatestAsk(id);
  const { send } = useAsk(id);
  // Questions about which the user has started to write to a senior employee.
  const [writingAbout, setWritingAbout] = useState<Message[]>([]);
  const end = useRef<HTMLDivElement>(null);
  const newest = useRef<HTMLDivElement>(null);
  const shownId = useRef<string | null>(null);

  const items = messages.data ?? [];
  const last = items.at(-1);
  const isAsking = latest?.status === "pending";
  const sentText = latest?.question?.content;
  const isSent = (item: Message) => item.sender_type === "user" && item.content === sentText;
  // The question is saved before the AI starts, so a refresh can already include it, also when
  // the connection was lost in the meantime.
  const before = items.findIndex(({ id }) => id === latest?.question?.lastMessageId);
  const questionIsSaved = items.slice(before + 1).some(isSent);

  const unanswered = !isAsking && last?.sender_type === "user" ? last : null;
  // Their box stays on the page, because an answer may arrive while the user is writing.
  const openQuestions =
    unanswered && !writingAbout.some(({ id }) => id === unanswered.id)
      ? [...writingAbout, unanswered]
      : writingAbout;

  useEffect(() => {
    if (isAsking) end.current?.scrollIntoView({ block: "end" });
  }, [isAsking]);

  const isLoaded = messages.data !== undefined;
  const lastId = last?.id ?? "";
  const lastIsAnswer = last !== undefined && last.sender_type !== "user";
  useEffect(() => {
    if (!isLoaded) return;
    // A new answer is shown from its beginning, everything else from the end.
    const isNewAnswer = shownId.current !== null && lastIsAnswer;
    shownId.current = lastId;
    if (isNewAnswer) newest.current?.scrollIntoView({ block: "start" });
    else end.current?.scrollIntoView({ block: "end" });
  }, [isLoaded, lastId, lastIsAnswer]);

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
      <h1 className="mb-5 text-lg font-semibold wrap-break-word">
        {conversation.data?.title ?? "Conversation"}
      </h1>
      <LoadMore list={messages} label="Show older messages" className="mb-4" />

      <div role="log" aria-label="Messages" className="flex flex-1 flex-col gap-5 pb-6">
        {items.map((message) => (
          <div
            key={message.id}
            ref={message === last ? newest : undefined}
            className="flex scroll-mt-20 flex-col"
          >
            <MessageItem
              message={message}
              question={items.find((item) => item.id === message.question_id)}
              onRetry={isAsking ? undefined : send}
            />
          </div>
        ))}
        {isAsking && !questionIsSaved && sentText && <QuestionText text={sentText} />}
        {isAsking && <Thinking />}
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
        <Composer onSend={send} busy={isAsking} />
      </div>
    </div>
  );
}

function MessageItem({
  message,
  question,
  onRetry,
}: {
  message: Message;
  question?: Message;
  onRetry?: (content: string) => Promise<boolean>;
}) {
  if (message.sender_type === "user") {
    return <QuestionText text={message.content} time={message.created_at} />;
  }
  const escalate = (primary: boolean) => (
    <EscalateDialog
      label="Ask a senior employee"
      variant={primary ? "default" : "outline"}
      share={{ message, question: question?.content }}
    />
  );
  if (message.sender_type === "assistant") {
    return (
      <AIAnswer answer={message} actions={escalate(message.evidence_status !== "supported")} />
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

function QuestionText({ text, time }: { text: string; time?: string }) {
  return (
    <section
      aria-label="Your question"
      className="ml-auto max-w-[85%] rounded-xl rounded-br-sm bg-secondary px-4 py-2.5"
    >
      <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
        <UserRound aria-hidden className="size-3.5" /> You
        {time && <time dateTime={time}>{formatDateTime(time)}</time>}
      </p>
      <p className="mt-1 text-[0.95rem] leading-relaxed wrap-break-word whitespace-pre-wrap">
        {text}
      </p>
    </section>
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
      <Button variant="outline" size="sm" className="mt-2" onClick={onRetry}>
        <RotateCw aria-hidden /> Send again
      </Button>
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
