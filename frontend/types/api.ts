// The shapes that the API returns. Keep in step with backend/app/schemas.py.

export type Permission =
  | "assistant.use"
  | "tickets.create"
  | "tickets.work"
  | "knowledge.manage"
  | "system.view"
  | "answers.review";

export type Page<T> = { items: T[]; total: number };

export type Me = {
  id: string;
  name: string;
  email: string;
  job_title: string | null;
  experience_level: string | null;
  roles: string[];
  permissions: Permission[];
  is_demo: boolean;
  team: Team | null;
};

export type Team = { id: string; name: string; department: string };

export type AccessScope = "organisation" | "team" | "restricted";

export type Access = { scope: AccessScope; teams: Team[]; roles: string[]; people: number };

export type AccessOptions = { teams: Team[]; roles: string[] };

export type Person = { id: string; name: string; job_title: string | null };

export type KnowledgeSource = {
  id: string;
  title: string;
  description: string;
  file_name: string;
  mime_type: string;
  file_size: number;
  status: "pending" | "processing" | "indexed" | "failed" | "archived";
  approval_status: "pending" | "approved" | "rejected";
  error_message: string | null;
  /** The reason given when the document was rejected. */
  review_note: string | null;
  category: Category | null;
  version: number;
  replaces_source_id: string | null;
  expires_at: string | null;
  is_expired: boolean;
  uploaded_at: string;
  processed_at: string | null;
  approved_at: string | null;
  archived_at: string | null;
  owner: Person;
  access: Access;
};

export type Category = { id: string; name: string };

export type SourceState =
  "in_use" | "needs_approval" | "rejected" | "processing" | "failed" | "expired" | "archived";

export type Conversation = {
  id: string;
  title: string;
  status: "active" | "archived";
  created_at: string;
  /** The last activity. */
  updated_at: string;
  /** A question from it was sent to a mentor. */
  escalated: boolean;
};

/** A ticket made from a conversation, with its current status and mentor. */
export type LinkedTicket = {
  id: string;
  ticket_number: string;
  title: string;
  status: TicketStatus;
  assigned_to: Person | null;
};

/** One conversation, with the owner's own tickets from it, oldest first. */
export type ConversationDetail = Conversation & { tickets: LinkedTicket[] };

export type Source = {
  citation_number: number;
  /** Opens the document, if the reader may still use it. */
  source_id?: string | null;
  source_title: string;
  page_or_section: string | null;
  excerpt: string;
};

export type Message = {
  id: string;
  sender_type: "user" | "assistant" | "mentor" | "system";
  content: string;
  content_format: string;
  created_at: string;
  evidence_status: EvidenceStatus | null;
  /** False for older replies where the search found nothing, so the model was not asked. */
  model_asked: boolean;
  simulated: boolean;
  /**
   * For system and mentor messages. "ticket_update" is a notice about the status of a ticket from
   * this conversation; "ticket_resolution" is the mentor's resolution, written by a person.
   */
  kind: "ai_unavailable" | "ai_not_configured" | "ticket_update" | "ticket_resolution" | null;
  question_id: string | null;
  sources: Source[];
  /** For a question: the earlier version that it edits or asks again. */
  replaces: string | null;
  /** For a question: a newer version replaced it. It is kept, but no longer used as context. */
  superseded: boolean;
  /** For an AI answer: the asker's own rating and report. Only the asker sees them. */
  feedback?: Feedback | null;
  report?: OwnReport | null;
  /** For notices and resolutions from a ticket: which ticket. */
  ticket_id: string | null;
  ticket_number: string | null;
  /** For a notice: the status it reports, which may since have changed. */
  ticket_status: TicketStatus | null;
  /** For a mentor's resolution: the mentor's name. */
  sender_name: string | null;
  /** For an AI answer: calculated from mentors' reviews. Null for every other message. */
  review_label: ReviewLabel | null;
  /** For an AI answer: the latest review on one of the asker's own tickets. */
  human_review: HumanReview | null;
} & AnswerFacts;

/** A mentor's verdict on an AI answer (decision D1). "insufficient": not enough evidence. */
export type ReviewVerdict =
  "correct" | "partially_correct" | "incorrect" | "insufficient" | "not_applicable";

/**
 * Calculated from the review records, never stored. "Knowledge-base approved" arrives in slice
 * 4.1.
 */
export type ReviewLabel = "ai_generated" | "human_reviewed" | "human_corrected";

/** One mentor's review of a shared AI answer. The answer itself is never changed. */
export type AnswerReview = {
  id: string;
  /** Null if the answer was deleted later. */
  message_id: string | null;
  ticket_id: string;
  verdict: ReviewVerdict;
  corrected_answer: string | null;
  /** What was missing or wrong. Optional only for a correct answer. */
  explanation: string | null;
  suitable_for_reuse: boolean;
  reviewer: Person;
  created_at: string;
  label: ReviewLabel;
};

/** The latest review of an AI answer, as the asker sees it under the answer in the chat. */
export type HumanReview = Pick<
  AnswerReview,
  "verdict" | "corrected_answer" | "explanation" | "created_at" | "label"
> & {
  reviewer_name: string;
  ticket_id: string;
  ticket_number: string;
};

export type Rating = "helpful" | "not_helpful";
export type Feedback = { rating: Rating; reason: string | null };
export type ReportReason = "inaccurate" | "unsafe" | "outdated";
export type OwnReport = { reason: ReportReason; details: string | null; created_at: string };

/** A reported answer as reviewers see it: only the question and the answer (D15). */
export type AnswerReport = {
  id: string;
  reason: ReportReason;
  details: string | null;
  status: "open" | "closed";
  created_at: string;
  question: string | null;
  answer: SharedAnswer | null;
};

export type EvidenceStatus =
  "supported" | "partially_supported" | "insufficient" | "conflicting" | "general_knowledge_only";

/** The structured parts of an AI answer, beside its text. Empty for other messages. */
export type AnswerFacts = {
  summary: string;
  /** General background that is not from company documents, so it never has a source. */
  general_explanation: string;
  needs_clarification: boolean;
  clarifying_question: string | null;
  recommend_escalation: boolean;
  escalation_reason: string | null;
  /** Why a mentor is recommended, one reason each. */
  escalation_reasons: string[];
  risk_level: "low" | "medium" | "high" | null;
  category: string | null;
  suggested_next_steps: string[];
  /** The search found no approved document that the asker may read. */
  no_internal_source: boolean;
};

export type AskResult = { question: Message; reply: Message };

export type TicketPriority = "low" | "normal" | "high" | "urgent";

export type TicketStatus =
  | "draft"
  | "submitted"
  | "open"
  | "assigned"
  | "in_progress"
  | "waiting_for_employee"
  | "resolved"
  | "closed"
  | "reopened"
  | "cancelled"
  | "rejected";

export type TicketAction =
  | "edit"
  | "submit"
  | "claim"
  | "accept"
  | "decline"
  | "assign"
  | "reply"
  | "attach"
  | "request_information"
  | "resume"
  | "resolve"
  | "close"
  | "reopen"
  | "cancel"
  | "reject"
  /** Add an internal note that only mentors see. */
  | "note"
  /** Review a shared AI answer. Only the assigned mentor, once they work on the ticket. */
  | "review_answer";

export type TicketSummary = {
  id: string;
  ticket_number: string;
  title: string;
  priority: TicketPriority;
  status: TicketStatus;
  created_by: Person;
  assigned_to: Person | null;
  category: Category | null;
  created_at: string;
  updated_at: string;
  /** The first reply or resolution from a mentor. */
  first_response_at: string | null;
};

/** Counts for one list, only of tickets the user may see. */
export type TicketCounts = {
  total: number;
  by_status: Partial<Record<TicketStatus, number>>;
  by_priority: Partial<Record<TicketPriority, number>>;
  workload: {
    active: number;
    resolved_last_30_days: number;
    average_first_response_minutes: number | null;
  } | null;
};

export type SharedAnswer = Pick<
  Message,
  "content" | "evidence_status" | "simulated" | "created_at" | "sources"
> &
  AnswerFacts & {
    /** null for tickets from before this was saved. */
    model_asked: boolean | null;
  };

/** One message copied into a ticket. `id` is null for tickets from before slice 3.2. */
export type SharedMessage = {
  id: string | null;
  sender_type: "user" | "assistant";
  content: string;
  created_at: string | null;
  answer: SharedAnswer | null;
  /** For an AI answer: calculated from the reviews on this ticket. Null for questions. */
  review_label: ReviewLabel | null;
};

/** Exactly the messages the employee chose to share (D14). */
export type SharedContext = { messages: SharedMessage[] };

export type Mentor = Person & {
  team: string | null;
  expertise_tags: string[];
  availability_status: "available" | "busy" | "away";
  accepting_requests: boolean;
};

export type TicketFormOptions = {
  categories: Category[];
  teams: Team[];
  mentors: Mentor[];
};

export type Ticket = TicketSummary & {
  description: string;
  category: Category | null;
  tags: string[];
  attempted_steps: string | null;
  expected_outcome: string | null;
  urgent_reason: string | null;
  preferred_mentor: Person | null;
  preferred_team: Team | null;
  shared_context: SharedContext | null;
  resolution_summary: string | null;
  resolved_at: string | null;
  closed_at: string | null;
  /** Why the ticket is with its mentor, or waits in the queue. */
  routing_reason: string | null;
  /** The conversation the ticket came from. Only for the employee who asked; null for mentors. */
  conversation_id: string | null;
  allowed_actions: TicketAction[];
  /** Mentors' reviews of the shared AI answers, newest first. */
  answer_reviews: AnswerReview[];
};

/** One line of the activity timeline. `actor` is null for changes made by the system. */
export type TicketEvent = {
  id: string;
  kind: "created" | "status_changed" | "assigned" | "attachment_added" | "answer_reviewed";
  actor: Person | null;
  from_status: TicketStatus | null;
  to_status: TicketStatus | null;
  reason: string | null;
  /** For "assigned": the new mentor, or null when the ticket went back to the queue. */
  mentor: Person | null;
  /** For "attachment_added": the name of the file. */
  file_name?: string | null;
  /** For "answer_reviewed": the mentor's verdict. The review itself is on the ticket. */
  verdict?: ReviewVerdict | null;
  created_at: string;
};

/** A file on a ticket, or on one reply when `message_id` is set. */
export type TicketAttachment = {
  id: string;
  message_id: string | null;
  file_name: string;
  mime_type: string;
  size: number;
  uploaded_by: Person;
  created_at: string;
};

/** A reply, or for mentors an internal note, which the employee never receives. */
export type TicketMessage = {
  id: string;
  body: string;
  visibility: "public" | "internal";
  created_at: string;
  sender: Person;
};

/** Each type can be switched off by the user, so it is also the key of a preference. */
export type NotificationType =
  | "ticket_assigned"
  | "ticket_urgent"
  | "ticket_reply"
  | "ticket_information_requested"
  | "ticket_status_changed"
  | "ticket_resolved"
  | "ticket_reopened";

/** Never holds the text of a reply or note: only the ticket's number, its title and who acted. */
export type AppNotification = {
  id: string;
  type: NotificationType;
  title: string;
  body: string;
  /** What opens on a click. The ticket page checks access again. */
  target_type: "ticket";
  target_id: string;
  /** Null while unread. */
  read_at: string | null;
  created_at: string;
};

/** `total` counts the chosen filter, `unread` always counts every unread notification. */
export type NotificationPage = Page<AppNotification> & { unread: number };

export type NotificationPreference = {
  key: NotificationType;
  label: string;
  description: string;
  enabled: boolean;
};

/** Something a mentor did on one of the user's own tickets. Never an internal note. */
export type MentorFeedback = {
  kind: "reply" | "resolution" | "review";
  ticket_id: string;
  ticket_number: string;
  ticket_title: string;
  mentor: Person;
  /** The beginning of the text, without Markdown marks. */
  excerpt: string;
  /** Only for "review". */
  verdict: ReviewVerdict | null;
  label: ReviewLabel | null;
  created_at: string;
};

export type Dashboard = {
  employee: {
    recent_conversations: Conversation[];
    open_tickets: Page<TicketSummary>;
    /** Newest first. */
    recent_mentor_feedback: MentorFeedback[];
    /** `latest` holds the newest ones, read or not. */
    notifications: { unread: number; latest: AppNotification[] };
  };
  mentor: {
    unassigned: Page<TicketSummary>;
    assigned: Page<TicketSummary>;
    /** Routed or assigned to this mentor, who has not accepted or declined yet. */
    awaiting_acceptance: Page<TicketSummary>;
    waiting_for_employee: number;
    queue_counts: TicketCounts;
    /** With the workload and response time. */
    own_counts: TicketCounts;
  } | null;
  knowledge: { in_use: number; awaiting_approval: Page<KnowledgeSource>; failed: number } | null;
};

export type AIMode = "live" | "simulated" | "not_configured";

export type Health = {
  status: "ok" | "degraded" | "down";
  components: Record<string, "up" | "down" | "not_configured" | "simulated"> | null;
};

export type AITest = { reply: string; provider: string; model: string; duration_ms: number };

export type ComponentStatus = "up" | "down" | "not_configured" | "simulated";

export type EvaluationSummary = {
  answerable: number;
  unanswerable: number;
  found: number;
  ranked_first: number;
  stopped_by_search: number;
  missing_documents: string[];
  /** Only in runs that also asked the model. */
  answered_with_correct_source?: number;
  correctly_refused?: number;
  no_answer?: number;
  median_seconds?: number | null;
};

export type EvaluationRun = {
  id: string;
  kind: "search" | "answers";
  search_model: string;
  answer_provider: string | null;
  answer_model: string | null;
  prompt_version: string | null;
  min_relevance: number;
  question_count: number;
  summary: EvaluationSummary;
  created_at: string;
};

export type AIHealth = {
  model_status: ComponentStatus;
  provider: string;
  model: string | null;
  prompt_version: string;
  search_status: ComponentStatus;
  search_model: string;
  min_relevance: number;
  documents_in_use: number;
  latest_evaluation: EvaluationRun | null;
};

export type IngestionHealth = {
  worker_status: ComponentStatus;
  counts: Record<KnowledgeSource["status"], number>;
  failed: Page<KnowledgeSource>;
};
