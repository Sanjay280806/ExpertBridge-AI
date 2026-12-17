"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Eye, LifeBuoy } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useForm, type UseFormReturn } from "react-hook-form";
import { z } from "zod";

import { Markdown } from "@/components/markdown";
import { ErrorState } from "@/components/states";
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
import { shorten } from "@/lib/format";
import { useMounted } from "@/lib/use-mounted";
import type { Message } from "@/types/api";

import { useCreateTicket } from "./queries";

const schema = z.object({
  title: z.string().trim().min(3, "Write a short title").max(200, "Keep the title shorter"),
  description: z
    .string()
    .trim()
    .min(3, "Describe what you need")
    .max(5000, "Keep the description under 5000 characters"),
  priority: z.enum(["low", "normal", "high"]),
});
type Values = z.infer<typeof schema>;

type Share = { message: Message; question?: string };

export function EscalateDialog({
  label,
  variant = "default",
  share,
  onInUseChange,
  open: shown,
  onOpenChange,
  draft,
}: {
  label: string;
  variant?: "default" | "outline";
  share?: Share;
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
  // Kept outside the window, so that closing it by accident does not delete the text.
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: draft ? fromDraft(draft) : startValues(share),
  });
  const inUse = open || form.formState.isDirty;
  useEffect(() => onInUseChange?.(inUse), [inUse, onInUseChange]);
  // A rating or report made later is added to the text, unless the user has changed it already.
  const feedback = share?.message.feedback;
  const report = share?.message.report;
  useEffect(() => {
    if (!form.formState.isDirty) form.reset(draft ? fromDraft(draft) : startValues(share));
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only when the rating or report changes
  }, [feedback, report]);

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant={variant}>
          <LifeBuoy aria-hidden /> {label}
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto p-5 sm:max-w-xl">
        <DialogHeader>
          <DialogTitle className="text-lg">Ask a senior employee</DialogTitle>
          <DialogDescription>
            This creates a ticket. Any senior mentor can pick it up and reply to you there.
          </DialogDescription>
        </DialogHeader>
        <TicketForm form={form} share={share} onCancel={() => setOpen(false)} />
      </DialogContent>
    </Dialog>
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
    title: shorten(draft, 120),
    description: `The AI assistant could not take my question:\n\n${draft}`.slice(0, 5000),
    priority: "normal",
  };
}

function startValues(share?: Share): Values {
  const unsafe = share?.message.report?.reason === "unsafe";
  return {
    title: share?.question ? shorten(share.question, 120) : "",
    description: share ? firstDescription(share).slice(0, 5000) : "",
    priority: share?.message.risk_level === "high" || unsafe ? "high" : "normal",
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

function TicketForm({
  form,
  share,
  onCancel,
}: {
  form: UseFormReturn<Values>;
  share?: Share;
  onCancel: () => void;
}) {
  const router = useRouter();
  const create = useCreateTicket();
  const mounted = useMounted();
  const { errors } = form.formState;

  const submit = form.handleSubmit(async (values) => {
    const ticket = await create
      .mutateAsync({ ...values, message_id: share?.message.id ?? null })
      .catch(() => null); // The error is shown above the form.
    if (!ticket) return;
    form.reset();
    // Whoever closed the window in the meantime stays on this page.
    if (mounted.current) router.push(`/tickets/${ticket.id}`);
  });

  return (
    <form noValidate onSubmit={submit}>
      <FieldGroup>
        {create.error && <ErrorState error={create.error} />}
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
            Say what you already tried. Do not include passwords or customer data.
          </FieldDescription>
          <FieldError id="ticket-description-error" errors={[errors.description]} />
        </Field>
        <Field>
          <FieldLabel htmlFor="ticket-priority">Priority</FieldLabel>
          <NativeSelect id="ticket-priority" {...form.register("priority")}>
            <NativeSelectOption value="low">Low: no hurry</NativeSelectOption>
            <NativeSelectOption value="normal">Normal</NativeSelectOption>
            <NativeSelectOption value="high">High: I cannot continue my work</NativeSelectOption>
          </NativeSelect>
        </Field>
        <SharedPreview share={share} />
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button type="button" variant="outline" onClick={onCancel}>
            Cancel
          </Button>
          <Button type="submit" disabled={create.isPending || create.isSuccess}>
            {create.isPending ? "Creating…" : "Create ticket"}
          </Button>
        </div>
      </FieldGroup>
    </form>
  );
}

/** Spec section 14: people must know what leaves their private conversation before it does. */
function SharedPreview({ share }: { share?: Share }) {
  const answer = share?.message.sender_type === "assistant" ? share.message : null;
  return (
    <section aria-label="What will be shared" className="rounded-lg bg-muted p-3">
      <h3 className="flex items-center gap-1.5 text-sm font-medium">
        <Eye aria-hidden className="size-4" /> What senior mentors will see
      </h3>
      {share ? (
        <>
          <p className="mt-1 text-sm text-muted-foreground">
            The text above, your name and job title, and a copy of the items below. The rest of your
            conversation stays private.
          </p>
          <dl className="mt-2 max-h-52 space-y-2 overflow-y-auto rounded-md border bg-white p-3 text-sm">
            <div>
              <dt className="text-xs text-muted-foreground">Your question</dt>
              <dd className="wrap-break-word whitespace-pre-wrap">
                {share.question ?? "The question that this answer belongs to"}
              </dd>
            </div>
            {answer && (
              <div>
                <dt className="text-xs text-muted-foreground">The AI answer</dt>
                <dd>
                  <Markdown citations={answer.sources.map((source) => source.citation_number)}>
                    {answer.content}
                  </Markdown>
                </dd>
              </div>
            )}
            {answer && answer.sources.length > 0 && (
              <div>
                <dt className="text-xs text-muted-foreground">
                  Its sources, with the quoted passages
                </dt>
                <dd>{answer.sources.map((source) => source.source_title).join(", ")}</dd>
              </div>
            )}
          </dl>
        </>
      ) : (
        <p className="mt-1 text-sm text-muted-foreground">
          Only the text above, your name and your job title. Nothing from your AI conversations is
          shared.
        </p>
      )}
    </section>
  );
}
