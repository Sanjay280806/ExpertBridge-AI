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
  kind: "ai_unavailable" | "ai_not_configured" | null;
  question_id: string | null;
  sources: Source[];
  /** For a question: the earlier version that it edits or asks again. */
  replaces: string | null;
  /** For a question: a newer version replaced it. It is kept, but no longer used as context. */
  superseded: boolean;
  /** For an AI answer: the asker's own rating and report. Only the asker sees them. */
  feedback?: Feedback | null;
  report?: OwnReport | null;
} & AnswerFacts;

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
  | "reject";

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
  allowed_actions: TicketAction[];
};

/** One line of the activity timeline. `actor` is null for changes made by the system. */
export type TicketEvent = {
  id: string;
  kind: "created" | "status_changed" | "assigned" | "attachment_added";
  actor: Person | null;
  from_status: TicketStatus | null;
  to_status: TicketStatus | null;
  reason: string | null;
  /** For "assigned": the new mentor, or null when the ticket went back to the queue. */
  mentor: Person | null;
  /** For "attachment_added": the name of the file. */
  file_name?: string | null;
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

export type TicketMessage = { id: string; body: string; created_at: string; sender: Person };

export type Dashboard = {
  employee: { recent_conversations: Conversation[]; open_tickets: Page<TicketSummary> };
  mentor: { unassigned: Page<TicketSummary>; assigned: Page<TicketSummary> } | null;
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
