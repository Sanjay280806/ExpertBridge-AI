"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Check, MessageSquareWarning, ThumbsDown } from "lucide-react";
import { type ReactNode, useState } from "react";
import { useForm, type UseFormReturn } from "react-hook-form";
import { z } from "zod";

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
import { Textarea } from "@/components/ui/textarea";
import { ApiError, errorMessage } from "@/lib/api";
import type { Article } from "@/types/api";

import { type NewArticleReview, useReviewArticle } from "./queries";
import { forReaders, writersOf } from "./readers";
import { PrivacyReminder } from "./shared";

/** Sends a decision. The answer says whether the dialog can close. */
type Decide = (decision: Omit<NewArticleReview, "seen_updated_at">) => Promise<boolean>;

type Props = {
  article: Article;
  /** Told why, when the article changed or somebody else decided first. "" for a new try. */
  onRefused: (why: string) => void;
  /** After a request for changes, the reviewer cannot open the article any more. */
  onSentBack: () => void;
  /** A new version was approved, so its text is now that of this article. */
  onReplaced: (articleId: string) => void;
  /** The typed comments. The page keeps them, because this part can disappear. */
  reason: string;
  onReason: (reason: string) => void;
};

/** The page shows here why a decision was refused. */
export const REFUSED_ID = "decision-refused";

/** The button that opened the dialog can be gone, and the message must not be missed. */
function focusRefused(event: Event) {
  const message = document.getElementById(REFUSED_ID);
  if (!message) return;
  event.preventDefault();
  message.focus();
}

/**
 * For reviewers, never for people who wrote, own or changed the article (D16). They decide about
 * exactly the text they read.
 */
export function ReviewCard(props: Props) {
  const { article, onRefused, onSentBack, onReplaced, reason, onReason } = props;
  const review = useReviewArticle(article.id);
  // Outside the dialogs, so closing one, or a decision that was refused, keeps the typed text.
  const form = useForm({ resolver: zodResolver(schema), defaultValues: { reason } });
  // The page reads the article again by itself, so the text can change under the reviewer.
  const [seen, setSeen] = useState(article.updated_at);
  const hasChanged = seen !== article.updated_at;

  const decide: Decide = async (decision) => {
    onRefused("");
    onReason(""); // On its way, so the page does not call it unsent.
    try {
      const decided = await review.mutateAsync({ ...decision, seen_updated_at: seen });
      if (decision.decision === "changes_requested") onSentBack();
      else if (decided.id !== article.id) onReplaced(decided.id);
      return true;
    } catch (error) {
      onReason(reason);
      if (!(error instanceof ApiError && error.status === 409)) return false; // Shown there.
      review.reset();
      onRefused(errorMessage(error));
      return true;
    }
  };
  const shared = {
    article,
    decide,
    isPending: review.isPending,
    error: review.error,
    // An error from an earlier try is forgotten.
    onOpen: () => {
      review.reset();
      onRefused("");
    },
    disabled: hasChanged,
  };
  return (
    <section
      aria-labelledby="article-review"
      className="space-y-3 rounded-xl border border-person/20 bg-person-soft p-4"
    >
      <h2 id="article-review" className="font-semibold">
        Your review
      </h2>
      <PrivacyReminder>
        Check that the text holds no names, customer data, passwords or other confidential details.
        Open “Text as written” below the article too: it also shows what formatting hides.
      </PrivacyReminder>
      {hasChanged && (
        <div role="status" className="space-y-2 rounded-lg border bg-card p-3 text-sm">
          <p>
            <strong>The article changed after you opened it.</strong> Read it again before you
            decide.
          </p>
          <Button variant="outline" size="sm" onClick={() => setSeen(article.updated_at)}>
            I have read it again
          </Button>
        </div>
      )}
      <div className="flex flex-col gap-2">
        <ApproveDialog {...shared} />
        <CommentsDialog {...shared} decision="changes_requested" form={form} onReason={onReason} />
        <CommentsDialog {...shared} decision="rejected" form={form} onReason={onReason} />
      </div>
    </section>
  );
}

type DialogProps = {
  article: Article;
  decide: Decide;
  isPending: boolean;
  error: unknown;
  onOpen: () => void;
  disabled: boolean;
};

const DIALOG = "max-h-[calc(100dvh-2rem)] overflow-y-auto p-5 sm:max-w-lg";

function ApproveDialog({ article, decide, isPending, error, onOpen, disabled }: DialogProps) {
  const [open, setOpen] = useState(false);
  const title = `“${article.title}”`;
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (next) onOpen();
        setOpen(next);
      }}
    >
      <DialogTrigger asChild>
        <Button className="w-full" disabled={disabled}>
          <Check aria-hidden /> Approve
        </Button>
      </DialogTrigger>
      <DialogContent className={DIALOG} onCloseAutoFocus={focusRefused}>
        <DialogHeader>
          <DialogTitle className="text-lg">Approve this article?</DialogTitle>
          <DialogDescription className="wrap-break-word">
            {article.is_new_version && "This text replaces the version that is in use now. "}
            {forReaders(article.access, {
              everyone: `Everyone in the company can then read ${title}, and the AI will use it in its answers.`,
              nobody: `Nobody is chosen to read ${title}, so the AI will not use it. Only its author, its owner and reviewers can open it.`,
              some: (readers) =>
                `${title} is for ${readers}. When you approve it, they can read it, and the AI will use it only in answers for them. Its author, its owner and reviewers can open it too.`,
            })}
          </DialogDescription>
        </DialogHeader>
        {error ? <ErrorState error={error} /> : null}
        <DialogButtons onCancel={() => setOpen(false)}>
          <Button
            disabled={isPending}
            onClick={async () => {
              if (await decide({ decision: "approved", comments: null })) setOpen(false);
            }}
          >
            {isPending ? "Approving…" : "Approve article"}
          </Button>
        </DialogButtons>
      </DialogContent>
    </Dialog>
  );
}

const schema = z.object({
  reason: z
    .string()
    .trim()
    .min(1, "Say what has to change, so that the author can improve it")
    .max(2000, "Keep your comments within 2,000 characters"),
});

type CommentsForm = UseFormReturn<z.infer<typeof schema>>;

const WITH_COMMENTS = {
  changes_requested: {
    open: "Request changes",
    icon: MessageSquareWarning,
    variant: "outline",
    title: "Ask for changes",
    description: (writers: string) =>
      `The article becomes a draft again. ${writers} can change it and submit it again. Until then you cannot open it.`,
    label: "What has to change",
    send: "Request changes",
    sending: "Sending…",
  },
  rejected: {
    open: "Reject",
    icon: ThumbsDown,
    variant: "destructive",
    title: "Reject this article",
    description: (writers: string) =>
      `For an article that should not be used. Other employees and the AI cannot use it. ${writers} can still change it and submit it again.`,
    label: "Reason",
    send: "Reject article",
    sending: "Rejecting…",
  },
} as const;

type CommentsProps = DialogProps &
  Pick<Props, "onReason"> & { decision: keyof typeof WITH_COMMENTS; form: CommentsForm };

/** For the two decisions that need comments. Both dialogs share one text, so nothing is typed twice. */
function CommentsDialog({
  article,
  decide,
  isPending,
  error,
  onOpen,
  disabled,
  decision,
  form,
  onReason,
}: CommentsProps) {
  const [open, setOpen] = useState(false);
  const texts = WITH_COMMENTS[decision];
  const problem = form.formState.errors.reason;
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (next) {
          form.clearErrors();
          onOpen();
        }
        setOpen(next);
      }}
    >
      <DialogTrigger asChild>
        <Button variant={texts.variant} className="w-full" disabled={disabled}>
          <texts.icon aria-hidden /> {texts.open}
        </Button>
      </DialogTrigger>
      <DialogContent className={DIALOG} onCloseAutoFocus={focusRefused}>
        <DialogHeader>
          <DialogTitle className="text-lg">{texts.title}</DialogTitle>
          <DialogDescription>{texts.description(writersOf(article))}</DialogDescription>
        </DialogHeader>
        <form
          noValidate
          onSubmit={form.handleSubmit(async (values) => {
            if (await decide({ decision, comments: values.reason })) setOpen(false);
          })}
        >
          <FieldGroup>
            {error ? <ErrorState error={error} /> : null}
            <Field data-invalid={!!problem}>
              <FieldLabel htmlFor="review-comments">{texts.label}</FieldLabel>
              <Textarea
                id="review-comments"
                rows={5}
                className="max-h-60"
                readOnly={isPending}
                aria-invalid={!!problem}
                aria-describedby="review-comments-help review-comments-error"
                {...form.register("reason", { onChange: (event) => onReason(event.target.value) })}
              />
              <FieldDescription id="review-comments-help">
                {writersOf(article)} will see it. Say what has to change.
              </FieldDescription>
              <FieldError id="review-comments-error" errors={[problem]} />
            </Field>
            <DialogButtons onCancel={() => setOpen(false)}>
              <Button
                type="submit"
                variant={decision === "rejected" ? "destructive" : "default"}
                disabled={isPending}
              >
                {isPending ? texts.sending : texts.send}
              </Button>
            </DialogButtons>
          </FieldGroup>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function DialogButtons({ onCancel, children }: { onCancel: () => void; children: ReactNode }) {
  return (
    <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
      <Button type="button" variant="outline" onClick={onCancel}>
        Cancel
      </Button>
      {children}
    </div>
  );
}
