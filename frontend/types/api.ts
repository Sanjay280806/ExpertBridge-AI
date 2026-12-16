// The shapes that the API returns. Keep in step with backend/app/schemas.py.

export type Permission =
  "assistant.use" | "tickets.create" | "tickets.work" | "knowledge.manage" | "system.view";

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
};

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
  uploaded_at: string;
  processed_at: string | null;
  approved_at: string | null;
  owner: Person;
};

export type Conversation = {
  id: string;
  title: string;
  status: string;
  created_at: string;
  updated_at: string;
};

export type Source = {
  citation_number: number;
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
  evidence_status: "supported" | "insufficient" | null;
  /** False when the search found nothing, so that the reply is a fixed text. */
  model_asked: boolean;
  simulated: boolean;
  kind: "ai_unavailable" | "ai_not_configured" | null;
  question_id: string | null;
  sources: Source[];
};

export type AskResult = { question: Message; reply: Message };

export type TicketPriority = "low" | "normal" | "high" | "urgent";

export type TicketSummary = {
  id: string;
  ticket_number: string;
  title: string;
  priority: TicketPriority;
  status: string;
  created_by: Person;
  assigned_to: Person | null;
  created_at: string;
  updated_at: string;
};

export type SharedContext = {
  question: string | null;
  answer:
    | (Pick<Message, "content" | "evidence_status" | "simulated" | "created_at" | "sources"> & {
        /** null for tickets from before this was saved. */
        model_asked: boolean | null;
      })
    | null;
};

export type Ticket = TicketSummary & {
  description: string;
  shared_context: SharedContext | null;
  resolution_summary: string | null;
  resolved_at: string | null;
  allowed_actions: ("claim" | "reply" | "resolve")[];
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
