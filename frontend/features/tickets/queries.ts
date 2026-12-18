import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import { toast } from "sonner";

import { api, errorMessage, nextOffset, oldestFirst } from "@/lib/api";
import type {
  Mentor,
  Page,
  Ticket,
  TicketAttachment,
  TicketCounts,
  TicketEvent,
  TicketFormOptions,
  TicketMessage,
  TicketPriority,
  TicketStatus,
  TicketSummary,
} from "@/types/api";

export type TicketView = "mine" | "assigned" | "unassigned";
export const TICKETS_PER_PAGE = 20;

export type TicketSort = "priority" | "oldest" | "newest" | "updated";

/** Filters for a list. Each one works only inside the tickets the user may see. */
export type TicketFilters = {
  status?: TicketStatus;
  priority?: TicketPriority;
  category_id?: string;
  min_age_days?: number;
  search?: string;
  sort?: TicketSort;
};

function listPath(view: TicketView, offset: number, filters: TicketFilters): string {
  const params = new URLSearchParams({
    view,
    limit: String(TICKETS_PER_PAGE),
    offset: String(offset),
  });
  for (const [name, value] of Object.entries(filters)) {
    if (value !== undefined && value !== "") params.set(name, String(value).trim());
  }
  return `/tickets?${params}`;
}

export function useTickets(view: TicketView, offset: number, filters: TicketFilters = {}) {
  return useQuery({
    queryKey: ["tickets", "list", view, offset, filters],
    queryFn: () => api<Page<TicketSummary>>(listPath(view, offset, filters)),
    placeholderData: keepPreviousData,
  });
}

export function useTicketCounts(view: TicketView) {
  return useQuery({
    queryKey: ["tickets", "counts", view],
    queryFn: () => api<TicketCounts>(`/tickets/summary?view=${view}`),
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
    select: oldestFirst,
  });
}

export function useTicketAttachments(id: string) {
  return useQuery({
    queryKey: ["tickets", id, "attachments"],
    queryFn: () => api<TicketAttachment[]>(`/tickets/${id}/attachments`),
  });
}

/** Sends one file. With `messageId`, it belongs to that reply. Checked by the API like documents. */
export function uploadAttachment(ticketId: string, file: File, messageId?: string) {
  const body = new FormData();
  body.append("file", file);
  if (messageId) body.append("message_id", messageId);
  return api<TicketAttachment>(`/tickets/${ticketId}/attachments`, { method: "POST", body });
}

/** Sends the files one by one and returns the ones that were refused, with the reason. */
export async function uploadAll(
  ticketId: string,
  files: File[],
  messageId?: string,
): Promise<{ name: string; message: string }[]> {
  const refused = [];
  for (const file of files) {
    try {
      await uploadAttachment(ticketId, file, messageId);
    } catch (error) {
      refused.push({ name: file.name, message: errorMessage(error) });
    }
  }
  return refused;
}

export function useAddFiles(id: string) {
  const refresh = useRefreshTickets();
  return useMutation({
    mutationFn: (files: File[]) => uploadAll(id, files),
    onSuccess: (refused, files) => {
      const added = files.length - refused.length;
      if (added) toast.success(added === 1 ? "File added" : `${added} files added`);
    },
    onSettled: refresh,
  });
}

export function useTicketEvents(id: string) {
  return useQuery({
    queryKey: ["tickets", id, "events"],
    queryFn: () => api<TicketEvent[]>(`/tickets/${id}/events`),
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

/** The escalation form as the API takes it (spec §7.6). Empty choices are sent as null. */
export type NewTicket = {
  title: string;
  description: string;
  priority: TicketPriority;
  urgent_reason: string | null;
  category_id: string | null;
  tags: string[];
  attempted_steps: string | null;
  expected_outcome: string | null;
  preferred_mentor_id: string | null;
  preferred_team_id: string | null;
  /** Only these messages are copied into the ticket (D14). */
  message_ids: string[];
  /** False saves a draft that only you can see. */
  submit: boolean;
};

export function useTicketFormOptions(enabled: boolean) {
  return useQuery({
    queryKey: ["tickets", "form-options"],
    queryFn: () => api<TicketFormOptions>("/tickets/form-options"),
    enabled,
    staleTime: 5 * 60_000,
  });
}

function savedMessage({ ticket_number, status }: Ticket) {
  return status === "draft" ? `Draft ${ticket_number} saved` : `Ticket ${ticket_number} created`;
}

export function useCreateTicket() {
  return useMutation({
    mutationFn: (ticket: NewTicket) => api<Ticket>("/tickets", { method: "POST", body: ticket }),
    meta: { showsOwnError: true },
    onSuccess: (ticket) => toast.success(savedMessage(ticket)),
    onSettled: useRefreshTickets(),
  });
}

/** Saves the whole form of a draft again; with `submit`, also sends it. */
export function useUpdateDraft(id: string) {
  return useMutation({
    mutationFn: (ticket: NewTicket) =>
      api<Ticket>(`/tickets/${id}`, { method: "PATCH", body: ticket }),
    meta: { showsOwnError: true },
    onSuccess: (ticket) =>
      toast.success(
        ticket.status === "draft" ? "Draft saved" : `Ticket ${ticket.ticket_number} sent`,
      ),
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

/** Changes of status that need a text, or none. Each one says what happened when it worked. */
type StatusChange = {
  path:
    | "submit"
    | "accept"
    | "decline"
    | "request-information"
    | "resume"
    | "close"
    | "reopen"
    | "cancel"
    | "reject";
  /** The field the text is sent in. Without one, nothing is sent. */
  field?: "question" | "reason";
  done: string;
};

export const STATUS_CHANGES = {
  submit: { path: "submit", done: "Ticket sent" },
  accept: { path: "accept", done: "Ticket accepted" },
  decline: { path: "decline", field: "reason", done: "Ticket returned to the queue" },
  request_information: { path: "request-information", field: "question", done: "Question sent" },
  resume: { path: "resume", done: "Back in progress" },
  close: { path: "close", done: "Ticket closed" },
  reopen: { path: "reopen", field: "reason", done: "Ticket reopened" },
  cancel: { path: "cancel", field: "reason", done: "Ticket cancelled" },
  reject: { path: "reject", field: "reason", done: "Ticket rejected" },
} satisfies Record<string, StatusChange>;

export type StatusChangeName = keyof typeof STATUS_CHANGES;

export function useMentors(enabled: boolean) {
  return useQuery({
    queryKey: ["mentors"],
    queryFn: () => api<Mentor[]>("/mentors"),
    enabled,
    staleTime: 60_000,
  });
}

/** Gives the ticket to another mentor, who then accepts or declines it. */
export function useAssignTicket(id: string) {
  return useMutation({
    mutationFn: (body: { mentor_id: string; reason?: string }) =>
      api<Ticket>(`/tickets/${id}/assign`, { method: "POST", body }),
    meta: { showsOwnError: true },
    onSuccess: (ticket) => toast.success(`Assigned to ${ticket.assigned_to?.name ?? "the mentor"}`),
    onSettled: useRefreshTickets(),
  });
}

export function useChangeTicketStatus(id: string, name: StatusChangeName) {
  const change: StatusChange = STATUS_CHANGES[name];
  return useMutation({
    mutationFn: (text?: string) =>
      api<Ticket>(`/tickets/${id}/${change.path}`, {
        method: "POST",
        // An empty optional reason is left out, not sent as "".
        body: change.field ? (text ? { [change.field]: text } : {}) : undefined,
      }),
    meta: { showsOwnError: true },
    onSuccess: () => toast.success(change.done),
    onSettled: useRefreshTickets(),
  });
}
