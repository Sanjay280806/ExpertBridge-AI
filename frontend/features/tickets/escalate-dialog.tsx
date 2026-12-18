"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Eye, LifeBuoy, type LucideIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { type ReactNode, useEffect, useState } from "react";
import { type Control, useForm, type UseFormReturn, useWatch } from "react-hook-form";
import { z } from "zod";

import { Markdown } from "@/components/markdown";
import { ErrorState } from "@/components/states";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { useCurrentUser } from "@/features/auth/session";
import { useMessages } from "@/features/assistant/queries";
import { shorten } from "@/lib/format";
import { useMounted } from "@/lib/use-mounted";
import type { Message, Ticket, TicketFormOptions } from "@/types/api";

import { FilePicker, refusedText } from "./attachments";
import {
  type NewTicket,
  uploadAll,
  useCreateTicket,
  useTicketFormOptions,
  useUpdateDraft,
} from "./queries";

const MAX_TAGS = 5;
const MAX_SHARED = 20;

/** "Docker, #CI" becomes ["docker", "ci"]: lower case, without "#" and repeats. */
export function splitTags(text: string): string[] {
  const tags = text
    .split(/[,\n]/)
    .map((tag) => tag.trim().replace(/^#+/, "").trim().toLowerCase())
    .filter(Boolean);
  return [...new Set(tags)];
}

const optionalText = (max: number) =>
  z.string().trim().max(max, `Keep this under ${max} characters`);

const schema = z
  .object({
    title: z.string().trim().min(3, "Write a short title").max(200, "Keep the title shorter"),
    description: z
      .string()
      .trim()
      .min(3, "Describe what you need")
      .max(5000, "Keep the description under 5000 characters"),
    priority: z.enum(["low", "normal", "high", "urgent"]),
    urgent_reason: optionalText(1000),
    category_id: z.string(),
    tags: z.string(),
    attempted_steps: optionalText(5000),
    expected_outcome: optionalText(2000),
    preferred_mentor_id: z.string(),
    preferred_team_id: z.string(),
    message_ids: z.array(z.string()).max(MAX_SHARED, `Share at most ${MAX_SHARED} messages`),
  })
  .superRefine((values, context) => {
    if (values.priority === "urgent" && values.urgent_reason.length < 3) {
      context.addIssue({
        code: "custom",
        path: ["urgent_reason"],
        message: "Say why this is urgent",
      });
    }
    const tags = splitTags(values.tags);
    if (tags.length > MAX_TAGS) {
      context.addIssue({ code: "custom", path: ["tags"], message: `Use at most ${MAX_TAGS} tags` });
    } else if (tags.some((tag) => tag.length > 30)) {
      context.addIssue({
        code: "custom",
        path: ["tags"],
        message: "Keep each tag under 30 characters",
      });
    }
  });
type Values = z.infer<typeof schema>;

/** The answer (or question) the user started from. */
type Share = { message: Message; question?: string };

/** A message that can be shared, as the form lists it. */
type Choice = {
  id: string;
  kind: "question" | "answer";
  content: string;
  sources: string[];
  citations: number[];
};

const EMPTY: Values = {
  title: "",
  description: "",
  priority: "normal",
  urgent_reason: "",
  category_id: "",
  tags: "",
  attempted_steps: "",
  expected_outcome: "",
  preferred_mentor_id: "",
  preferred_team_id: "",
  message_ids: [],
};

export function EscalateDialog({
  label,
  variant = "default",
  icon: Icon = LifeBuoy,
  share,
  conversationId,
  edit,
  onInUseChange,
  open: shown,
  onOpenChange,
  draft,
}: {
  label: string;
  variant?: "default" | "outline";
  icon?: LucideIcon;
  share?: Share;
  /** Offers every question and answer of this conversation to choose from (D14). */
  conversationId?: string;
  /** A draft to change and send. */
  edit?: Ticket;
  /** In use means: the window is open, or it holds text that the user changed. */
  onInUseChange?: (inUse: boolean) => void;
  /** To open the window from elsewhere, such as after "Not helpful". */
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  /** A question that could not be sent to the AI. It becomes the start of the ticket. */
  draft?: string;
}) {
  const [ownOpen, setOwnOpen] = useState(false);
  const open = shown ?? ownOpen;
  const setOpen = onOpenChange ?? setOwnOpen;
  const start = () => (edit ? fromTicket(edit) : draft ? fromDraft(draft) : startValues(share));
  // Kept outside the window, so that closing it by accident does not delete the text.
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: start() });
  const inUse = open || form.formState.isDirty;
  useEffect(() => onInUseChange?.(inUse), [inUse, onInUseChange]);
  // A rating or report made later is added to the text, unless the user has changed it already.
  const feedback = share?.message.feedback;
  const report = share?.message.report;
  useEffect(() => {
    if (!form.formState.isDirty) form.reset(start());
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only when the rating or report changes
  }, [feedback, report]);

  const fixed = edit ? choicesFromTicket(edit) : choicesFromShare(share);
  const formProps = {
    form,
    edit,
    suggestedCategory: share?.message.category ?? null,
    onDone: () => setOpen(false),
  };
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant={variant}>
          <Icon aria-hidden /> {label}
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto p-5 sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle className="text-lg">
            {edit ? `Edit draft ${edit.ticket_number}` : "Ask a senior employee"}
          </DialogTitle>
          <DialogDescription>
            This creates a ticket. A senior mentor picks it up and replies to you there. Save it as
            a draft to finish it later; only you can see a draft.
          </DialogDescription>
        </DialogHeader>
        {conversationId ? (
          <ConversationTicketForm conversationId={conversationId} fixed={fixed} {...formProps} />
        ) : (
          <TicketForm choices={fixed} {...formProps} />
        )}
      </DialogContent>
    </Dialog>
  );
}

/** Lists the questions and answers of the conversation, so the user can choose what to share. */
function ConversationTicketForm({
  conversationId,
  fixed,
  ...props
}: Omit<TicketFormProps, "choices"> & { conversationId: string; fixed: Choice[] }) {
  const messages = useMessages(conversationId, { reuse: true });
  const listed = (messages.data ?? []).flatMap(toChoice);
  const ids = new Set(listed.map((choice) => choice.id));
  return <TicketForm choices={[...listed, ...fixed.filter(({ id }) => !ids.has(id))]} {...props} />;
}

function toChoice(message: Message): Choice[] {
  if (message.sender_type === "user") {
    return [
      { id: message.id, kind: "question", content: message.content, sources: [], citations: [] },
    ];
  }
  if (message.sender_type === "assistant") {
    return [
      {
        id: message.id,
        kind: "answer",
        content: message.content,
        sources: message.sources.map((source) => source.source_title),
        citations: message.sources.map((source) => source.citation_number),
      },
    ];
  }
  return [];
}

/** An answer is shared with its question. A notice such as "the AI is not available" is not. */
function choicesFromShare(share?: Share): Choice[] {
  if (!share) return [];
  const { message } = share;
  const question: Choice[] =
    message.sender_type === "user"
      ? toChoice(message)
      : message.question_id
        ? [
            {
              id: message.question_id,
              kind: "question",
              content: share.question ?? "The question that this answer belongs to",
              sources: [],
              citations: [],
            },
          ]
        : [];
  return message.sender_type === "assistant" ? [...question, ...toChoice(message)] : question;
}

function choicesFromTicket(ticket: Ticket): Choice[] {
  return (ticket.shared_context?.messages ?? []).flatMap((message) =>
    message.id
      ? [
          {
            id: message.id,
            kind: message.sender_type === "user" ? ("question" as const) : ("answer" as const),
            content: message.content,
            sources: message.answer?.sources.map((source) => source.source_title) ?? [],
            citations: message.answer?.sources.map((source) => source.citation_number) ?? [],
          },
        ]
      : [],
  );
}

const REASONS: Record<string, string> = {
  supported: "The AI assistant answered this, but I still need help.",
  partially_supported:
    "The AI assistant answered only part of this, and I need help with the rest.",
  conflicting: "The AI assistant found company documents that disagree about this.",
  general_knowledge_only:
    "The AI assistant found no company document about this and gave only a general explanation.",
  insufficient: "The AI assistant did not find enough company information to answer this.",
};

const REPORTED: Record<string, string> = {
  inaccurate: "I reported the AI answer as inaccurate.",
  unsafe: "I reported the AI answer as unsafe.",
  outdated: "I reported the AI answer as outdated.",
};

function fromDraft(draft: string): Values {
  return {
    ...EMPTY,
    title: shorten(draft, 120),
    description: `The AI assistant could not take my question:\n\n${draft}`.slice(0, 5000),
  };
}

function startValues(share?: Share): Values {
  const unsafe = share?.message.report?.reason === "unsafe";
  return {
    ...EMPTY,
    title: share?.question ? shorten(share.question, 120) : "",
    description: share ? firstDescription(share).slice(0, 5000) : "",
    priority: share?.message.risk_level === "high" || unsafe ? "high" : "normal",
    message_ids: choicesFromShare(share).map(({ id }) => id),
  };
}

function fromTicket(ticket: Ticket): Values {
  return {
    title: ticket.title,
    description: ticket.description,
    priority: ticket.priority,
    urgent_reason: ticket.urgent_reason ?? "",
    category_id: ticket.category?.id ?? "",
    tags: ticket.tags.join(", "),
    attempted_steps: ticket.attempted_steps ?? "",
    expected_outcome: ticket.expected_outcome ?? "",
    preferred_mentor_id: ticket.preferred_mentor?.id ?? "",
    preferred_team_id: ticket.preferred_team?.id ?? "",
    message_ids: choicesFromTicket(ticket).map(({ id }) => id),
  };
}

function firstDescription({ message, question }: Share): string {
  const { feedback, report } = message;
  let reason =
    message.sender_type !== "assistant"
      ? "The AI assistant could not answer this."
      : (REASONS[message.evidence_status ?? "insufficient"] ?? REASONS.insufficient);
  if (report) {
    reason = [REPORTED[report.reason], report.details].filter(Boolean).join(" ");
  } else if (feedback?.rating === "not_helpful") {
    reason = ["The AI answer did not help me.", feedback.reason].filter(Boolean).join(" ");
  }
  const why = message.escalation_reasons ?? [];
  const reasons = why.length
    ? `\n\nWhy a mentor was recommended:\n${why.map((r) => `- ${r}`).join("\n")}`
    : "";
  return question ? `${reason}\n\n${question}${reasons}` : `${reason}${reasons}`;
}

const orNull = (text: string) => text.trim() || null;

function toBody(values: Values, submit: boolean): NewTicket {
  return {
    title: values.title,
    description: values.description,
    priority: values.priority,
    urgent_reason: values.priority === "urgent" ? orNull(values.urgent_reason) : null,
    category_id: values.category_id || null,
    tags: splitTags(values.tags),
    attempted_steps: orNull(values.attempted_steps),
    expected_outcome: orNull(values.expected_outcome),
    preferred_mentor_id: values.preferred_mentor_id || null,
    preferred_team_id: values.preferred_team_id || null,
    message_ids: values.message_ids,
    submit,
  };
}

type TicketFormProps = {
  form: UseFormReturn<Values>;
  choices: Choice[];
  edit?: Ticket;
  suggestedCategory: string | null;
  onDone: () => void;
};

function TicketForm({ form, choices, edit, suggestedCategory, onDone }: TicketFormProps) {
  const router = useRouter();
  const create = useCreateTicket();
  const update = useUpdateDraft(edit?.id ?? "");
  const saving = edit ? update : create;
  const mounted = useMounted();
  const options = useTicketFormOptions(true);
  const { errors } = form.formState;
  const priority = useWatch({ control: form.control, name: "priority" });
  // Files are sent after the ticket exists. A draft gets more files on its own page.
  const [files, setFiles] = useState<File[]>([]);
  const [uploading, setUploading] = useState(false);
  const busy = saving.isPending || uploading;

  // The category the AI found for the question (slice 2.6) is suggested; the user can change it.
  const suggestedId =
    options.data?.categories.find(({ name }) => name === suggestedCategory)?.id ?? "";
  const categoryIsSuggested =
    useWatch({ control: form.control, name: "category_id" }) === suggestedId;
  useEffect(() => {
    if (
      suggestedId &&
      !form.getFieldState("category_id").isDirty &&
      !form.getValues("category_id")
    ) {
      form.resetField("category_id", { defaultValue: suggestedId });
    }
  }, [form, suggestedId]);

  const save = (submit: boolean) =>
    form.handleSubmit(async (values) => {
      const ticket = await saving.mutateAsync(toBody(values, submit)).catch(() => null); // The error is shown above the form.
      if (!ticket) return;
      form.reset(edit ? values : undefined);
      if (edit) {
        onDone();
        return;
      }
      if (files.length) {
        setUploading(true);
        const refused = await uploadAll(ticket.id, files).finally(() => setUploading(false));
        if (refused.length) {
          toast.error(`${refusedText(refused)} You can add files on the ticket page.`);
        }
      }
      // Whoever closed the window in the meantime stays on this page.
      if (mounted.current) router.push(`/tickets/${ticket.id}`);
    });

  return (
    <form noValidate onSubmit={save(true)}>
      <FieldGroup>
        {saving.error && <ErrorState error={saving.error} />}
        <Field data-invalid={!!errors.title}>
          <FieldLabel htmlFor="ticket-title">Title</FieldLabel>
          <Input
            id="ticket-title"
            aria-invalid={!!errors.title}
            aria-describedby="ticket-title-error"
            {...form.register("title")}
          />
          <FieldError id="ticket-title-error" errors={[errors.title]} />
        </Field>
        <Field data-invalid={!!errors.description}>
          <FieldLabel htmlFor="ticket-description">What do you need help with?</FieldLabel>
          <Textarea
            id="ticket-description"
            rows={5}
            className="max-h-60"
            aria-invalid={!!errors.description}
            aria-describedby="ticket-description-help ticket-description-error"
            {...form.register("description")}
          />
          <FieldDescription id="ticket-description-help">
            Do not include passwords or customer data.
          </FieldDescription>
          <FieldError id="ticket-description-error" errors={[errors.description]} />
        </Field>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field>
            <FieldLabel htmlFor="ticket-category">Category</FieldLabel>
            <NativeSelect
              id="ticket-category"
              aria-describedby="ticket-category-help"
              {...form.register("category_id")}
            >
              <NativeSelectOption value="">Not sure</NativeSelectOption>
              {options.data?.categories.map((category) => (
                <NativeSelectOption key={category.id} value={category.id}>
                  {category.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
            {suggestedId && categoryIsSuggested && (
              <FieldDescription id="ticket-category-help">
                Suggested by the AI from your question. You can change it.
              </FieldDescription>
            )}
          </Field>
          <Field>
            <FieldLabel htmlFor="ticket-priority">Priority</FieldLabel>
            <NativeSelect
              id="ticket-priority"
              aria-describedby="ticket-priority-help"
              {...form.register("priority")}
            >
              <NativeSelectOption value="low">Low: no hurry</NativeSelectOption>
              <NativeSelectOption value="normal">Normal</NativeSelectOption>
              <NativeSelectOption value="high">High: I cannot continue my work</NativeSelectOption>
              <NativeSelectOption value="urgent">Urgent: others are blocked too</NativeSelectOption>
            </NativeSelect>
            {priority === "urgent" && (
              <FieldDescription id="ticket-priority-help">
                Not a guaranteed immediate response. Urgent tickets are shown first to senior
                mentors.
              </FieldDescription>
            )}
          </Field>
        </div>
        {priority === "urgent" && (
          <Field data-invalid={!!errors.urgent_reason}>
            <FieldLabel htmlFor="ticket-urgent-reason">Why is it urgent?</FieldLabel>
            <Textarea
              id="ticket-urgent-reason"
              rows={2}
              aria-invalid={!!errors.urgent_reason}
              aria-describedby="ticket-urgent-reason-error"
              {...form.register("urgent_reason")}
            />
            <FieldError id="ticket-urgent-reason-error" errors={[errors.urgent_reason]} />
          </Field>
        )}

        <Field data-invalid={!!errors.attempted_steps}>
          <FieldLabel htmlFor="ticket-attempted">What have you tried? (optional)</FieldLabel>
          <Textarea
            id="ticket-attempted"
            rows={3}
            className="max-h-48"
            aria-invalid={!!errors.attempted_steps}
            aria-describedby="ticket-attempted-error"
            {...form.register("attempted_steps")}
          />
          <FieldError id="ticket-attempted-error" errors={[errors.attempted_steps]} />
        </Field>
        <Field data-invalid={!!errors.expected_outcome}>
          <FieldLabel htmlFor="ticket-expected">What should happen? (optional)</FieldLabel>
          <Textarea
            id="ticket-expected"
            rows={2}
            className="max-h-40"
            aria-invalid={!!errors.expected_outcome}
            aria-describedby="ticket-expected-error"
            {...form.register("expected_outcome")}
          />
          <FieldError id="ticket-expected-error" errors={[errors.expected_outcome]} />
        </Field>
        <Field data-invalid={!!errors.tags}>
          <FieldLabel htmlFor="ticket-tags">Tags (optional)</FieldLabel>
          <Input
            id="ticket-tags"
            placeholder="docker, migrations"
            aria-invalid={!!errors.tags}
            aria-describedby="ticket-tags-help ticket-tags-error"
            {...form.register("tags")}
          />
          <FieldDescription id="ticket-tags-help">
            Up to {MAX_TAGS} words, separated by commas.
          </FieldDescription>
          <FieldError id="ticket-tags-error" errors={[errors.tags]} />
        </Field>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field>
            <FieldLabel htmlFor="ticket-mentor">Preferred mentor (optional)</FieldLabel>
            <NativeSelect id="ticket-mentor" {...form.register("preferred_mentor_id")}>
              <NativeSelectOption value="">No preference</NativeSelectOption>
              {options.data?.mentors.map((mentor) => (
                <NativeSelectOption key={mentor.id} value={mentor.id}>
                  {mentorLabel(mentor)}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field>
            <FieldLabel htmlFor="ticket-team">Preferred team (optional)</FieldLabel>
            <NativeSelect id="ticket-team" {...form.register("preferred_team_id")}>
              <NativeSelectOption value="">No preference</NativeSelectOption>
              {options.data?.teams.map((team) => (
                <NativeSelectOption key={team.id} value={team.id}>
                  {team.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
        </div>
        {options.error ? (
          <p role="status" className="text-sm text-muted-foreground">
            The lists of categories, mentors and teams could not be loaded. You can still send the
            ticket without them.
          </p>
        ) : null}

        {choices.length > 0 && <MessageChoices form={form} choices={choices} />}
        {!edit && (
          <FilePicker
            id="ticket-new-files"
            label="Files (optional)"
            files={files}
            onChange={setFiles}
            disabled={busy}
          />
        )}
        <SharedPreview
          control={form.control}
          choices={choices}
          options={options.data}
          files={files}
        />

        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button type="button" variant="ghost" onClick={onDone}>
            Cancel
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={busy}
            onClick={() => void save(false)()}
          >
            {edit ? "Save draft" : "Save as draft"}
          </Button>
          <Button type="submit" disabled={busy || (!edit && create.isSuccess)}>
            {saving.isPending
              ? "Saving…"
              : uploading
                ? "Adding files…"
                : edit
                  ? "Send ticket"
                  : "Create ticket"}
          </Button>
        </div>
      </FieldGroup>
    </form>
  );
}

function mentorLabel(mentor: TicketFormOptions["mentors"][number]): string {
  const expertise = mentor.expertise_tags.slice(0, 3).join(", ");
  const away =
    mentor.availability_status !== "available" || !mentor.accepting_requests
      ? " (not taking requests now)"
      : "";
  return `${mentor.name}${expertise ? `: ${expertise}` : ""}${away}`;
}

/** The user picks which questions and answers leave the private conversation (D14). */
function MessageChoices({ form, choices }: { form: UseFormReturn<Values>; choices: Choice[] }) {
  const error = form.formState.errors.message_ids;
  const chosen = useWatch({ control: form.control, name: "message_ids" });
  const toggle = (id: string, on: boolean) => {
    // Kept in conversation order, which is also the order on the ticket.
    const next = new Set(chosen);
    if (on) next.add(id);
    else next.delete(id);
    form.setValue(
      "message_ids",
      choices.map((choice) => choice.id).filter((choiceId) => next.has(choiceId)),
      { shouldDirty: true, shouldValidate: form.formState.isSubmitted },
    );
  };
  return (
    <fieldset className="space-y-2" aria-describedby="share-help share-error">
      <legend className="text-sm font-medium">Messages to share</legend>
      <p id="share-help" className="text-sm text-muted-foreground">
        Only the ones you tick are copied into the ticket. The rest of the conversation stays
        private.
      </p>
      <ul className="max-h-52 space-y-1 overflow-y-auto rounded-md border p-2">
        {choices.map((choice) => (
          <li key={choice.id}>
            <label className="flex items-start gap-2 rounded px-1 py-1 text-sm hover:bg-muted">
              <input
                type="checkbox"
                checked={chosen.includes(choice.id)}
                onChange={(event) => toggle(choice.id, event.target.checked)}
                className="mt-1 size-4 shrink-0 accent-primary"
              />
              <span className="min-w-0 wrap-break-word">
                <span className="font-medium">
                  {choice.kind === "question" ? "Your question: " : "AI answer: "}
                </span>
                {shorten(choice.content, 140)}
              </span>
            </label>
          </li>
        ))}
      </ul>
      {error && (
        <p id="share-error" role="alert" className="text-sm text-destructive">
          {error.message}
        </p>
      )}
    </fieldset>
  );
}

/** Spec section 14: people must know what leaves their private conversation before it does. */
function SharedPreview({
  control,
  choices,
  options,
  files = [],
}: {
  control: Control<Values>;
  choices: Choice[];
  options?: TicketFormOptions;
  files?: File[];
}) {
  const user = useCurrentUser();
  const values = useWatch({ control });
  const chosen = new Set(values.message_ids ?? []);
  const shared = choices.filter(({ id }) => chosen.has(id));
  const category = options?.categories.find(({ id }) => id === values.category_id)?.name;
  const mentor = options?.mentors.find(({ id }) => id === values.preferred_mentor_id)?.name;
  const team = options?.teams.find(({ id }) => id === values.preferred_team_id)?.name;
  const tags = splitTags(values.tags ?? "");
  const facts: [string, ReactNode][] = [
    ["Category", category],
    ["Urgent because", values.priority === "urgent" ? values.urgent_reason?.trim() : null],
    ["Tags", tags.length ? tags.join(", ") : null],
    ["What you tried", values.attempted_steps?.trim()],
    ["What should happen", values.expected_outcome?.trim()],
    ["Preferred mentor", mentor],
    ["Preferred team", team],
    ["Files", files.length ? files.map(({ name }) => name).join(", ") : null],
  ];
  return (
    <section aria-label="What will be shared" className="rounded-lg bg-muted p-3">
      <h3 className="flex items-center gap-1.5 text-sm font-medium">
        <Eye aria-hidden className="size-4" /> What senior mentors will see
      </h3>
      <p className="mt-1 text-sm text-muted-foreground">
        Your name ({user.name}) and job title, the details above
        {shared.length
          ? ", and a copy of the messages below. The rest of your conversation stays private."
          : ". Nothing from your AI conversations is shared."}
      </p>
      <dl className="mt-2 max-h-72 space-y-2 overflow-y-auto rounded-md border bg-white p-3 text-sm">
        {facts
          .filter(([, value]) => value)
          .map(([name, value]) => (
            <div key={name}>
              <dt className="text-xs text-muted-foreground">{name}</dt>
              <dd className="wrap-break-word whitespace-pre-wrap">{value}</dd>
            </div>
          ))}
        {shared.map((choice) => (
          <div key={choice.id}>
            <dt className="text-xs text-muted-foreground">
              {choice.kind === "question" ? "Your question" : "The AI answer"}
            </dt>
            <dd className="wrap-break-word">
              {choice.kind === "question" ? (
                <span className="whitespace-pre-wrap">{choice.content}</span>
              ) : (
                <Markdown citations={choice.citations}>{choice.content}</Markdown>
              )}
              {choice.sources.length > 0 && (
                <p className="mt-1 text-xs text-muted-foreground">
                  Its sources, with the quoted passages: {choice.sources.join(", ")}
                </p>
              )}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
