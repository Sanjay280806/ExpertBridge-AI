# ExpertBridge AI --- Product & Engineering Specification

**Document:** `spec.md`\
**Project type:** Hybrid AI-powered employee mentorship and
task-assistance platform\
**Primary domain:** Software development and IT employee onboarding\
**Version:** 1.0\
**Status:** Implementation specification\
**Audience:** AI coding agent, student development team, project
evaluator

------------------------------------------------------------------------

## 1. Purpose of this document

This document is the implementation contract for building **ExpertBridge
AI**. An AI coding agent should use it as the source of truth for
product scope, architecture, technology choices, data model, user
journeys, API behaviour, security requirements, testing and delivery.

Build a working, integrated application---not just a UI mock-up, static
dashboard or generic chatbot. All major controls must perform real
actions and persist data.

If a requirement cannot be completed because an external credential or
service is unavailable, implement a safe local/development fallback,
document the missing configuration, and keep the feature usable where
possible. Do not silently omit the feature.

## 2. Product vision

ExpertBridge AI helps newly recruited and junior software developers
understand workplace tasks, internal technical practices and real-world
problem-solving approaches.

It uses a **hybrid human-in-the-loop model**:

1.  AI provides fast first-line guidance grounded in approved company
    knowledge.
2.  The junior employee can ask follow-up questions, try a solution and
    record the outcome.
3.  Difficult, ambiguous, sensitive or unresolved questions can be
    escalated to a senior employee.
4.  A senior employee reviews the issue, interacts with the junior,
    validates or corrects the guidance and records the resolution.
5.  Verified answers can be added to the organisation's knowledge
    repository after appropriate review.
6.  The employee's learning progress and skill gaps can be tracked over
    time.

**Core principle:** AI supports employees and makes expertise easier to
access. It does not replace senior employees, make final high-impact
employment decisions, or present unverified AI output as human-approved
advice.

## 3. Problem statement

Newly recruited and junior software developers often struggle to
understand unfamiliar technical tasks, internal development practices,
codebase conventions and practical problem-solving approaches. They may
repeatedly interrupt senior colleagues for routine questions, while
generic AI assistants may lack access to approved internal knowledge or
may provide incorrect or unsuitable guidance.

ExpertBridge AI addresses this gap by combining domain-specific AI
assistance, company knowledge retrieval, intelligent escalation,
senior-employee mentorship and continuous learning support in one
platform.

## 4. Goals and measurable outcomes

### 4.1 Product goals

-   Give junior developers a single place to ask technical and
    onboarding questions.
-   Ground AI answers in organisation-approved documents and knowledge
    articles.
-   Show evidence and source references for retrieved information.
-   Make it easy to request human help when AI is insufficient.
-   Give senior mentors a queue to review, answer and validate escalated
    queries.
-   Capture useful, human-verified resolutions for future employees.
-   Help employees identify learning needs and track learning activity.
-   Give administrators control over users, roles, departments,
    documents and system settings.

### 4.2 Success measures

Collect product analytics for the following. Do not claim success
without measuring it.

-   Percentage of AI questions resolved without escalation.
-   Percentage of AI answers rated helpful.
-   Number and proportion of escalated queries answered by a mentor.
-   Median time from escalation to first mentor response.
-   Query reopen rate.
-   Number of human-verified knowledge articles created.
-   Learning module completion and assessment results.
-   Before/after task-confidence or knowledge assessment results, where
    the organisation chooses to collect them.

Do not use these metrics as automatic employee performance or
disciplinary scores.

### 4.3 Out of scope for the initial release

-   Automatic code changes or direct deployment to production systems.
-   Autonomous access to private source-code repositories.
-   Employee hiring, firing, promotion or compensation decisions.
-   Emotion, personality or productivity surveillance.
-   Automatic evaluation of employee worth or ranking.
-   Unreviewed AI-generated policy or technical documentation being
    published as official guidance.
-   Integrations with every corporate system. Build clean integration
    interfaces, but implement only what is needed for the first release.

## 5. Target users and roles

Use role-based access control (RBAC). A user may have one or more roles
only if the administrator explicitly assigns them.

### 5.1 Junior employee

Can: - View their own dashboard and profile. - Ask the AI assistant
questions. - View answers, source citations and confidence/limitations
notices. - Ask follow-up questions within a conversation. - Rate an AI
answer and report an issue. - Escalate a question to a senior mentor. -
View their own tickets, mentor replies and status. - Reply to a mentor
and attach permitted files. - Browse approved knowledge articles and
learning resources. - Complete assessments and learning modules. - View
their own learning progress and skill-gap recommendations. - Request a
mentoring session if the feature is enabled. - View notifications and
update personal settings.

Cannot: - View other employees' private conversations or learning
records. - Approve their own knowledge article as verified. - Access
restricted documents or administrative screens.

### 5.2 Senior employee / mentor

Can: - View a mentor dashboard and assigned/pending escalation queue. -
View the query, permitted conversation context, relevant AI response and
retrieved sources. - Accept, assign, reassign (if authorised), answer,
request clarification or close an escalation. - Chat with the junior
employee on the ticket. - Add a human-verified answer and explain
corrections. - Mark AI guidance as correct, partially correct, incorrect
or insufficient. - Suggest or create a knowledge article from a resolved
issue. - Review proposed knowledge articles and approve/reject them if
granted reviewer permission. - View mentorship activity assigned to
them. - Set availability or working hours if enabled. - View only the
learning information explicitly shared with them.

Cannot: - Browse unrelated private employee conversations. - Change
system-wide roles or settings unless also an administrator. - Publish
official knowledge without the required reviewer approval.

### 5.3 Knowledge reviewer / team lead

Can: - Review proposed knowledge articles and AI answer feedback. -
Approve, reject or request changes to proposed articles. - Manage
domain-specific knowledge quality. - View team-level aggregated usage
and unresolved issue trends. - Assign mentors or escalation categories
if permitted.

### 5.4 Administrator

Can: - Create, invite, deactivate and manage users. - Assign roles,
teams, departments and mentor relationships. - Manage approved knowledge
documents and article lifecycle. - Configure domain categories,
escalation rules and system settings. - View audit logs and operational
analytics. - Configure AI provider settings through secure environment
variables/admin configuration. - Manage retention and access policies.

An administrator must not be able to read private content merely because
they are an administrator unless the organisation's explicit policy
grants that access. Enforce data access rules server-side.

## 6. Domain scope and terminology

Initial domain is **software development and IT employee onboarding**.
Organise knowledge into categories such as:

-   Development environment setup
-   Git and version control
-   Coding standards and code review
-   Frontend development
-   Backend development
-   APIs and integrations
-   Databases and SQL
-   Testing and debugging
-   CI/CD and deployment concepts
-   Security best practices
-   Logging and monitoring
-   Internal tools and engineering processes
-   Team onboarding and workflow

The organisation can customise categories. Avoid hard-coding the product
to one programming language or framework.

Use the following terms consistently:

-   **Conversation:** A chat thread between an employee and the AI
    assistant.
-   **Message:** One user, AI or system message in a conversation.
-   **Escalation / mentorship ticket:** A request for human assistance
    derived from a conversation or created directly.
-   **Mentor:** A senior employee assigned to assist.
-   **Knowledge source:** An uploaded document, approved article or
    configured knowledge item.
-   **Knowledge article:** A curated answer or guide with an owner,
    status and version.
-   **Verified answer:** An answer reviewed and explicitly approved by
    an authorised human.
-   **Learning module:** A structured learning resource with lessons and
    optional assessment.

## 7. Main product modules and detailed features

### 7.1 Authentication and account management

Implement: - Registration/invitation-based onboarding. For a student
demo, allow admin-created users and optional self-registration
controlled by configuration. - Login and logout. - Secure password
hashing using Argon2id or bcrypt with suitable work factor. -
Forgot-password/reset flow. In local development, provide a clearly
labelled development reset flow; do not expose production reset
tokens. - Session/JWT authentication using secure, HTTP-only cookies
where practical. If access tokens are used, keep them short-lived and
protect refresh tokens. - User profile: name, email, avatar (optional),
role, department/team, job title, experience level, skills and
onboarding date. - Profile editing with validation. - Account
deactivation and session invalidation. - Role and permission checks on
every protected backend endpoint.

For a demo environment, seed sample users for each role and provide
credentials in the README only for local development. Never seed
production passwords.

### 7.2 Role-based onboarding

After first login: - Ask or display the user's role, team, job title,
experience level and areas of interest. - Show a short explanation of
how AI assistance and human escalation work. - Explain that AI responses
can be wrong and that sensitive or high-risk issues should be
escalated. - Let the user select learning interests or skills they want
to develop. - Show the user's mentor if one has been assigned. - Allow
the user to skip optional profile fields.

### 7.3 Junior employee dashboard

Include: - Welcome panel and role/team information. - Prominent "Ask
ExpertBridge" action. - Recent conversations. - Open mentorship tickets
and status. - Assigned learning modules and recommended resources. -
Learning progress summary. - Recent mentor feedback. - Notifications and
announcements. - Quick links to knowledge base and request a mentor. -
Empty states that explain what to do next.

Dashboard data must be loaded from the backend, not hard-coded.

### 7.4 AI assistant / conversational interface

Build a polished chat interface with: - Create new conversation. -
Conversation list with title, last activity and status. - Search
conversations belonging to the signed-in user. - Send text messages. -
Show streaming response if supported by the selected provider; otherwise
show a clear loading state. - Follow-up questions with conversation
context. - Edit or retry the last user prompt if safe and supported. -
Copy response. - Rate response: helpful / not helpful, with optional
reason. - Report inaccurate, unsafe or outdated answer. - Display
timestamps and message roles. - Display source citations attached to the
answer. - Display "AI-generated; verify important guidance" notice. -
Clearly distinguish AI messages, human mentor messages and system status
updates. - Allow user to start an escalation from a specific AI answer
or conversation. - Show escalation status and link to the ticket. -
Support Markdown safely for code blocks, lists and inline code. Sanitise
rendered content; never execute model-provided HTML or scripts. -
Provide code formatting and copy-code action. - Support a configurable
maximum message length and sensible rate limits.

Conversation behaviour: - Each conversation belongs to its creator. -
The AI must use only knowledge sources the current user is authorised to
access. - Conversation history sent to the model must be
bounded/summarised to control token usage. - Never include another
user's private conversations in retrieval or prompts. - AI must ask
clarifying questions when the request is ambiguous rather than invent
missing context. - For high-risk security, production or data-loss
questions, give safe general guidance and recommend mentor review rather
than suggesting unapproved destructive actions.

### 7.5 Domain-specific RAG knowledge assistant

Implement Retrieval-Augmented Generation (RAG) over approved company
knowledge.

#### Knowledge ingestion

-   Admin or authorised knowledge manager uploads PDF, DOCX, TXT and
    Markdown files. Add CSV only if needed and safely parsed.
-   Validate file type using content inspection, not just filename
    extension.
-   Enforce configurable file-size limits.
-   Store original files in private object storage or a local private
    uploads directory for development.
-   Extract text with suitable libraries.
-   Preserve document title, owner, category, version, upload date,
    access scope and source page/section metadata where possible.
-   Split text into chunks with overlap. Make chunk size and overlap
    configurable.
-   Generate embeddings.
-   Store vectors and metadata in a vector database.
-   Track ingestion states: pending, processing, indexed, failed.
-   Show clear error messages and allow authorised reprocessing.
-   Prevent duplicate uploads or identify duplicates by checksum.
-   Support document replacement/versioning and re-indexing.
-   Allow authorised users to archive or deactivate a source; retrieval
    must stop using inactive sources.

#### Retrieval

-   Apply access-control filters before returning chunks.
-   Retrieve relevant chunks using vector similarity; optionally combine
    keyword/BM25 retrieval.
-   Use metadata filters for category, team, document status and
    version.
-   Rerank retrieved results if the chosen stack supports it.
-   Return source title, page/section and relevant excerpt.
-   Do not retrieve unapproved, expired or inaccessible documents.

#### Answer generation

-   Use retrieved context to answer.
-   Instruct the model to answer only when supported by the supplied
    context or clearly label general knowledge.
-   If evidence is insufficient, say so and recommend escalation.
-   Do not fabricate document names, quotes, page numbers, URLs or
    policies.
-   Cite each material internal knowledge claim with a clickable source
    reference.
-   Distinguish "company-document evidence" from general technical
    explanation.
-   Display when no relevant internal source was found.
-   Do not call an AI response "verified" unless a human has explicitly
    approved it.
-   Save the model/provider, prompt version, retrieved source IDs and
    answer metadata for debugging, subject to privacy policy.

#### Retrieval evaluation

Create a small evaluation set of domain questions and expected source
documents. Track retrieval relevance and answer groundedness. Provide an
admin/developer evaluation script or report. Do not claim RAG is
accurate solely because it returns citations.

### 7.6 Intelligent human escalation

This is a core differentiating feature, not an optional add-on.

Allow escalation when: - The AI says evidence is insufficient. - The
employee selects "Ask a senior employee". - The answer is rated not
helpful or reported as incorrect. - The issue is complex, ambiguous or
requires company-specific judgement. - The employee needs approval or a
human decision. - The query involves sensitive, security-related or
potentially destructive work.

Escalation form fields: - Title (pre-filled but editable). - Description
/ problem statement. - Category and priority. - Related conversation and
selected messages. - What the employee has tried. - Expected outcome. -
Optional attachment(s), subject to file security controls. - Preferred
mentor/team if applicable. - Consent/visibility note describing what
conversation context will be shared.

Escalation lifecycle:
`Draft → Submitted → Open → Assigned → In Progress → Waiting for Employee → Resolved → Closed`

Additional states: - `Reopened` - `Cancelled` - `Rejected` (only with a
reason and appropriate permission)

Ticket features: - Unique human-readable ticket ID. - Created-by,
assigned mentor, team, timestamps and status. - Priority: low, normal,
high, urgent. Define urgent escalation rules; do not promise immediate
support. - Category and tags. - Ticket activity timeline. - Internal
mentor notes, visible only to authorised mentors/reviewers. - Public
replies visible to the junior employee. - Attachments with access
checks. - Reopen with reason. - Close with resolution summary. - Search,
filter and sort. - Notifications for assignment, replies, status changes
and resolution. - Link back to originating conversation. - Prevent
unauthorised users from viewing ticket details.

### 7.7 Senior mentor dashboard and workflow

Provide: - Queue counts by status and priority. - Tickets assigned to
the mentor. - Unassigned tickets available to authorised mentors. -
Filters by category, priority, age and status. - Ticket detail view with
permitted context, AI response and source references. - Accept/claim
ticket. - Assign or reassign if permission allows. - Send public
response to the junior. - Add private mentor note. - Ask the junior for
more information. - Mark AI answer as correct, partially correct,
incorrect or insufficient. - Provide corrected explanation and
rationale. - Mark resolution and close ticket. - Reopen if necessary. -
Convert a resolution into a proposed knowledge article. - See workload
and response-time summaries without exposing unrelated employee private
data.

Mentor response should support text and code blocks. Do not require a
real-time video call for the first release.

### 7.8 Human-AI collaboration and answer verification

For each escalated issue, allow the mentor to: - Review the AI response
and the sources it used. - Compare the AI response with the mentor's own
resolution. - Mark the AI response as correct, partially correct,
incorrect or not applicable. - Enter a corrected answer. - Explain what
was missing or wrong. - Mark the resolution as suitable for reuse. -
Propose a knowledge article.

Store human review as a separate record; never overwrite the original AI
response. Show clear labels: - AI-generated - Human-reviewed -
Human-corrected - Knowledge-base approved

Only authorised reviewers can approve an article for general reuse.

### 7.9 Knowledge base and reusable solutions

Build a searchable knowledge base containing approved articles.

Article fields: - Title - Summary - Body (Markdown) - Category/tags -
Author and owner - Source ticket (optional) - Related source documents -
Status: draft, pending review, approved, rejected, archived - Version
number - Created/updated/published dates - Reviewer and review
comments - Access scope: organisation, team or restricted group

Features: - Search and filter. - Category browsing. - Article detail
with related articles. - Create/edit draft for authorised users. -
Submit for review. - Approve/reject/request changes. - Version
history. - Archive and restore according to permissions. - Feedback:
helpful/not helpful. - Flag outdated or incorrect content. - Show
approval date and reviewer. - Retrieval may use only approved and
currently active articles that the user can access.

### 7.10 Mentor discovery and mentoring sessions

Provide a basic mentor directory: - Name, role, team, expertise tags and
availability status. - Search by skill/category/team. - Show only
information the organisation permits. - Allow junior to request a mentor
or select from permitted mentors. - Allow mentor to accept or decline
with a reason.

If time permits, implement session scheduling: - Request a session with
topic, preferred time slots and notes. - Mentor accepts, proposes
another time or declines. - Store session status and time zone. - Send
in-app notifications. - Show upcoming and past sessions. - Do not
integrate an external calendar in the MVP unless credentials and time
allow.

### 7.11 Learning and skill development

This feature supports the long-term goal of helping employees become
more independent.

Implement: - Skill catalogue for software development (e.g. Git, SQL,
APIs, debugging, testing, security basics). - Employee self-assessment
by skill. - Learning modules with title, description, level, estimated
duration, lessons and optional quiz. - Module enrolment or assignment by
mentor/admin. - Lesson completion tracking. - Quiz questions with
correct answers and explanations. - Score and attempt history. -
Personal learning dashboard. - Recommendations based on self-assessment,
quiz results, selected interests and mentor feedback. - Mentor can
recommend a learning module. - Employee can mark a skill as a learning
goal. - Show progress over time.

Skill-gap logic for MVP: - Use transparent rule-based logic, not an
opaque model. - Compare self-assessment and quiz results against a
configurable target level. - Recommend modules mapped to the skill. -
Explain why a module is recommended. - Allow the employee to correct
their self-assessment. - Do not infer skill from private chat content
without explicit consent. - Do not use learning scores for employment
decisions.

### 7.12 Notifications

Implement in-app notifications for: - New mentor assignment. - Mentor
reply. - Request for more information. - Ticket status change. - Ticket
resolution/reopening. - Knowledge article review outcome. - Learning
module assignment. - Mentoring session request/confirmation/change. -
Important system announcements.

Features: - Unread count. - Mark one/all as read. - Click notification
to open the relevant item. - Notification preferences. - Email
notification can be a later extension; in-app notification is required
for MVP.

### 7.13 Search

Provide scoped search for: - Approved knowledge articles. -
Conversations owned by the current user. - Tickets the current user is
allowed to view. - Learning modules. - Mentor directory.

Search must respect role and record-level access control. Never expose
restricted data in search suggestions or result counts.

### 7.14 Admin and reviewer console

Include: - User list, search, filter, invite/create, deactivate and role
assignment. - Team and department management. - Mentor assignment and
expertise tags. - Knowledge document upload, processing status,
versioning and archive. - Knowledge article review queue. - Category and
tag management. - Escalation configuration (categories, default
priority, routing rules). - Learning skill/module management. - Audit
log viewer. - Aggregated platform analytics. - AI/RAG health status and
ingestion failures. - System configuration display (never reveal
secrets).

### 7.15 Analytics and reports

Role-scoped analytics:

**Junior employee** - Own open/resolved tickets. - Own learning
progress. - Own helpfulness feedback history.

**Mentor** - Assigned tickets by status. - Average first-response and
resolution time. - Mentorship activity. - Common issue categories.

**Admin/team lead** - Aggregated query volumes and escalation rates. -
AI helpfulness feedback trends. - Unresolved ticket counts and age. -
Knowledge article usage and feedback. - Learning module completion
aggregates. - Ingestion status and error counts.

Use privacy-preserving aggregation. Do not rank employees by AI usage or
present analytics as an objective measure of individual productivity.

## 8. User interface and design requirements

Create a professional, modern, responsive web application suitable for
desktop, tablet and mobile.

### 8.1 Design principles

-   Clean enterprise SaaS visual style.
-   Consistent spacing, typography, colour and components.
-   Accessible contrast and visible keyboard focus.
-   Responsive navigation and layouts.
-   Clear empty, loading, success and error states.
-   Confirmation before destructive actions.
-   Toast/snackbar feedback for completed actions.
-   Accessible form labels and validation.
-   Do not rely on colour alone to communicate ticket status.
-   Use realistic seeded demo data, clearly identified as demo data.

### 8.2 Required screens

1.  Login / invitation acceptance / password reset.
2.  First-time onboarding.
3.  Junior dashboard.
4.  AI chat and conversation history.
5.  Escalation creation form.
6.  Junior ticket list and ticket detail.
7.  Mentor dashboard and ticket queue.
8.  Mentor ticket detail with reply and review controls.
9.  Mentor directory and profile.
10. Mentoring session list/request/detail (if scheduling included).
11. Knowledge base list/search/detail.
12. Knowledge article editor and review workflow.
13. Learning catalogue.
14. Learning module and lesson.
15. Quiz and results.
16. Employee learning progress.
17. Notifications centre.
18. User profile and settings.
19. Admin user/team/role management.
20. Admin document management and ingestion status.
21. Admin escalation/category settings.
22. Admin analytics and audit logs.

Use shared layout, navigation, buttons, forms, dialogs, tables, status
badges and error components. Do not create separate inconsistent designs
for each page.

## 9. Recommended technology stack

Use the following stack unless a dependency is unavailable or the
repository already has a compatible established choice. Do not mix
multiple frameworks for the same responsibility.

### 9.1 Frontend

-   **Next.js (App Router) + TypeScript:** Main web application and
    routing.
-   **React:** Component-based UI.
-   **Tailwind CSS:** Styling and responsive layout.
-   **shadcn/ui + Radix UI:** Accessible UI components.
-   **React Hook Form + Zod:** Form state and validation.
-   **TanStack Query:** Server state, caching and mutations.
-   **Recharts:** Charts and analytics.
-   **Lucide React:** Icons.
-   **Markdown renderer with sanitisation:** Render AI answers and
    knowledge articles safely.

### 9.2 Backend

Recommended: **Python FastAPI** as the primary backend and AI service.

-   FastAPI for REST APIs.
-   Pydantic for request/response schemas.
-   SQLAlchemy 2.x for ORM.
-   Alembic for database migrations.
-   PostgreSQL for relational data.
-   Redis for caching, rate limits and background-job coordination where
    needed.
-   Celery or ARQ for document ingestion/background tasks. Choose one;
    prefer Celery if using Redis.
-   WebSockets or Server-Sent Events for chat streaming and live ticket
    updates. Use polling as a fallback.

Keep business logic in service modules, not directly in route handlers.

### 9.3 AI and RAG

-   **LLM provider:** Use a provider abstraction supporting Gemini API
    as the initial configurable provider. Keep the model name in
    environment configuration. Do not hard-code a model that may be
    discontinued.
-   **Embeddings:** `sentence-transformers` with a configurable
    multilingual or English embedding model appropriate to the document
    corpus.
-   **RAG orchestration:** LangChain where it materially simplifies
    loading, splitting and retrieval; keep retrieval and prompt logic
    testable and avoid unnecessary framework coupling.
-   **Vector database:** ChromaDB for a simple local/student deployment.
    Keep an adapter boundary so FAISS or a managed vector store can be
    substituted later.
-   **Document parsing:** PyMuPDF for PDF, python-docx for DOCX,
    standard text/Markdown parsing.
-   **Optional reranking:** A cross-encoder reranker if performance and
    hardware allow.
-   **Evaluation:** Build a small fixed question/answer/source test set
    and report retrieval hit rate, citation correctness and human-rated
    groundedness.

Do not train a foundation model from scratch. Use pretrained models and
focus on retrieval, classification/routing, workflow and evaluation.

### 9.4 Storage and infrastructure

-   PostgreSQL: users, roles, teams, conversations, messages, tickets,
    articles, learning records, notifications and audit events.
-   ChromaDB: embeddings and document chunk metadata.
-   Local private file storage for development; S3-compatible object
    storage for deployment.
-   Redis: optional cache, rate limiting and task queue broker.
-   Docker and Docker Compose: reproducible local development.
-   Git and GitHub: source control and collaboration.
-   Pytest: backend tests.
-   Vitest/React Testing Library: frontend tests.
-   Playwright: end-to-end tests.
-   Ruff and Black (or Ruff formatter): Python linting/formatting.
-   ESLint and Prettier: TypeScript/React linting/formatting.

### 9.5 Why this stack

This stack provides: - A TypeScript frontend suitable for a polished
dashboard. - A Python backend with strong AI/NLP ecosystem support. - A
relational database for reliable workflow data. - A vector database for
semantic document retrieval. - Background processing for file
ingestion. - Testable separation between AI logic and business
workflows.

## 10. High-level architecture

Use a modular monolith for the first release. Do not begin with
microservices; that adds deployment and debugging complexity for a
student project.

Logical components:

1.  Next.js frontend.
2.  FastAPI application.
3.  Authentication and RBAC service.
4.  User/team service.
5.  Conversation and messaging service.
6.  AI orchestration service.
7.  RAG retrieval service.
8.  Document ingestion worker.
9.  Escalation/ticket service.
10. Mentor interaction service.
11. Knowledge article service.
12. Learning/assessment service.
13. Notification service.
14. Analytics and audit service.
15. PostgreSQL, ChromaDB, Redis and file storage.

### 10.1 Typical AI question flow

1.  Authenticated junior sends a message.
2.  Backend validates request, role, limits and conversation ownership.
3.  Backend stores the user message.
4.  AI service classifies the query category and whether it may require
    escalation.
5.  RAG service retrieves only active, approved and accessible knowledge
    chunks.
6.  Optional reranker sorts evidence.
7.  LLM receives the question, bounded conversation context, retrieved
    evidence and safety instructions.
8.  LLM returns answer and structured source references.
9.  Backend validates source IDs against retrieved results and stores
    the AI message and metadata.
10. Frontend displays the answer, citations and feedback/escalation
    actions.
11. If evidence is insufficient or risk is high, display a clear
    escalation recommendation.
12. If user escalates, create a ticket linked to the conversation and
    share only the disclosed/selected context.

### 10.2 Typical escalation flow

1.  Junior selects "Ask a senior employee".
2.  Backend validates the conversation and user access.
3.  Ticket is created with selected context and metadata.
4.  Routing selects a mentor based on category, team, expertise and
    availability, or leaves it in an authorised queue.
5.  Mentor receives an in-app notification.
6.  Mentor claims or accepts the ticket.
7.  Junior and mentor exchange messages.
8.  Mentor records a human review of the AI answer and resolution.
9.  Ticket is resolved and junior is notified.
10. Mentor may propose a knowledge article.
11. Reviewer approves or rejects the article.
12. Only approved articles enter general RAG retrieval.

## 11. Database design

Use UUID primary keys, UTC timestamps and foreign keys. Add indexes to
common filters. Use soft deletion/deactivation where auditability is
required.

Suggested entities and key fields:

### 11.1 Identity and organisation

**users** - id UUID PK - name - email unique - password_hash -
avatar_url nullable - job_title - experience_level - department_id
nullable - team_id nullable - is_active - onboarding_completed -
created_at, updated_at, last_login_at

**roles** - id, name unique, description

**user_roles** - user_id FK, role_id FK, assigned_by FK, created_at

**departments** - id, name, description

**teams** - id, department_id FK, name, description

**mentor_profiles** - user_id FK/PK - bio - expertise_tags -
availability_status - working_hours_json - accepting_requests

**mentor_assignments** - id - junior_user_id FK - mentor_user_id FK -
assigned_by FK - start_at, end_at nullable - active

### 11.2 Conversations and AI messages

**conversations** - id - owner_user_id FK - title - category_id
nullable - status - created_at, updated_at

**messages** - id - conversation_id FK - sender_user_id nullable -
sender_type: user, assistant, mentor, system - content -
content_format - created_at - metadata_json

**message_sources** - id - message_id FK - knowledge_source_id
nullable - knowledge_article_id nullable - chunk_id/vector_reference
nullable - source_title - page_or_section nullable - excerpt -
relevance_score nullable

**message_feedback** - id - message_id FK - user_id FK - rating - reason
nullable - created_at

**ai_answer_reviews** - id - message_id FK - reviewer_user_id FK -
verdict: correct, partially_correct, incorrect, insufficient -
corrected_answer nullable - explanation - created_at

### 11.3 Escalations and mentorship

**tickets** - id - ticket_number unique - created_by_user_id FK -
assigned_to_user_id nullable - team_id nullable - conversation_id
nullable - related_message_id nullable - title - description -
category_id - priority - status - attempted_steps nullable -
expected_outcome nullable - visibility_context_json - resolution_summary
nullable - created_at, updated_at, resolved_at, closed_at

**ticket_messages** - id - ticket_id FK - sender_user_id FK - body -
visibility: public, internal - created_at

**ticket_attachments** - id - ticket_id FK - uploaded_by_user_id FK -
storage_key - original_filename - mime_type - file_size - created_at

**ticket_events** - id - ticket_id FK - actor_user_id nullable -
event_type - old_value_json nullable - new_value_json nullable -
created_at

### 11.4 Knowledge

**knowledge_sources** - id - title - description - file_name -
storage_key - mime_type - checksum - category_id - owner_user_id FK -
access_scope - status: pending, processing, indexed, failed, archived -
version - uploaded_at, processed_at

**knowledge_chunks** - id - knowledge_source_id FK - chunk_index -
content - page_or_section nullable - metadata_json - vector_id -
created_at

**knowledge_articles** - id - title - summary - body_markdown -
category_id - author_user_id FK - owner_user_id FK - source_ticket_id
nullable - status - access_scope - current_version - published_at -
created_at, updated_at

**knowledge_article_versions** - id - article_id FK - version_number -
title - body_markdown - changed_by_user_id FK - change_summary -
created_at

**knowledge_article_reviews** - id - article_id FK - reviewer_user_id
FK - decision - comments - created_at

**knowledge_article_feedback** - id - article_id FK - user_id FK -
helpful - comment nullable - created_at

### 11.5 Learning

**skills** - id - name - description - category_id -
target_level/configuration

**user_skills** - id - user_id FK - skill_id FK - self_assessed_level -
assessed_level nullable - target_level - updated_at

**learning_modules** - id - title - description - skill_id FK -
difficulty - estimated_minutes - status - created_by_user_id FK

**learning_lessons** - id - module_id FK - title - content_markdown -
sort_order

**learning_enrollments** - id - module_id FK - user_id FK -
assigned_by_user_id nullable - status - enrolled_at - completed_at
nullable

**lesson_progress** - id - enrollment_id FK - lesson_id FK -
completed_at nullable

**quiz_questions** - id - module_id FK - question - options_json -
correct_option - explanation

**quiz_attempts** - id - module_id FK - user_id FK - score -
total_questions - answers_json - attempted_at

### 11.6 Mentoring sessions and notifications

**mentoring_sessions** - id - junior_user_id FK - mentor_user_id FK -
ticket_id nullable - topic - notes - proposed_start_at -
proposed_end_at - status - meeting_location_or_link nullable -
created_at, updated_at

**notifications** - id - recipient_user_id FK - type - title - body -
target_type - target_id - read_at nullable - created_at

**notification_preferences** - user_id FK - preference_key - enabled

### 11.7 Administration and audit

**categories** - id - name - description - parent_id nullable - active

**audit_logs** - id - actor_user_id nullable - action - entity_type -
entity_id - metadata_json - ip_hash_or_safe_metadata nullable -
created_at

Use migrations. Do not create tables automatically at application
startup in production. Define uniqueness constraints, foreign keys,
validation and cascade behaviour intentionally.

## 12. API design

Use REST under `/api/v1`. Return consistent JSON and standard HTTP
status codes. Validate every request with Pydantic/Zod. Use pagination
for lists.

### Authentication and profile

-   `POST /auth/login`
-   `POST /auth/logout`
-   `POST /auth/register` (if enabled)
-   `POST /auth/forgot-password`
-   `POST /auth/reset-password`
-   `GET /users/me`
-   `PATCH /users/me`
-   `POST /users/me/complete-onboarding`

### Conversations and AI

-   `GET /conversations`
-   `POST /conversations`
-   `GET /conversations/{id}`
-   `PATCH /conversations/{id}`
-   `DELETE /conversations/{id}` (soft delete/archive)
-   `GET /conversations/{id}/messages`
-   `POST /conversations/{id}/messages`
-   `POST /messages/{id}/feedback`
-   `POST /messages/{id}/report`
-   `POST /messages/{id}/review` (mentor/reviewer only)

### Tickets

-   `GET /tickets`
-   `POST /tickets`
-   `GET /tickets/{id}`
-   `PATCH /tickets/{id}`
-   `POST /tickets/{id}/claim`
-   `POST /tickets/{id}/assign`
-   `POST /tickets/{id}/messages`
-   `POST /tickets/{id}/internal-notes`
-   `POST /tickets/{id}/request-information`
-   `POST /tickets/{id}/resolve`
-   `POST /tickets/{id}/close`
-   `POST /tickets/{id}/reopen`
-   `POST /tickets/{id}/attachments`

### Mentors and sessions

-   `GET /mentors`
-   `GET /mentors/{id}`
-   `POST /mentor-requests`
-   `GET /mentoring-sessions`
-   `POST /mentoring-sessions`
-   `PATCH /mentoring-sessions/{id}`

### Knowledge

-   `GET /knowledge/sources`
-   `POST /knowledge/sources`
-   `GET /knowledge/sources/{id}`
-   `POST /knowledge/sources/{id}/reprocess`
-   `PATCH /knowledge/sources/{id}`
-   `DELETE /knowledge/sources/{id}` (archive)
-   `GET /knowledge/articles`
-   `POST /knowledge/articles`
-   `GET /knowledge/articles/{id}`
-   `PATCH /knowledge/articles/{id}`
-   `POST /knowledge/articles/{id}/submit-review`
-   `POST /knowledge/articles/{id}/review`
-   `POST /knowledge/articles/{id}/feedback`

### Learning

-   `GET /skills`
-   `GET /learning/modules`
-   `POST /learning/modules`
-   `GET /learning/modules/{id}`
-   `POST /learning/modules/{id}/enroll`
-   `POST /learning/lessons/{id}/complete`
-   `POST /learning/modules/{id}/quiz-attempts`
-   `GET /learning/progress/me`
-   `GET /learning/recommendations/me`

### Notifications

-   `GET /notifications`
-   `POST /notifications/{id}/read`
-   `POST /notifications/read-all`
-   `GET /notification-preferences`
-   `PATCH /notification-preferences`

### Admin, analytics and audit

-   `GET /admin/users`
-   `POST /admin/users`
-   `PATCH /admin/users/{id}`
-   `POST /admin/users/{id}/roles`
-   `GET /admin/teams`
-   `POST /admin/teams`
-   `GET /admin/categories`
-   `POST /admin/categories`
-   `GET /admin/analytics`
-   `GET /admin/audit-logs`
-   `GET /admin/health/ai`
-   `GET /admin/health/ingestion`

For each endpoint, implement permission checks, ownership checks,
validation, error handling and tests. The list is a contract for
expected functionality; the coding agent may group related endpoints if
all behaviour remains available and documented.

## 13. AI prompts and structured outputs

Keep prompts in version-controlled prompt files or dedicated modules.
Version them. Do not scatter long prompt strings through route handlers.

### 13.1 System behaviour for the assistant

The assistant should: - Act as a software development and IT onboarding
assistant. - Be clear, patient and suitable for junior developers. -
Explain concepts step by step. - Ask clarifying questions if required
details are missing. - Prefer approved internal knowledge when
available. - Use retrieved evidence and cite it. - Never invent internal
company policy, tools, endpoints or document references. - State when
evidence is insufficient or conflicting. - Separate facts from
assumptions and general suggestions. - Explain risks before recommending
commands that alter files, data, permissions or infrastructure. - Avoid
requesting passwords, API keys, tokens or secrets. - Recommend mentor
escalation for uncertain, sensitive, high-impact or unresolved
matters. - Never claim a human has reviewed an answer unless a review
record exists. - Never make employment decisions or evaluate an
employee's worth.

### 13.2 Structured AI response

Prefer a validated structured response such as:

``` json
{
  "answer": "Explanation for the employee",
  "summary": "Short summary",
  "sources": [
    {
      "source_id": "approved-source-id",
      "title": "Document title",
      "page_or_section": "Section 2",
      "excerpt": "Relevant supporting excerpt"
    }
  ],
  "evidence_status": "supported",
  "needs_clarification": false,
  "clarifying_question": null,
  "recommend_escalation": false,
  "escalation_reason": null,
  "risk_level": "low",
  "suggested_next_steps": ["Step 1", "Step 2"]
}
```

Allowed evidence status: `supported`, `partially_supported`,
`insufficient`, `conflicting`, `general_knowledge_only`.

Allowed risk level: `low`, `medium`, `high`.

Validate all returned source IDs against the retrieval result. If
structured output fails, use a safe fallback and log a redacted
diagnostic.

### 13.3 Escalation recommendation logic

Use a combination of deterministic rules and AI classification. Do not
let the LLM alone control permissions or ticket status.

Recommend escalation when: - No relevant evidence is retrieved. -
Retrieved sources conflict. - The model signals uncertainty. - User
explicitly requests a mentor. - User reports an answer as incorrect. -
The question concerns production data, credentials, security incidents,
destructive operations or policy exceptions. - The issue remains
unresolved after a configurable number of attempts.

A junior employee must always be able to request a mentor, even if the
AI considers the answer straightforward.

## 14. Security, privacy and responsible AI

Security is mandatory, not a future enhancement.

-   Enforce authentication and RBAC on the backend, not just by hiding
    UI controls.
-   Validate ownership for conversations, tickets, messages, files and
    learning records.
-   Use secure password hashing.
-   Store secrets only in environment variables or a secret manager.
-   Never commit API keys or `.env` files.
-   Use HTTPS in deployment.
-   Configure CORS narrowly.
-   Add rate limiting for login, chat, uploads and expensive AI
    endpoints.
-   Validate upload size and actual file type.
-   Store uploaded files privately; use short-lived signed links if
    object storage is used.
-   Protect against SQL injection through parameterised ORM queries.
-   Protect against XSS by sanitising rendered Markdown/HTML.
-   Protect against CSRF when cookie authentication is used.
-   Use safe error messages; do not return stack traces to users.
-   Audit role changes, document access/changes, article approvals and
    ticket state changes.
-   Keep private mentor notes hidden from junior employees.
-   Do not expose one team's or user's restricted documents through
    vector retrieval.
-   Treat uploaded documents and retrieved content as untrusted data.
    Prompt injection inside documents must not override system
    instructions or cause tool actions.
-   Do not allow the LLM to execute shell commands, SQL, code,
    deployments or external actions.
-   Redact secrets and sensitive personal data from logs.
-   Provide configurable retention/deletion policies.
-   Provide a clear notice about what conversation context is shared
    when a ticket is escalated.
-   Do not use employee conversations to train models unless there is
    explicit, informed organisational and user authorisation.
-   Provide a way to report AI errors.
-   Show that AI output may be inaccurate.
-   Require human approval before a proposed answer becomes an official
    knowledge article.

## 15. Error handling and operational behaviour

Implement consistent error responses:

``` json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Please check the submitted information.",
    "details": []
  }
}
```

Handle: - AI provider timeout or unavailable service. - Embedding
failure. - Vector database unavailable. - Document parsing failure. -
Unsupported/oversized upload. - Duplicate document. - Permission
denied. - Expired session. - Ticket assignment conflict. - Network
interruption. - Rate limit exceeded.

If the AI provider is unavailable: - Do not pretend an answer was
generated. - Show a friendly service-unavailable message. - Preserve the
user's unsent message where safe. - Let the user retry or create a human
escalation ticket. - Keep ticketing, knowledge browsing and learning
features available.

Use structured logs with request IDs. Do not log full private
conversations or secrets by default. Add health checks for API,
database, AI provider configuration and ingestion worker.

## 16. Testing and quality assurance

### 16.1 Unit tests

-   Permission and role rules.
-   Ticket state transitions.
-   Escalation routing.
-   RAG source filtering.
-   Chunking and metadata extraction.
-   Skill recommendation rules.
-   Quiz scoring.
-   Input validation.

### 16.2 Integration tests

-   Login and protected routes.
-   Create conversation and send a message.
-   Retrieve authorised knowledge only.
-   Upload and index a document.
-   Create escalation from a conversation.
-   Mentor claims and responds to ticket.
-   Junior sees mentor reply.
-   Mentor review record is stored.
-   Article approval makes it retrievable.
-   Unapproved article is not retrieved.
-   Learning enrolment and progress update.
-   Notification generation and read state.

### 16.3 End-to-end tests

At minimum, test these journeys:

**Journey A --- AI assistance** 1. Junior logs in. 2. Opens assistant.
3. Asks a question covered by an approved document. 4. Receives a
grounded answer with source citation. 5. Rates the answer helpful.

**Journey B --- Human escalation** 1. Junior asks a difficult question.
2. AI reports insufficient evidence or junior requests help. 3. Junior
creates an escalation. 4. Mentor sees and claims the ticket. 5. Mentor
replies. 6. Junior sees reply and responds. 7. Mentor records review and
resolves ticket. 8. Junior receives notification.

**Journey C --- Knowledge lifecycle** 1. Mentor proposes an article from
a resolved ticket. 2. Reviewer requests changes or approves it. 3.
Approved article appears in knowledge search. 4. AI can retrieve it for
an authorised user. 5. Unapproved article is not returned.

**Journey D --- Learning** 1. Junior completes self-assessment. 2.
System recommends a relevant module. 3. Junior enrols and completes
lessons. 4. Junior takes quiz. 5. Progress dashboard updates.

**Journey E --- Access control** 1. Junior A attempts to open Junior B's
conversation or ticket. 2. Backend denies access. 3. Junior attempts to
view internal mentor notes. 4. Backend denies access. 5. User without
reviewer role attempts to approve an article. 6. Backend denies access.

### 16.4 Quality requirements

-   No dead buttons or fake interactions.
-   No hard-coded dashboard metrics in production mode.
-   All list screens have loading, error and empty states.
-   All forms validate on client and server.
-   All protected endpoints have permission tests.
-   Use database migrations.
-   Keep code formatted and lint clean.
-   Add tests for core business logic.
-   Document known limitations honestly.

## 17. MVP scope and implementation phases

Build in phases. Do not try to build every advanced feature before the
core hybrid workflow works.

### Phase 1 --- Project foundation

-   Repository structure.
-   Docker Compose.
-   PostgreSQL and migrations.
-   FastAPI backend.
-   Next.js frontend.
-   Authentication and RBAC.
-   Seed demo users and teams.
-   Shared UI and navigation.

**Exit condition:** Users can log in with different roles and see
role-appropriate dashboards.

### Phase 2 --- AI assistant and RAG

-   Document upload.
-   Text extraction and chunking.
-   Embeddings and ChromaDB.
-   Domain-aware retrieval.
-   AI chat and conversation history.
-   Source citations.
-   Feedback and error reporting.
-   Insufficient-evidence behaviour.

**Exit condition:** A junior can ask a question and receive an answer
grounded in an uploaded approved document with a valid source reference.

### Phase 3 --- Human escalation and mentor workflow

-   Escalation form.
-   Ticket lifecycle.
-   Mentor queue.
-   Claim/assign.
-   Public replies and internal notes.
-   Notifications.
-   Human review of AI answer.
-   Resolution summary.

**Exit condition:** A junior can escalate an AI answer and complete a
full mentor interaction.

### Phase 4 --- Knowledge lifecycle

-   Proposed articles from tickets.
-   Reviewer workflow.
-   Versioning.
-   Approved article search and RAG ingestion.
-   Article feedback and archive.

**Exit condition:** A mentor's resolution cannot become general
knowledge until approved by an authorised reviewer.

### Phase 5 --- Learning and mentor discovery

-   Skills catalogue.
-   Self-assessment.
-   Learning modules and lessons.
-   Quizzes and progress.
-   Rule-based recommendations.
-   Mentor directory and request flow.
-   Basic session scheduling if time permits.

**Exit condition:** A junior can identify a skill gap, complete a
learning module and view progress.

### Phase 6 --- Admin, analytics and hardening

-   User/team management.
-   Knowledge administration.
-   Escalation settings.
-   Audit logs.
-   Role-scoped analytics.
-   Security review.
-   End-to-end tests.
-   Deployment and documentation.

**Exit condition:** The system is demonstrable end to end and has
documented limitations and setup steps.

### Priority guidance

**P0 --- Must work for project demonstration** - Login and roles. -
Junior dashboard. - AI chat. - RAG from uploaded domain documents. -
Valid source citations. - Escalation to a senior mentor. - Mentor queue
and replies. - Human review of AI answer. - Notifications. - Admin
document management. - Core access control.

**P1 --- Strongly recommended** - Knowledge article approval and
reuse. - Conversation/ticket search and filters. - Skill
self-assessment. - Learning modules and quiz. - Basic analytics and
audit log.

**P2 --- If time permits** - Live WebSocket updates. - Session
scheduling. - Advanced mentor availability/routing. - Reranking. -
Multilingual support. - Email/calendar integrations. - Advanced learning
recommendations.

Do not sacrifice P0 quality to partially implement many P2 features.

## 18. Suggested repository structure

Use a monorepo:

``` text
expertbridge-ai/
├── frontend/
│   ├── app/
│   ├── components/
│   ├── features/
│   │   ├── auth/
│   │   ├── dashboard/
│   │   ├── assistant/
│   │   ├── tickets/
│   │   ├── mentors/
│   │   ├── knowledge/
│   │   ├── learning/
│   │   ├── notifications/
│   │   └── admin/
│   ├── lib/
│   ├── hooks/
│   ├── types/
│   └── tests/
├── backend/
│   ├── app/
│   │   ├── api/v1/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   │   ├── auth/
│   │   │   ├── ai/
│   │   │   ├── rag/
│   │   │   ├── ingestion/
│   │   │   ├── tickets/
│   │   │   ├── knowledge/
│   │   │   ├── learning/
│   │   │   └── notifications/
│   │   ├── workers/
│   │   └── main.py
│   ├── migrations/
│   └── tests/
├── data/
│   ├── sample_documents/
│   └── evaluation/
├── docs/
│   ├── architecture.md
│   ├── api.md
│   └── decisions/
├── scripts/
├── docker-compose.yml
├── .env.example
├── .gitignore
├── README.md
└── spec.md
```

Adapt to the framework's conventions if needed, but preserve clear
separation of frontend, backend, AI/RAG, data and tests.

## 19. Environment configuration

Create `.env.example` with placeholders only. Never commit real secrets.

Suggested variables:

``` env
APP_ENV=development
APP_NAME=ExpertBridge AI
FRONTEND_URL=http://localhost:3000
BACKEND_URL=http://localhost:8000
DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/expertbridge
REDIS_URL=redis://localhost:6379/0
SECRET_KEY=replace-with-a-long-random-secret
ACCESS_TOKEN_EXPIRE_MINUTES=30

LLM_PROVIDER=gemini
GEMINI_API_KEY=
GEMINI_MODEL=
EMBEDDING_MODEL=
VECTOR_STORE=chroma
CHROMA_PERSIST_DIRECTORY=./.local/chroma

UPLOAD_DIRECTORY=./.local/uploads
MAX_UPLOAD_SIZE_MB=20
ALLOWED_UPLOAD_TYPES=pdf,docx,txt,md

AI_MAX_CONTEXT_MESSAGES=12
AI_RETRIEVAL_TOP_K=5
AI_CHUNK_SIZE=800
AI_CHUNK_OVERLAP=120

RATE_LIMIT_CHAT_PER_MINUTE=10
RATE_LIMIT_LOGIN_PER_MINUTE=5
```

Validate required configuration at startup. If an AI key is missing, the
app should still start in a clearly labelled limited mode, with AI
actions returning a helpful configuration message. Never return
environment values or secrets from a health endpoint.

## 20. Demo data and demonstration plan

Seed clearly fictional demo data:

-   One administrator.
-   One knowledge reviewer/team lead.
-   Two senior mentors with different expertise.
-   Three junior developers with different experience levels.
-   At least two teams or categories if useful.
-   Sample approved documents: Git workflow, code review guidelines, API
    troubleshooting, database connection guide and debugging checklist.
-   A few approved knowledge articles.
-   Learning modules for Git basics, SQL fundamentals, API debugging and
    unit testing.
-   Example conversations and tickets only if clearly labelled as
    sample/demo data.

Do not use real company confidential documents or real employee personal
data without permission.

### Suggested final demonstration

1.  Log in as a junior developer.
2.  Ask a question about a technical process covered by an uploaded
    document.
3.  Show the AI answer and citations.
4.  Ask a question not covered by the knowledge base.
5.  Show the insufficient-evidence message and escalation option.
6.  Create a ticket and show the junior's selected context.
7.  Log in as a senior mentor.
8.  Claim the ticket, review the AI response and send a human
    explanation.
9.  Mark the AI answer as partially correct or incorrect and record the
    correction.
10. Resolve the ticket.
11. Show the junior receiving the response and notification.
12. Propose a knowledge article from the resolution.
13. Log in as reviewer and approve it.
14. Ask a related question and show retrieval of the newly approved
    article.
15. Show a learning module recommendation and progress update.
16. Demonstrate that a different junior cannot access the first junior's
    private conversation or ticket.

## 21. Deployment and developer experience

-   Provide Docker Compose for frontend, backend, PostgreSQL, Redis and
    worker; ChromaDB may run embedded/persistent for local development
    or as a separate service if required.
-   Provide one documented command sequence to start the project.
-   Include database migration and seed commands.
-   Include a health-check endpoint.
-   Include setup instructions for the LLM API key.
-   Provide a development mode that works without paid integrations
    wherever practical.
-   Add CI checks for lint, type-check, unit tests and backend tests.
-   Keep local uploads, database volumes and secrets out of Git.
-   Document production requirements separately from local demo setup.

README must include: - Project overview and architecture. -
Prerequisites. - Installation and run commands. - Environment
variables. - Migration and seed instructions. - Demo accounts and
passwords for local development only. - How to upload knowledge
documents. - How RAG and escalation work. - How to run tests. - Known
limitations and troubleshooting. - Deployment notes.

## 22. Definition of done

The project is complete for the initial demonstration only when all P0
requirements below pass:

-   [ ] Application starts from documented instructions.
-   [ ] Database migrations run successfully.
-   [ ] Users can log in and role restrictions work.
-   [ ] Junior can create a conversation and ask a question.
-   [ ] Admin can upload an approved knowledge document.
-   [ ] Document is processed and indexed.
-   [ ] AI answer uses retrieved context and displays valid citations.
-   [ ] AI clearly says when evidence is insufficient.
-   [ ] Junior can escalate a question.
-   [ ] Mentor can see and claim the ticket.
-   [ ] Mentor can reply and add an internal note.
-   [ ] Junior can see public replies but cannot see internal notes.
-   [ ] Mentor can record a human review of the AI answer.
-   [ ] Ticket can be resolved and junior receives a notification.
-   [ ] Unauthorised users cannot access another employee's data.
-   [ ] Errors and loading states are handled.
-   [ ] Core automated tests pass.
-   [ ] README and `.env.example` are complete.
-   [ ] No API secrets are committed.
-   [ ] No important button is decorative or non-functional.

## 23. Instructions to the AI coding agent

Follow these instructions strictly when implementing this specification:

1.  Read this entire `spec.md` before writing code.
2.  Inspect the existing repository before changing files. Preserve
    working code and conventions where appropriate.
3.  Create a concise implementation plan and a checklist mapped to the
    phases and P0/P1/P2 priorities.
4.  Build a coherent working application, not a collection of
    disconnected screens.
5.  Use the specified stack consistently. If you must change a
    technology, explain why in `docs/architecture.md` and update this
    specification's implementation notes.
6.  Implement backend data models, migrations, API validation,
    authentication and permissions before relying on frontend-only mock
    data.
7.  Implement the P0 workflow end to end before P1 and P2.
8.  Keep the AI provider behind an adapter so the model can be changed
    through configuration.
9.  Keep prompts, retrieval, parsing, routing and business rules in
    separate testable modules.
10. Never trust LLM output for permissions, ticket state transitions,
    source identity or access control. Validate these in deterministic
    backend code.
11. Never show a source citation unless it maps to a real retrieved and
    authorised source.
12. Never publish a knowledge article without authorised human approval.
13. Never expose private mentor notes, restricted files or another
    employee's records.
14. Make every visible control functional. If a feature is not
    implemented, do not show a misleading active control; label it as
    planned or omit it from the MVP UI.
15. Use realistic but fictional demo data.
16. Add tests while implementing each module; do not postpone all
    testing until the end.
17. Run migrations, lint, type checks and tests regularly. Fix failures
    before moving to the next phase.
18. Do not silently skip a requirement. Record any deferred item and its
    reason in `docs/implementation-status.md`.
19. Do not claim a feature is complete unless it has been implemented
    and tested.
20. At the end, provide a summary of implemented features, commands to
    run the app, demo credentials, test results, environment variables
    still required and known limitations.

### Required build order

**Step 1:** Inspect repository and establish the frontend/backend
structure.\
**Step 2:** Set up Docker, database, migrations, configuration and seed
data.\
**Step 3:** Implement authentication, roles and protected layouts.\
**Step 4:** Implement junior and mentor dashboards.\
**Step 5:** Implement document upload, parsing, chunking, embeddings and
RAG.\
**Step 6:** Implement chat, conversation persistence, citations and
feedback.\
**Step 7:** Implement escalation tickets, mentor queue, replies and
notifications.\
**Step 8:** Implement human review and approved knowledge article
lifecycle.\
**Step 9:** Implement learning modules, assessments and progress.\
**Step 10:** Implement admin tools, analytics, audit logs and optional
scheduling.\
**Step 11:** Complete access-control, integration and end-to-end tests.\
**Step 12:** Update README, implementation status and demo instructions.

**Final instruction:** Prioritise a reliable hybrid employee-assistance
workflow over an impressive but unreliable collection of AI features.
ExpertBridge AI must demonstrate that AI can make expertise accessible
while senior employees remain involved in complex problem-solving,
validation and mentorship.

------------------------------------------------------------------------

## 24. Implementation notes

These notes record where the project differs from this specification, as
§23 rule 5 requires. The sections above are unchanged.

-   **AI provider (§9, §19).** The first provider is a local model,
    Qwen4-35B-A3B on the college club server, reached through an
    OpenAI-compatible API (`LLM_PROVIDER=local`). Gemini stays planned as
    a configurable alternative. The reasons are in
    `docs/decisions/0001-local-ai-model-first.md`.
-   **Build order (§17, §23).** As directed by the project reviewer, the
    first phase builds a simple version of the complete workflow, and
    later phases add features to it. Every item is kept. The mapping is in
    `IMPLEMENTATION_PLAN.md`, section 2.3.
-   **Other open points.** Decisions about gaps and contradictions are
    listed in `IMPLEMENTATION_PLAN.md`, section 3.
