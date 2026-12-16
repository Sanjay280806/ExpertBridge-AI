import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import { toast } from "sonner";

import { api, nextOffset } from "@/lib/api";
import type { Page, Ticket, TicketMessage, TicketPriority, TicketSummary } from "@/types/api";

export type TicketView = "mine" | "assigned" | "unassigned";
export const TICKETS_PER_PAGE = 20;

export function useTickets(view: TicketView, offset: number) {
  return useQuery({
    queryKey: ["tickets", "list", view, offset],
    queryFn: () =>
      api<Page<TicketSummary>>(`/tickets?view=${view}&limit=${TICKETS_PER_PAGE}&offset=${offset}`),
    placeholderData: keepPreviousData,
  });
}

export function useTicket(id: string) {
  return useQuery({
    queryKey: ["tickets", id],
    queryFn: () => api<Ticket>(`/tickets/${id}`),
  });
}

/** The newest replies first load; older ones are added on request. Returned oldest first. */
export function useTicketMessages(id: string) {
  return useInfiniteQuery({
    queryKey: ["tickets", id, "messages"],
    queryFn: ({ pageParam }) =>
      api<Page<TicketMessage>>(`/tickets/${id}/messages?limit=50&offset=${pageParam}`),
    initialPageParam: 0,
    getNextPageParam: nextOffset,
    select: (data) => data.pages.toReversed().flatMap((page) => page.items),
  });
}

// The messages about success are shown here, not in the buttons, because a button can disappear
// before the refresh ends.

/** Lists, the ticket itself and the home page all show ticket data, so all are refreshed. */
function useRefreshTickets() {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ["tickets"] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
    ]);
}

export type NewTicket = {
  title: string;
  description: string;
  priority: Exclude<TicketPriority, "urgent">;
  message_id: string | null;
};

export function useCreateTicket() {
  return useMutation({
    mutationFn: (ticket: NewTicket) => api<Ticket>("/tickets", { method: "POST", body: ticket }),
    meta: { showsOwnError: true },
    onSuccess: ({ ticket_number }) => toast.success(`Ticket ${ticket_number} created`),
    onSettled: useRefreshTickets(),
  });
}

export function useClaimTicket(id: string) {
  return useMutation({
    mutationFn: () => api<Ticket>(`/tickets/${id}/claim`, { method: "POST" }),
    onSuccess: ({ ticket_number }) => toast.success(`${ticket_number} is now yours`),
    onSettled: useRefreshTickets(),
  });
}

export function useReplyToTicket(id: string) {
  return useMutation({
    mutationFn: (body: string) =>
      api<TicketMessage>(`/tickets/${id}/messages`, { method: "POST", body: { body } }),
    meta: { showsOwnError: true },
    onSuccess: () => toast.success("Reply sent"),
    onSettled: useRefreshTickets(),
  });
}

export function useResolveTicket(id: string) {
  return useMutation({
    mutationFn: (summary: string) =>
      api<Ticket>(`/tickets/${id}/resolve`, { method: "POST", body: { summary } }),
    meta: { showsOwnError: true },
    onSuccess: ({ ticket_number }) => toast.success(`${ticket_number} resolved`),
    onSettled: useRefreshTickets(),
  });
}
