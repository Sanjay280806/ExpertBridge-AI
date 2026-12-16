import {
  type InfiniteData,
  useInfiniteQuery,
  useMutation,
  useMutationState,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useRef } from "react";

import { api, nextOffset, oldestFirst } from "@/lib/api";
import { useMounted } from "@/lib/use-mounted";
import type { AskResult, Conversation, Message, Page } from "@/types/api";

const CONVERSATIONS = ["conversations"];
const messagesKey = (conversationId: string) => ["conversations", conversationId, "messages"];
const ASK = ["ask"];
const ANSWER_LIMIT_MS = 5 * 60_000;

export function useConversations() {
  return useInfiniteQuery({
    queryKey: CONVERSATIONS,
    queryFn: ({ pageParam }) =>
      api<Page<Conversation>>(`/conversations?limit=20&offset=${pageParam}`),
    initialPageParam: 0,
    getNextPageParam: nextOffset,
  });
}

export function useConversation(id: string) {
  return useQuery({
    queryKey: ["conversations", id],
    queryFn: () => api<Conversation>(`/conversations/${id}`),
  });
}

/** The newest messages first load; older ones are added on request. Returned oldest first. */
export function useMessages(conversationId: string) {
  return useInfiniteQuery({
    queryKey: messagesKey(conversationId),
    queryFn: ({ pageParam }) =>
      api<Page<Message>>(`/conversations/${conversationId}/messages?limit=50&offset=${pageParam}`),
    initialPageParam: 0,
    getNextPageParam: nextOffset,
    select: oldestFirst,
    // After a page reload the answer may still be on its way, so look for it for a while.
    refetchInterval: ({ state }) => {
      const last = state.data?.pages[0]?.items.at(-1);
      const waiting =
        last?.sender_type === "user" && Date.now() - Date.parse(last.created_at) < ANSWER_LIMIT_MS;
      return waiting ? 4_000 : false;
    },
  });
}

type Question = {
  conversationId: string;
  content: string;
  /** The newest message before this question. It shows later whether the question was saved. */
  lastMessageId?: string;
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
    mutationFn: ({ conversationId: id, content }: Question) =>
      api<AskResult>(`/conversations/${id}/messages`, { method: "POST", body: { content } }),
    meta: { showsOwnError: true },
    // Waits for the new messages, so that the question does not disappear for a moment.
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: CONVERSATIONS }),
        queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
      ]),
  });

  return {
    // Still true after success, until the page of the new conversation opens.
    isStarting: create.isPending || create.isSuccess,
    /** Returns false when the question could not be sent, so that the text can be kept. */
    send: async (content: string): Promise<boolean> => {
      if (conversationId) {
        const messages = queryClient.getQueryData<InfiniteData<Page<Message>>>(
          messagesKey(conversationId),
        );
        const items = messages?.pages[0]?.items ?? [];
        const last = items.at(-1);
        // "Ask the AI again" repeats a question that is already saved.
        const isRepeat = last?.sender_type === "user" && last.content === content;
        const lastMessageId = items.at(isRepeat ? -2 : -1)?.id;
        ask.mutate({ conversationId, content, lastMessageId });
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
