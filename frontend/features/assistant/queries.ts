import {
  type InfiniteData,
  type QueryClient,
  useInfiniteQuery,
  useMutation,
  useMutationState,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useRef } from "react";

import { api, ApiError, nextOffset, oldestFirst, streamEvents } from "@/lib/api";
import { newsInterval } from "@/features/tickets/queries";
import { pollEvery, useOnChange } from "@/lib/polling";
import { useMounted } from "@/lib/use-mounted";

import { isFromTicket } from "./message-kinds";
import type {
  AskResult,
  Conversation,
  ConversationDetail,
  Feedback,
  Message,
  OwnReport,
  Page,
  Rating,
  ReportReason,
} from "@/types/api";

const CONVERSATIONS = ["conversations"];
const messagesKey = (conversationId: string) => ["conversations", conversationId, "messages"];
const ASK = ["ask"];
const previewKey = (conversationId: string) => ["conversations", conversationId, "preview"];

/**
 * The answer text while the AI writes it. It is not checked yet, so its sources are not links;
 * the saved answer replaces it.
 */
export function useAnswerPreview(conversationId: string): string {
  const { data } = useQuery({
    queryKey: previewKey(conversationId),
    queryFn: () => "",
    initialData: "",
    enabled: false,
    staleTime: Infinity,
  });
  return data;
}
const ANSWER_LIMIT_MS = 5 * 60_000;

/** Is an answer on its way in this browser tab? */
export function isAnswering(queryClient: QueryClient): boolean {
  return queryClient.isMutating({ mutationKey: ASK }) > 0;
}

export type ConversationFilter = { status: Conversation["status"]; search: string };

export function useConversations({ status, search }: ConversationFilter = DEFAULT_FILTER) {
  return useInfiniteQuery({
    queryKey: [...CONVERSATIONS, "list", status, search],
    queryFn: ({ pageParam }) => {
      const query = new URLSearchParams({ limit: "20", offset: String(pageParam), status });
      if (search) query.set("search", search);
      return api<Page<Conversation>>(`/conversations?${query}`);
    },
    initialPageParam: 0,
    getNextPageParam: nextOffset,
  });
}

const DEFAULT_FILTER: ConversationFilter = { status: "active", search: "" };

/** Rename, archive or restore one of the user's conversations. */
export function useUpdateConversation(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (changes: { title?: string; status?: Conversation["status"] }) =>
      api<ConversationDetail>(`/conversations/${id}`, { method: "PATCH", body: changes }),
    onSuccess: (conversation) => {
      queryClient.setQueryData(["conversations", id], conversation);
      return queryClient.invalidateQueries({ queryKey: [...CONVERSATIONS, "list"] });
    },
  });
}

/** Changes one message in the loaded pages, so that the page updates without waiting. */
function useUpdateMessage(conversationId: string) {
  const queryClient = useQueryClient();
  return (id: string, change: Partial<Message>) =>
    queryClient.setQueryData<InfiniteData<Page<Message>>>(messagesKey(conversationId), (data) =>
      data
        ? {
            ...data,
            pages: data.pages.map((page) => ({
              ...page,
              items: page.items.map((item) => (item.id === id ? { ...item, ...change } : item)),
            })),
          }
        : data,
    );
}

/** Helpful or not helpful. Rating again replaces the rating. */
export function useRateAnswer(conversationId: string, messageId: string) {
  const update = useUpdateMessage(conversationId);
  return useMutation({
    mutationFn: (body: { rating: Rating; reason?: string }) =>
      api<Feedback>(`/messages/${messageId}/feedback`, { method: "POST", body }),
    onSuccess: (feedback) => update(messageId, { feedback }),
  });
}

/** Reports an answer. Its question and the answer are then shared with reviewers. */
export function useReportAnswer(conversationId: string, messageId: string) {
  const update = useUpdateMessage(conversationId);
  return useMutation({
    mutationFn: (body: { reason: ReportReason; details?: string }) =>
      api<OwnReport>(`/messages/${messageId}/report`, { method: "POST", body }),
    onSuccess: (report) => update(messageId, { report }),
  });
}

/** One conversation, with the current status of the tickets made from it. */
export function useConversation(id: string) {
  return useQuery({
    queryKey: ["conversations", id],
    queryFn: () => api<ConversationDetail>(`/conversations/${id}`),
    refetchInterval: pollEvery<ConversationDetail>(ticketNewsInterval),
  });
}

/** A mentor's work on a ticket from this conversation shows in the chat, so the chat asks too. */
export function ticketNewsInterval(conversation: ConversationDetail | undefined): number | false {
  const intervals = (conversation?.tickets ?? [])
    .map(({ status }) => newsInterval(status, 30_000))
    .filter((interval) => interval !== false);
  return intervals.length > 0 ? Math.min(...intervals) : false;
}

function isWaitingForAnswer(data: InfiniteData<Page<Message>> | undefined): boolean {
  const last = data?.pages[0]?.items.findLast((item) => !isFromTicket(item));
  return last?.sender_type === "user" && Date.now() - Date.parse(last.created_at) < ANSWER_LIMIT_MS;
}

type MessagesOptions = {
  /** For a form that lists the messages already on the page: they are not loaded again. */
  reuse?: boolean;
  /** How often to look for news from the tickets of this conversation, in milliseconds. */
  newsEvery?: number | false;
};

/** The newest messages first load; older ones are added on request. Returned oldest first. */
export function useMessages(
  conversationId: string,
  { reuse = false, newsEvery = false }: MessagesOptions = {},
) {
  return useInfiniteQuery({
    ...(reuse && { refetchOnMount: false }),
    queryKey: messagesKey(conversationId),
    queryFn: ({ pageParam }) =>
      api<Page<Message>>(`/conversations/${conversationId}/messages?limit=50&offset=${pageParam}`),
    initialPageParam: 0,
    getNextPageParam: nextOffset,
    select: oldestFirst,
    // After a page reload the answer may still be on its way, so look for it for a while.
    refetchInterval: pollEvery<InfiniteData<Page<Message>>>((data) => {
      return isWaitingForAnswer(data) ? 4_000 : newsEvery;
    }),
  });
}

/** Reads the chat again when one of its tickets has another status. */
export function useFollowTickets(
  conversationId: string,
  conversation: ConversationDetail | undefined,
  isAsking: boolean,
) {
  const queryClient = useQueryClient();
  const statuses =
    conversation && (conversation.tickets ?? []).map(({ id, status }) => `${id} ${status}`).join();
  useOnChange(statuses, () => {
    // While an answer is being written the chat is left alone. It is read again when that ends.
    if (!isAsking) {
      void queryClient.invalidateQueries({ queryKey: messagesKey(conversationId) });
    }
  });
}

type Question = {
  conversationId: string;
  content: string;
  /** The newest message before this question. It shows later whether the question was saved. */
  lastMessageId?: string;
  /** The latest question, when this one edits it or asks it again. */
  replaces?: string;
};

/** Sends a question. It keeps running when the user opens another page in the meantime. */
export function useAsk(conversationId?: string) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const mounted = useMounted();
  const isCreating = useRef(false);
  const create = useMutation({
    mutationFn: () => api<Conversation>("/conversations", { method: "POST" }),
  });
  const ask = useMutation({
    mutationKey: ASK,
    mutationFn: async ({ conversationId: id, content, replaces }: Question) => {
      const preview = previewKey(id);
      let question: Message | undefined;
      let reply: Message | undefined;
      queryClient.setQueryData(preview, "");
      await streamEvents(
        `/conversations/${id}/messages/stream`,
        replaces ? { content, replaces } : { content },
        (name, data) => {
          if (name === "question") {
            question = data as Message;
            // Saved, so it can be shown from the server already.
            void queryClient.invalidateQueries({ queryKey: messagesKey(id) });
          } else if (name === "delta") {
            const { text } = data as { text: string };
            queryClient.setQueryData<string>(preview, (shown = "") => shown + text);
          } else if (name === "restart") {
            queryClient.setQueryData(preview, "");
          } else if (name === "reply") {
            reply = data as Message;
          } else if (name === "failed") {
            throw new ApiError(500, "ANSWER_FAILED", (data as { message: string }).message);
          }
        },
      );
      if (!question || !reply) {
        throw new ApiError(
          0,
          "UNREACHABLE",
          "The connection was lost before the answer arrived. It may still appear here.",
        );
      }
      return { question, reply } satisfies AskResult;
    },
    meta: { showsOwnError: true },
    // Waits for the new messages, so that the question does not disappear for a moment.
    onSettled: (_result, _error, { conversationId: id }) =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: messagesKey(id) }),
        queryClient.invalidateQueries({ queryKey: CONVERSATIONS }),
        queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
      ]),
  });

  return {
    // Still true after success, until the page of the new conversation opens.
    isStarting: create.isPending || create.isSuccess,
    /** Returns false when the question could not be sent, so that the text can be kept. */
    send: async (content: string, replaces?: string): Promise<boolean> => {
      if (conversationId) {
        const messages = queryClient.getQueryData<InfiniteData<Page<Message>>>(
          messagesKey(conversationId),
        );
        // Notices from a ticket are not part of the questions and answers.
        const items = (messages?.pages[0]?.items ?? []).filter((item) => !isFromTicket(item));
        const last = items.at(-1);
        // "Ask the AI again" repeats a question that is already saved.
        const isRepeat = !replaces && last?.sender_type === "user" && last.content === content;
        const lastMessageId = items.at(isRepeat ? -2 : -1)?.id;
        ask.mutate({ conversationId, content, lastMessageId, replaces });
        return true;
      }
      // A double click must not start two conversations.
      if (isCreating.current) return false;
      isCreating.current = true;
      const conversation = await create.mutateAsync().catch(() => null);
      isCreating.current = conversation !== null;
      if (!conversation) return false;
      ask.mutate({ conversationId: conversation.id, content });
      // Whoever opened another page in the meantime stays there. The question is in the list.
      if (mounted.current) router.push(`/assistant/${conversation.id}`);
      return true;
    },
  };
}

/** The latest question sent from this browser tab in this conversation. */
export function useLatestAsk(conversationId: string) {
  const asks = useMutationState({
    filters: { mutationKey: ASK },
    select: ({ state }) => ({
      status: state.status,
      error: state.error,
      question: state.variables as Question | undefined,
    }),
  });
  return asks.findLast((ask) => ask.question?.conversationId === conversationId);
}
