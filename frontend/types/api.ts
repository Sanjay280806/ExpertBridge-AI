// The shapes that the API returns. Keep in step with backend/app/schemas.py.

export type Permission =
  | "assistant.use"
  | "tickets.create"
  | "tickets.work"
  | "knowledge.manage"
  | "system.view"
  | "answers.review"
  | "learning.manage"
  | "learning.assign"
  | "mentors.request"
  | "mentoring.provide"
  /** Write articles: from a ticket they resolved, or without a ticket. */
  | "articles.propose"
  /** Approve or reject articles, never one they wrote, own or changed (decision D16). */
  | "articles.review"
  /** List, invite, edit and deactivate people, and switch self-registration (slice 6.1). */
  | "users.manage"
  /** Categories, tags, routing rules and escalation settings (slice 6.4). */
  | "escalation.manage"
  /** A reviewer leading a team, while the organisation allows team leads to manage (slice 6.4). */
  | "team.lead"
  /** Write announcements (slice 6.5). */
  | "announcements.manage"
  /** Search the audit log and see the configuration (slice 6.6). */
  | "audit.view"
  /** Retention and the access policy for private content (slice 6.7). */
  | "privacy.manage"
  /** Figures for the whole organisation (slice 6.9). */
  | "analytics.view";

export type Page<T> = { items: T[]; total: number };

export type Me = {
  id: string;
  name: string;
  email: string;
  job_title: string | null;
  experience_level: string | null;
  /** The day the person started, such as "2026-09-01". */
  onboarding_date: string | null;
  /** Your own uploaded picture. The address changes with each new one. */
  avatar_url: string | null;
  roles: string[];
  permissions: Permission[];
  is_demo: boolean;
  team: Team | null;
  /** The team's department, or the person's own when they have no team. */
  department: string | null;
  /** False until the welcome steps are done. Until then every page leads to /welcome. */
  onboarding_completed: boolean;
  /** Such as "Asia/Kolkata". Empty: the time zone of the device (slice 7.1). */
  time_zone?: string | null;
  language?: Language;
  answer_language?: AnswerLanguage;
};

/** The languages of the interface (slice 7.6). */
export type Language = "en" | "hi" | "ta";
/** "auto" answers in the language of the question. */
export type AnswerLanguage = "auto" | Language;

/** The fields a person may change in their own profile. Roles and teams are not among them. */
export type ProfileChanges = Partial<
  Pick<
    Me,
    | "name"
    | "email"
    | "job_title"
    | "experience_level"
    | "onboarding_date"
    | "time_zone"
    | "language"
    | "answer_language"
  >
> & { current_password?: string };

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
  /** Set instead of `source_id` for an approved article: the source is "Knowledge-base approved". */
  article_id?: string | null;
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
 * Calculated from the review records, never stored. "Knowledge-base approved" is the label of a
 * source, see `Source`.
 */
export type ReviewLabel = "ai_generated" | "human_reviewed" | "human_corrected";

/** One person's review of an AI answer. The answer itself is never changed. */
export type Review = {
  id: string;
  verdict: ReviewVerdict;
  corrected_answer: string | null;
  /** What was missing or wrong. Optional only for a correct answer. */
  explanation: string | null;
  suitable_for_reuse: boolean;
  reviewer: Person;
  created_at: string;
  label: ReviewLabel;
};

/** A review as the API takes it. Empty texts are sent as null. */
export type NewReview = Pick<
  Review,
  "verdict" | "corrected_answer" | "explanation" | "suitable_for_reuse"
>;

/** By the mentor of a ticket, of an AI answer that the employee shared on it. */
export type AnswerReview = Review & {
  /** Null if the answer was deleted later. */
  message_id: string | null;
  ticket_id: string;
};

/** The latest review of an AI answer, as the asker sees it under the answer in the chat. */
export type HumanReview = Pick<
  Review,
  "verdict" | "corrected_answer" | "explanation" | "created_at" | "label"
> & {
  reviewer_name: string;
  /** The ticket of the mentor. Null for a reviewer, who checked it because the asker reported it. */
  ticket_id: string | null;
  ticket_number: string | null;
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
  /** The latest one. An open report has none. */
  review: Review | null;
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
  | "review_answer"
  /** Write an article from a resolved or closed ticket that has none yet. Only its mentor. */
  | "propose_article";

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
  /** The organisation's default, preselected in a new ticket (slice 6.4). */
  default_priority: "low" | "normal" | "high";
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
  /** The article written from this ticket, if the reader may open it. */
  article: ArticleLink | null;
  /**
   * Only for the ticket's mentor, when its article is not open to them: whom to ask for it.
   * A ticket has at most one article, so this mentor cannot write another one.
   */
  article_owner: Person | null;
};

/** "archived" is used from slice 4.6. */
export type ArticleStatus = "draft" | "pending_review" | "approved" | "rejected" | "archived";

export type ArticleSummary = {
  id: string;
  title: string;
  summary: string;
  status: ArticleStatus;
  /** A draft that a reviewer sent back. False again once somebody has changed it. */
  changes_requested: boolean;
  /** Counts the approved texts. A draft has the number that it gets when it is approved. */
  version: number;
  /** Replaces the text of an approved article, once it is approved itself. */
  is_new_version: boolean;
  category: Category | null;
  tags: string[];
  author: Person;
  /** Looks after the article, and can change and submit it like the author. */
  owner: Person;
  /** Who may read it and get AI answers from it, once it is approved. */
  access: Access;
  created_at: string;
  updated_at: string;
  /** When it was approved. */
  published_at: string | null;
};

/** An article in a list. */
export type ArticleListItem = ArticleSummary & {
  /** False for a waiting article that the user wrote, owns or changed: another reviewer decides. */
  can_review: boolean;
  /** How many readers reported it. Only in the list of reported articles, otherwise null. */
  open_flags: number | null;
};

/** "changes_requested" makes the article a draft again, which its author changes and sends again. */
export type ArticleDecision = "approved" | "rejected" | "changes_requested";

/** One decision about an article. The last two take an approved article out of use, and back. */
export type ArticleReview = {
  id: string;
  decision: ArticleDecision | "archived" | "restored";
  /** Only an approved or restored article can be without. */
  comments: string | null;
  reviewer: Person;
  created_at: string;
};

export type ArticleAction =
  | "edit"
  | "submit"
  | "new_version"
  | "review"
  | "retry_indexing"
  | "rate"
  | "flag"
  | "close_flags"
  | "archive"
  | "restore";

/** POST /knowledge/articles/{id}/feedback. A comment is only kept for "not helpful". */
export type ArticleFeedback = { helpful: boolean; comment: string | null };

/** POST /knowledge/articles/{id}/flag. The comment says what is wrong. */
export type ArticleProblem = "outdated" | "incorrect";
export type NewArticleFlag = { reason: ArticleProblem; comment: string };

/** A report of a reader. It does not say who it was. */
export type ArticleFlag = NewArticleFlag & { id: string; version: number; created_at: string };

export type ArticleQuality = {
  /** Ratings of the current version. */
  helpful: number;
  not_helpful: number;
  /** What readers missed, the newest first. */
  comments: { comment: string; created_at: string }[];
  /** How often readers opened the article, and in how many AI answers it was cited. */
  views: number;
  citations: number;
};

export type ArticleLink = { id: string; title: string; status: ArticleStatus };

export type Article = ArticleSummary & {
  body_markdown: string;
  /** What is different in a new version. Null for every other article. */
  change_summary: string | null;
  /** For a new version: the approved article it belongs to, if the reader may open that one. */
  revises: ArticleLink | null;
  /** The version of this article that nobody approved yet, if the reader may open it. */
  next_version: (ArticleLink & { version: number; changes_requested: boolean }) | null;
  approved_by: Person | null;
  /** Only when the reader may open that ticket. */
  source_ticket: { id: string; ticket_number: string } | null;
  /** Only documents that the reader may open too. */
  related_documents: RelatedDocument[];
  /** Approved articles about the same topic that the reader may open, the closest first. */
  related_articles: ArticleLink[];
  /** The reader's own rating of the current version. */
  own_feedback: ArticleFeedback | null;
  /** The reader's own report, until it is closed. */
  own_flag: (NewArticleFlag & { created_at: string }) | null;
  /**
   * The rest is empty for everybody but the people who look after the article: its author and
   * owner, reviewers and knowledge managers. First the decisions, newest first.
   */
  reviews: ArticleReview[];
  /** Whether the AI can find the article. It uses the article only when it is "ready". */
  search_state: "preparing" | "ready" | "failed" | null;
  /** Reports that nobody has dealt with yet, the longest waiting first. */
  open_flags: ArticleFlag[];
  /** Null before approval. */
  quality: ArticleQuality | null;
  allowed_actions: ArticleAction[];
};

/** GET /knowledge/articles/topics. Counts only the approved articles that the reader may open. */
export type ArticleTopics = {
  total: number;
  /** By name. */
  categories: { category: Category; articles: number }[];
  /** The most used ones first. */
  tags: { name: string; articles: number }[];
};

/** GET /knowledge/articles/{id}/versions: an approved version. Newest first. */
export type ArticleVersion = {
  version: number;
  /** Of an earlier version, only for the author, the owner and reviewers: it may name more. */
  title: string | null;
  /** Null for the first version, and for an earlier version as for its title. */
  change_summary: string | null;
  changed_by: Person;
  approved_by: Person | null;
  approved_at: string;
  /** The text, only for the author, the owner and reviewers. */
  summary: string | null;
  body_markdown: string | null;
};

export type RelatedDocument = { id: string; title: string };

/** Who an article or document is for, as the API takes it. */
export type AccessInput = { scope: AccessScope; team_ids: string[]; roles: string[] };

/** The whole form of an article. Every field is sent with every save. */
export type ArticleInput = {
  title: string;
  summary: string;
  body_markdown: string;
  category_id: string | null;
  /** At most 5, each up to 30 characters. The API removes "#", capitals and repeats. */
  tags: string[];
  /** One of `ArticleFormOptions.owners`. Null is the author. */
  owner_user_id: string | null;
  /** At most 10 can be chosen, from GET /knowledge/articles/documents. */
  related_source_ids: string[];
  access: AccessInput;
  /** What is different in a new version, where it is required. Null for every other article. */
  change_summary: string | null;
};

/** POST /knowledge/articles. Without a ticket, `source_ticket_id` is null. */
export type NewArticleInput = ArticleInput & { source_ticket_id: string | null };

/**
 * PATCH /knowledge/articles/{id}, and POST /knowledge/articles/{id}/versions for the first text of a
 * new version. 409 ARTICLE_CHANGED when somebody changed the article since.
 */
export type ArticleChange = ArticleInput & {
  /** `updated_at` of the article that the form started from. */
  seen_updated_at: string;
  /** The related documents that the form started with. It cannot remove any others. */
  seen_source_ids: string[];
};

/** POST /knowledge/articles/{id}/submit-review. 409 ARTICLE_CHANGED as for a change. */
export type ArticleSubmission = {
  /** `updated_at` of the article that the writer saw. */
  seen_updated_at: string;
};

/** GET /knowledge/articles/form-options. Only for people who may write articles. */
export type ArticleFormOptions = {
  categories: Category[];
  teams: Team[];
  roles: string[];
  /** Everyone who may look after an article. */
  owners: Person[];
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
  | "ticket_reopened"
  | "article_submitted"
  | "article_reviewed"
  | "article_assigned"
  | "article_flagged"
  | "answer_reviewed"
  | "learning_assigned"
  | "mentor_request_received"
  | "mentor_request_accepted"
  | "mentor_request_declined"
  /** For administrators: someone asked for a new password (slice 6.2). */
  | "password_reset_requested"
  /** Your password was changed with a reset link. */
  | "password_changed"
  /** An administrator chose your mentor, or made you someone's mentor (slice 6.3). */
  | "mentor_assigned"
  | "mentee_assigned"
  | "announcement"
  /** Mentoring sessions (slice 7.1). */
  | "session_requested"
  | "session_proposed"
  | "session_confirmed"
  | "session_declined"
  | "session_cancelled";

/** Never holds the text of a reply, note or review: only what it is about and who acted. */
export type AppNotification = {
  id: string;
  type: NotificationType;
  title: string;
  body: string;
  /** What opens on a click. The page checks access again. */
  target_type:
    | "ticket"
    | "article"
    | "conversation"
    | "learning_module"
    | "mentor_request"
    | "user"
    | "announcement"
    | "mentoring_session";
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
  /** Sent by email too (slice 7.7). Null when email is not set up or cannot reach you. */
  email?: boolean | null;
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
  /** Showing now, newest first (slice 6.5). */
  announcements?: Announcement[];
  employee: {
    recent_conversations: Conversation[];
    open_tickets: Page<TicketSummary>;
    /** Newest first. */
    recent_mentor_feedback: MentorFeedback[];
    /** `latest` holds the newest ones, read or not. */
    notifications: { unread: number; latest: AppNotification[] };
    /** The biggest skill gaps first, at most three. */
    learning_recommendations: Recommendation[];
    /** Assigned or recommended by a mentor or administrator, not finished yet. At most three. */
    learning_assignments: MyAssignment[];
    learning_counts: LearningCounts;
    /** Slice 5.8: your active mentor, and your open request to become someone's mentee. */
    my_mentor: MentorProfile | null;
    mentor_request: MentorRequest | null;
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
  reviewer: {
    /** Of all employees and all AI answers together. */
    ratings: { helpful: number; not_helpful: number };
    /** The longest waiting first. */
    awaiting_review: Page<ArticleListItem>;
    reported_articles: number;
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

// --- Learning (slice 5.1) ----------------------------------------------------------------------

/** 1 "New to it" to 5 "Expert". */
export type SkillLevel = 1 | 2 | 3 | 4 | 5;

/** A skill with your own levels. Nobody else's levels are ever sent. */
export type Skill = {
  id: string;
  name: string;
  description: string | null;
  category: string | null;
  target_level: number;
  self_assessed_level: number | null;
  /** From passed quizzes only. */
  assessed_level: number | null;
  current_level: number | null;
  /** Chosen by you as a skill to develop. */
  is_learning_goal: boolean;
};

export type Difficulty = "beginner" | "intermediate" | "advanced";

export type Enrollment = {
  status: "enrolled" | "completed";
  enrolled_at: string;
  completed_at: string | null;
  completed_lessons: number;
};

export type LearningModule = {
  id: string;
  title: string;
  description: string | null;
  skill_id: string;
  skill_name: string;
  difficulty: Difficulty;
  estimated_minutes: number;
  lesson_count: number;
  question_count: number;
  enrollment: Enrollment | null;
};

export type Lesson = {
  id: string;
  title: string;
  content_markdown: string;
  sort_order: number;
  completed: boolean;
};

/** Never the correct option: that comes only with a result. */
export type QuizQuestion = { id: string; question: string; options: string[] };

export type QuizAttempt = {
  id: string;
  module_id: string;
  module_title: string;
  /** 1 for the first attempt at this quiz, 2 for the second, and so on. */
  number: number;
  score: number;
  total_questions: number;
  percent: number;
  passed: boolean;
  attempted_at: string;
  /** False for attempts made before answers were kept. */
  can_review: boolean;
};

export type LearningModuleDetail = LearningModule & {
  lessons: Lesson[];
  questions: QuizQuestion[];
  /** Newest first. */
  attempts: QuizAttempt[];
  pass_percent: number;
  /** Modules to complete first (slice 7.5). Advice: it never locks anything. */
  prerequisites?: { id: string; title: string; completed: boolean }[];
};

/** Modules in a recommended order, with your own progress (slice 7.5). */
export type LearningPath = {
  id: string;
  title: string;
  description: string;
  steps: {
    module: LearningModule;
    /** Titles of modules to complete first that you have not completed. */
    complete_first: string[];
  }[];
  completed_steps: number;
  estimated_minutes: number;
  /** Null when the path is done. */
  next_module_id: string | null;
  reasons: string[];
};

export type QuizQuestionResult = {
  question_id: string;
  question: string;
  options: string[];
  chosen: number | null;
  correct_option: number;
  correct: boolean;
  explanation: string | null;
};

export type QuizResult = {
  attempt: QuizAttempt;
  results: QuizQuestionResult[];
  module: LearningModuleDetail;
  skill: Skill;
};

/** One of your own past attempts, as it was answered. `results` is null when not kept. */
export type QuizReview = {
  attempt: QuizAttempt;
  results: QuizQuestionResult[] | null;
};

export type Recommendation = {
  module: LearningModule;
  skill_id: string;
  skill_name: string;
  /** Each sentence is one reason, in order. */
  reasons: string[];
};

export type LearningProgress = {
  skills: Skill[];
  /** The modules you enrolled in, newest first. */
  modules: LearningModule[];
  completed_modules: number;
  in_progress_modules: number;
  completed_lessons: number;
  /** Newest first. */
  attempts: QuizAttempt[];
};

// --- Onboarding (slice 5.3) --------------------------------------------------------------------

export type AssignedMentor = Mentor & { bio: string };

export type Onboarding = {
  completed: boolean;
  /** Null when no mentor has been assigned yet. */
  mentor: AssignedMentor | null;
  categories: Category[];
  skills: Skill[];
  interests: string[];
  learning_goals: string[];
};

/** Everything is optional. Job title and experience change only when sent. */
export type OnboardingChoices = {
  job_title?: string | null;
  experience_level?: string | null;
  interests: string[];
  learning_goals: string[];
};

// --- Learning content management (slice 5.4) ---------------------------------------------------

export type ModuleStatus = "draft" | "published" | "archived";

export type ManagedModuleSummary = {
  id: string;
  title: string;
  description: string;
  skill_id: string;
  skill_name: string;
  difficulty: Difficulty;
  estimated_minutes: number;
  status: ModuleStatus;
  lesson_count: number;
  question_count: number;
  /** Counts only, never who. */
  enrolled: number;
  completed: number;
  updated_at: string;
};

export type ManagedLesson = {
  id: string;
  title: string;
  content_markdown: string;
  sort_order: number;
};

/** With the answer: only learning managers receive this. */
export type ManagedQuestion = {
  id: string;
  question: string;
  options: string[];
  correct_option: number;
  explanation: string;
  sort_order: number;
};

export type ManagedModule = ManagedModuleSummary & {
  lessons: ManagedLesson[];
  questions: ManagedQuestion[];
  prerequisites?: ModuleRef[];
};

export type ModuleRef = { id: string; title: string; status: ModuleStatus };

export type ManagedPath = {
  id: string;
  title: string;
  description: string;
  status: ModuleStatus;
  steps: ModuleRef[];
  updated_at: string;
};

/** `module_ids` is the whole path in its order. */
export type PathFields = {
  title?: string;
  description?: string;
  module_ids?: string[];
  status?: ModuleStatus;
};

export type ModuleFields = Pick<
  ManagedModuleSummary,
  "title" | "description" | "skill_id" | "difficulty" | "estimated_minutes"
>;

export type QuestionFields = Pick<
  ManagedQuestion,
  "question" | "options" | "correct_option" | "explanation"
>;

// --- Goals, interests, rating history and assignments (slice 5.6) ------------------------------

export type SkillRating = {
  skill_id: string;
  skill_name: string;
  level: SkillLevel;
  created_at: string;
};

export type Interests = { categories: Category[]; selected: string[] };

/** Only what is needed to choose the person. Never their progress. */
export type Learner = { id: string; name: string; job_title: string | null; team: string | null };

export type AssignmentKind = "recommended" | "assigned";

export type AssignmentFields = {
  user_id: string;
  module_id: string;
  kind: AssignmentKind;
  note: string;
  due_date: string | null;
};

/** For the person who sent it. Never the learner's progress. */
export type GivenAssignment = {
  id: string;
  learner: Learner;
  module_id: string;
  module_title: string;
  skill_name: string;
  difficulty: Difficulty;
  kind: AssignmentKind;
  note: string;
  due_date: string | null;
  assigned_by: string | null;
  created_at: string;
};

/** For the learner, with their own progress in `module.enrollment`. */
export type MyAssignment = {
  id: string;
  module: LearningModule;
  kind: AssignmentKind;
  note: string;
  due_date: string | null;
  /** "Your mentor Meera Iyer", or an administrator's name. */
  by: string;
  created_at: string;
};

export type LearningCounts = {
  in_progress_modules: number;
  completed_modules: number;
  open_assignments: number;
};

// --- Progress over time, sharing and confidence checks (slice 5.7) -----------------------------

export type ProgressEventKind = "enrolled" | "lesson" | "completed" | "quiz" | "rating";

export type ProgressEvent = {
  at: string;
  kind: ProgressEventKind;
  text: string;
  module_id: string | null;
};

export type Sharing = {
  /** Null without a mentor: there is nobody to share with. */
  mentor: { id: string; name: string; job_title: string | null } | null;
  shared: boolean;
  shared_since: string | null;
};

export type Mentee = { learner: Learner; shared: boolean; shared_since: string | null };

/** Only while the junior shares it with you. Never their confidence checks. */
export type SharedProgress = {
  learner: Learner;
  shared_since: string;
  progress: LearningProgress;
  /** Newest first. */
  history: ProgressEvent[];
};

export type LearningSettings = { confidence_checks: boolean };

export type ConfidenceSubject = "module" | "ticket";
export type ConfidenceStage = "before" | "after";

/** Only ever your own. */
export type ConfidenceCheck = {
  id: string;
  subject_type: ConfidenceSubject;
  subject_id: string;
  /** The module's title, or the ticket's number and title. */
  subject_title: string;
  stage: ConfidenceStage;
  rating: number;
  created_at: string;
};

// --- Mentor directory and requests (slice 5.8) -------------------------------------------------

export type Availability = "available" | "busy" | "away";

/** Only what the organisation permits: no email, no workload, no tickets. */
export type MentorProfile = Mentor & {
  bio: string;
  /** For people to read. */
  working_hours: string | null;
  /** For routing and the session form (slice 7.4). */
  schedule?: WorkSchedule | null;
};

/** Days count from 0 for Monday. An end before the start means past midnight. */
export type WorkSchedule = { days: number[]; start: string; end: string; time_zone: string };

export type MentorFilterOptions = {
  skills: { id: string; name: string }[];
  categories: Category[];
  teams: Team[];
};

export type MentorFilters = { search: string; skillId: string; categoryId: string; teamId: string };

export type MentorProfileFields = {
  bio: string;
  expertise_tags: string[];
  availability_status: Availability;
  working_hours: string | null;
  schedule: WorkSchedule | null;
  accepting_requests: boolean;
};

// --- Mentoring sessions (slice 7.1) --------------------------------------------------------------

export type SessionSlot = { start_at: string; end_at: string };

export type SessionAction =
  "accept" | "propose" | "decline" | "confirm" | "cancel" | "set_location";

export type MentoringSession = {
  id: string;
  junior: Person;
  mentor: Person;
  topic: string;
  notes: string;
  status: "requested" | "proposed" | "confirmed" | "declined" | "cancelled";
  /** The times the junior asked for. */
  slots: SessionSlot[];
  /** The proposed or agreed time. Null while it is only requested. */
  start_at: string | null;
  end_at: string | null;
  time_zone: string;
  location: string | null;
  response_note: string | null;
  cancelled_by_me: boolean;
  ticket_id: string | null;
  ticket_number: string | null;
  is_over: boolean;
  /** What you may do now. */
  allowed_actions: SessionAction[];
  created_at: string;
};

export type NewMentoringSession = {
  mentor_id: string;
  topic: string;
  notes: string;
  slots: SessionSlot[];
  time_zone: string;
  ticket_id: string | null;
};

export type SessionChange = {
  action: SessionAction;
  slot?: SessionSlot;
  note?: string;
  location?: string;
};

export type MentorRequestStatus = "pending" | "accepted" | "declined" | "cancelled";

export type MentorRequest = {
  id: string;
  junior: Person;
  mentor: Person;
  message: string;
  status: MentorRequestStatus;
  /** Only for a declined request. */
  decision_reason: string | null;
  created_at: string;
  decided_at: string | null;
};

// --- People (slice 6.1) ---------------------------------------------------------------------

export type RoleName = "junior" | "mentor" | "reviewer" | "admin";

/** What an administrator sees about a person: never their conversations, tickets or progress. */
export type AdminUser = {
  id: string;
  name: string;
  email: string;
  job_title: string | null;
  experience_level: string | null;
  roles: string[];
  team: Team | null;
  /** The team's department, or the person's own without a team. */
  department: DepartmentRef | null;
  /** A junior's active mentor. */
  mentor: { id: string; name: string; job_title: string | null } | null;
  /** A mentor's expertise. Empty for everyone else. */
  expertise_tags: string[];
  is_active: boolean;
  is_demo: boolean;
  onboarding_completed: boolean;
  created_at: string;
  last_login_at: string | null;
};

export type AdminUserFields = {
  name?: string;
  email?: string;
  job_title?: string | null;
  experience_level?: string | null;
};

export type DepartmentRef = { id: string; name: string };

export type PeopleOptions = {
  roles: { name: RoleName; description: string }[];
  teams: Team[];
  departments: DepartmentRef[];
  /** Active people with the mentor role. */
  mentors: { id: string; name: string; job_title: string | null }[];
};

export type InvitationStatus = "pending" | "expired" | "accepted" | "revoked";

export type Invitation = {
  id: string;
  email: string;
  name: string;
  role: RoleName;
  team: Team | null;
  job_title: string | null;
  invited_by: { id: string; name: string; job_title: string | null } | null;
  created_at: string;
  expires_at: string;
  status: InvitationStatus;
};

/** The link is returned only once, when the invitation is made. */
/** `emailed`: the person also got the link by email (slice 7.7). */
export type CreatedInvitation = Invitation & { link: string; emailed?: boolean };

export type InvitationFields = {
  email: string;
  name: string;
  role: RoleName;
  team_id: string | null;
  job_title: string | null;
};

/** What the invited person sees before choosing a password. */
export type InvitationLookup = {
  name: string;
  email: string;
  role: RoleName;
  team: string | null;
  expires_at: string;
};

export type Registration = { enabled: boolean };

// --- Password resets (slice 6.2) ------------------------------------------------------------

/** Returned once to the administrator who issues it. */
export type ResetLink = {
  link: string;
  expires_at: string;
  /** The person also got it by email (slice 7.7). */
  emailed?: boolean;
};

/** What the person sees before choosing a new password. */
export type ResetLookup = { name: string; email: string; expires_at: string };

// --- Teams and departments (slice 6.3) ------------------------------------------------------

export type AdminDepartment = {
  id: string;
  name: string;
  description: string;
  teams: number;
  /** Active people in it. */
  people: number;
};

export type AdminTeam = {
  id: string;
  name: string;
  description: string;
  department: DepartmentRef;
  /** Active members. */
  members: number;
};

// --- Categories, tags, routing rules and escalation settings (slice 6.4) ----------------------

export type AdminCategory = {
  id: string;
  name: string;
  description: string;
  /** Extra words that suggest this category for a question. */
  keywords: string[];
  active: boolean;
  tickets: number;
  rules: number;
};

export type AdminTag = { id: string; name: string; tickets: number; articles: number };

export type EscalationSettings = {
  unresolved_attempts: number;
  default_priority: "low" | "normal" | "high";
  team_leads_manage: boolean;
  /** Open tickets a mentor gets at most from routing (slice 7.4). 0: no limit. */
  mentor_ticket_limit?: number;
  respect_working_hours?: boolean;
  /** After how many hours a waiting ticket gets a suggestion. 0: never. */
  suggest_after_hours?: number;
};

/** A ticket that may be better off with another mentor (slice 7.4). Never its title. */
export type TicketSuggestion = {
  ticket_id: string;
  ticket_number: string;
  category: string | null;
  priority: TicketPriority;
  status: "open" | "assigned" | "in_progress";
  waiting_hours: number;
  current_mentor: Person | null;
  suggested_mentor: Person;
  reason: string;
  /** False for an administrator, who may move the ticket but not read it. */
  can_open: boolean;
};

export type RoutingRule = {
  id: string;
  position: number;
  category: { id: string; name: string; active: boolean } | null;
  tag: string | null;
  mentor: Person;
  active: boolean;
  created_at: string;
};

export type TeamLeadView = {
  team: Team;
  members: { id: string; name: string; job_title: string | null; mentor: Person | null }[];
  mentors: { id: string; name: string; job_title: string | null; in_team: boolean }[];
  categories: Category[];
};

// --- Announcements (slice 6.5) ------------------------------------------------------------------

export type Announcement = {
  id: string;
  title: string;
  body: string;
  starts_at: string;
  ends_at: string | null;
  author: Person | null;
};

export type AdminAnnouncement = Announcement & {
  status: "scheduled" | "showing" | "ended" | "withdrawn";
  notified_at: string | null;
  withdrawn_at: string | null;
  created_at: string;
};

// --- Audit log and configuration (slice 6.6) ---------------------------------------------------

export type AuditEntry = {
  id: string;
  action: string;
  entity_type: string;
  entity_id: string | null;
  /** A document's title, a person's name and so on; null for tickets and conversations. */
  entity_name: string | null;
  actor: { id: string; name: string } | null;
  /** IDs and small values, never message text. */
  facts: Record<string, unknown>;
  created_at: string;
};

export type AuditFilters = { actions: string[]; entity_types: string[] };

export type Configuration = {
  environment: string;
  ai: Record<string, string | number | null>;
  file_storage?: string;
  /** Whether email is set up. */
  email?: boolean;
  secrets: { name: string; set: boolean }[];
  limits: Record<string, string | number>;
  settings: Record<string, unknown>;
};

// --- Privacy and retention (slice 6.7) ---------------------------------------------------------

export type PrivacyPolicy = {
  /** Days kept; 0 keeps for ever. */
  conversation_days: number;
  notification_days: number;
  closed_ticket_days: number;
  audit_days: number;
  /** Decision D17: off by default; every opening is audited when on. */
  admin_private_access: boolean;
};

export type RetentionCounts = {
  dry_run: boolean;
  conversations: number;
  notifications: number;
  tickets: number;
  audit_entries: number;
};

export type PrivateConversation = {
  id: string;
  title: string;
  owner: Person;
  created_at: string;
  messages: { sender_type: string; content: string; created_at: string }[];
};

// --- Analytics (slices 6.8 and 6.9) --------------------------------------------------------------

type TicketFigures = { by_status: Record<string, number>; open: number; resolved: number };

export type PersonalAnalytics = {
  employee: {
    tickets: TicketFigures;
    learning: {
      enrolled: number;
      completed: number;
      in_progress: number;
      average_quiz_score: number | null;
      quiz_attempts: number;
    };
    feedback: {
      helpful: number;
      not_helpful: number;
      reports: number;
      recent: { created_at: string; rating: string; conversation: string }[];
    };
  };
  mentor: {
    tickets: TicketFigures;
    average_first_response_hours: number | null;
    average_resolution_hours: number | null;
    mentoring: { active_mentees: number; requests_received: number; requests_accepted: number };
    common_categories: { name: string; tickets: number }[];
  } | null;
};

export type Measure = {
  key: string;
  label: string;
  unit: string;
  value: number | null;
  hidden: boolean;
  numerator?: number | null;
  denominator?: number | null;
  share_rated?: number | null;
  count?: number | null;
  average_quiz_score?: number | null;
};

export type OrganisationAnalytics = {
  period: "30d" | "90d" | "365d";
  since: string;
  team: { id: string; name: string } | null;
  min_group: number;
  measures: Measure[];
  weekly: {
    week: string;
    questions: number;
    escalations: number;
    helpful: number;
    not_helpful: number;
  }[];
  unresolved: { count: number; by_age: { age: string; tickets: number }[] };
  articles: {
    uses: { kind: string; count: number }[];
    helpful: { value: number | null; hidden: boolean };
  };
  ingestion: { by_status: { status: string; documents: number }[] } | null;
  ai_quality: {
    provider: string | null;
    model: string | null;
    prompt_version: string | null;
    answers: number;
    helpful: number;
    not_helpful: number;
    reports: number;
    helpful_rate: number | null;
    verdicts: Record<string, number>;
  }[];
};

// --- Search everything (slice 6.10) ------------------------------------------------------------

export type SearchResults = {
  query: string;
  groups: {
    kind: "articles" | "conversations" | "tickets" | "modules" | "mentors";
    label: string;
    total: number;
    items: { id: string; title: string; detail: string; href: string }[];
  }[];
  suggestions: string[];
};
