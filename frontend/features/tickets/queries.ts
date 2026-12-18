import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import { toast } from "sonner";

import { api, errorMessage, nextOffset, oldestFirst } from "@/lib/api";
import { pollEvery, useOnChange } from "@/lib/polling";
import type {
  AnswerReview,
  Mentor,
  Page,
  ReviewVerdict,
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

/** A new ticket in the queue notifies nobody unless it is urgent, so the lists ask by themselves. */
const LISTS_EVERY_MS = 30_000;

export function useTickets(view: TicketView, offset: number, filters: TicketFilters = {}) {
  return useQuery({
    queryKey: ["tickets", "list", view, offset, filters],
    queryFn: () => api<Page<TicketSummary>>(listPath(view, offset, filters)),
    placeholderData: keepPreviousData,
    refetchInterval: pollEvery(() => LISTS_EVERY_MS),
  });
}

export function useTicketCounts(view: TicketView) {
  return useQuery({
    queryKey: ["tickets", "counts", view],
    queryFn: () => api<TicketCounts>(`/tickets/summary?view=${view}`),
    refetchInterval: pollEvery(() => LISTS_EVERY_MS),
  });
}

const CHANGING: TicketStatus[] = [
  "submitted",
  "open",
  "assigned",
  "in_progress",
  "waiting_for_employee",
  "reopened",
];

/**
 * How often a page asks for news of a ticket. While it is open, somebody else may change it at any
 * moment. A resolved one can still be reopened, and its AI answer is often reviewed only then. A
 * draft changes only here.
 */
export function newsInterval(status: TicketStatus | undefined, openMs = 15_000): number | false {
  if (status !== undefined && CHANGING.includes(status)) return openMs;
  return status === "resolved" ? 60_000 : false;
}

export function useTicket(id: string) {
  return useQuery({
    queryKey: ["tickets", id],
    queryFn: () => api<Ticket>(`/tickets/${id}`),
    refetchInterval: pollEvery<Ticket>((ticket) => newsInterval(ticket?.status)),
  });
}

/** The replies, the activity and the files change together with the ticket's status. */
export function useFollowStatus({ id, status }: Ticket) {
  const queryClient = useQueryClient();
  useOnChange(`${id} ${status}`, () => {
    for (const part of ["messages", "events", "attachments"]) {
      void queryClient.invalidateQueries({ queryKey: ["tickets", id, part] });
    }
  });
}

/** The newest replies first load; older ones are added on request. Returned oldest first. */
export function useTicketMessages({ id, status }: Ticket) {
  return useInfiniteQuery({
    queryKey: ["tickets", id, "messages"],
    queryFn: ({ pageParam }) =>
      api<Page<TicketMessage>>(`/tickets/${id}/messages?limit=50&offset=${pageParam}`),
    initialPageParam: 0,
    getNextPageParam: nextOffset,
    select: oldestFirst,
    refetchInterval: pollEvery(() => newsInterval(status)),
  });
}

/** With the ticket's status, new files appear by themselves. */
export function useTicketAttachments(id: string, status?: TicketStatus) {
  return useQuery({
    queryKey: ["tickets", id, "attachments"],
    queryFn: () => api<TicketAttachment[]>(`/tickets/${id}/attachments`),
    refetchInterval: pollEvery(() => newsInterval(status)),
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

export function useTicketEvents({ id, status }: Ticket) {
  return useQuery({
    queryKey: ["tickets", id, "events"],
    queryFn: () => api<TicketEvent[]>(`/tickets/${id}/events`),
    refetchInterval: pollEvery(() => newsInterval(status)),
  });
}

// The messages about success are shown here, not in the buttons, because a button can disappear
// before the refresh ends.

/**
 * Lists, the ticket itself and the home page all show ticket data, so all are refreshed. A change
 * also adds a notice to the employee's conversation, which shows the ticket's status too.
 */
function useRefreshTickets() {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ["tickets"] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
      queryClient.invalidateQueries({ queryKey: ["conversations"] }),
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

/** After these changes the user cannot write on the ticket, so they never open a field. */
const ENDING: StatusChangeName[] = ["decline", "close", "cancel", "reject"];
const changeKey = (id: string, isEnding = false) => [isEnding ? "end-ticket" : "change-ticket", id];

/**
 * Tells whether the user made a change here, since a moment (in milliseconds), that can open a
 * field on this ticket. Closing it does not count: when someone else then reopens it, the cursor
 * must stay where it is.
 */
export function useHasOpenedTicket(id: string): (since: number) => boolean {
  const queryClient = useQueryClient();
  return (since) =>
    queryClient
      .getMutationCache()
      .findAll({ mutationKey: changeKey(id) })
      .some(({ state }) => state.status !== "error" && state.submittedAt >= since);
}

export function useClaimTicket(id: string) {
  return useMutation({
    mutationKey: changeKey(id),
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

/** A note that only mentors on the ticket see. The employee gets no sign of it. */
export function useAddNote(id: string) {
  const queryClient = useQueryClient();
  const refresh = useRefreshTickets();
  return useMutation({
    mutationFn: (body: string) =>
      api<TicketMessage>(`/tickets/${id}/internal-notes`, { method: "POST", body: { body } }),
    meta: { showsOwnError: true },
    onSuccess: () => toast.success("Internal note added"),
    // A saved note changes only the discussion. A refused one usually means the ticket changed,
    // for example another mentor claimed it, so everything is read again.
    onSettled: (_note, error) =>
      error ? refresh() : queryClient.invalidateQueries({ queryKey: ["tickets", id, "messages"] }),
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

/** A mentor's review of one shared AI answer, as the API takes it. Empty texts are sent as null. */
export type NewAnswerReview = {
  messageId: string;
  verdict: ReviewVerdict;
  corrected_answer: string | null;
  explanation: string | null;
  suitable_for_reuse: boolean;
};

/**
 * Saves a new review. Earlier ones are kept and the latest counts. The employee's chat shows it
 * too, so conversations are read again with the tickets.
 */
export function useReviewAnswer(ticketId: string) {
  return useMutation({
    mutationFn: ({ messageId, ...review }: NewAnswerReview) =>
      api<AnswerReview>(`/messages/${messageId}/review`, {
        method: "POST",
        body: { ticket_id: ticketId, ...review },
      }),
    meta: { showsOwnError: true },
    onSuccess: () => toast.success("Review saved"),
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
    mutationKey: changeKey(id, ENDING.includes(name)),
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
