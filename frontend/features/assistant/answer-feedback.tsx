"use client";

import { Eye, Flag, LifeBuoy, ThumbsDown, ThumbsUp } from "lucide-react";
import { useId, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { errorMessage } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { Message, ReportReason } from "@/types/api";

import { useRateAnswer, useReportAnswer } from "./queries";

export const REPORT_REASONS: Record<ReportReason, { label: string; help: string }> = {
  inaccurate: { label: "Inaccurate", help: "It is wrong or misleading." },
  unsafe: { label: "Unsafe", help: "Following it could cause harm or break a rule." },
  outdated: { label: "Outdated", help: "It describes an old way of working." },
};

/**
 * Helpful or not helpful, and reporting an answer. "Not helpful" opens the form to ask a senior
 * employee straight away, and a report offers it too.
 */
export function AnswerFeedback({
  conversationId,
  message,
  onEscalate,
}: {
  conversationId: string;
  message: Message;
  onEscalate: () => void;
}) {
  const rate = useRateAnswer(conversationId, message.id);
  const [reporting, setReporting] = useState(false);
  const [reasonClosed, setReasonClosed] = useState(false);
  const rating = message.feedback?.rating;
  const askReason = rating === "not_helpful" && !message.feedback?.reason && !reasonClosed;

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <span id={`rate-${message.id}`} className="text-xs text-muted-foreground">
          Was this answer helpful?
        </span>
        <div role="group" aria-labelledby={`rate-${message.id}`} className="flex gap-1">
          <Button
            variant="ghost"
            size="sm"
            aria-pressed={rating === "helpful"}
            disabled={rate.isPending}
            className={cn(rating === "helpful" && "bg-success-soft text-success")}
            onClick={() =>
              rate.mutate(
                { rating: "helpful" },
                { onSuccess: () => toast.success("Thank you for your feedback") },
              )
            }
          >
            <ThumbsUp aria-hidden /> Helpful
          </Button>
          <Button
            variant="ghost"
            size="sm"
            aria-pressed={rating === "not_helpful"}
            disabled={rate.isPending}
            className={cn(rating === "not_helpful" && "bg-warning-soft text-warning")}
            onClick={() => {
              setReasonClosed(false);
              rate.mutate({ rating: "not_helpful" }, { onSuccess: onEscalate });
            }}
          >
            <ThumbsDown aria-hidden /> Not helpful
          </Button>
        </div>
        {!message.report && (
          <Button variant="ghost" size="sm" onClick={() => setReporting(true)}>
            <Flag aria-hidden /> Report
          </Button>
        )}
      </div>
      {rate.error && (
        <p role="alert" className="text-sm text-destructive">
          {errorMessage(rate.error)}
        </p>
      )}
      {askReason && (
        <NotHelpfulReason
          onSave={(reason) =>
            rate.mutate(
              { rating: "not_helpful", reason },
              { onSuccess: () => toast.success("Thank you. Your reason was saved.") },
            )
          }
          onClose={() => setReasonClosed(true)}
          busy={rate.isPending}
        />
      )}
      {message.report && (
        <p role="note" className="flex items-start gap-1.5 text-sm text-muted-foreground">
          <Flag aria-hidden className="mt-0.5 size-3.5 shrink-0" />
          You reported this answer as {REPORT_REASONS[message.report.reason].label.toLowerCase()}.
          Reviewers can see this question and answer, but not the rest of your conversation.
        </p>
      )}
      <ReportDialog
        conversationId={conversationId}
        message={message}
        open={reporting}
        onOpenChange={setReporting}
        onEscalate={() => {
          setReporting(false);
          onEscalate();
        }}
      />
    </div>
  );
}

function NotHelpfulReason({
  onSave,
  onClose,
  busy,
}: {
  onSave: (reason: string) => void;
  onClose: () => void;
  busy: boolean;
}) {
  const [reason, setReason] = useState("");
  const id = useId();
  return (
    <form
      className="flex flex-wrap items-end gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        if (reason.trim()) onSave(reason.trim());
      }}
    >
      <div className="min-w-56 flex-1">
        <label htmlFor={id} className="mb-1 block text-xs text-muted-foreground">
          What was wrong? (optional)
        </label>
        <Input
          id={id}
          value={reason}
          maxLength={1000}
          onChange={(event) => setReason(event.target.value)}
        />
      </div>
      <Button type="submit" size="sm" variant="outline" disabled={busy || !reason.trim()}>
        Save reason
      </Button>
      <Button type="button" size="sm" variant="ghost" onClick={onClose}>
        No thanks
      </Button>
    </form>
  );
}

function ReportDialog({
  conversationId,
  message,
  open,
  onOpenChange,
  onEscalate,
}: {
  conversationId: string;
  message: Message;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onEscalate: () => void;
}) {
  const report = useReportAnswer(conversationId, message.id);
  const [reason, setReason] = useState<ReportReason | null>(null);
  const [details, setDetails] = useState("");
  const [missing, setMissing] = useState(false);
  const id = useId();

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto p-5 sm:max-w-lg">
        <DialogHeader>
          <DialogTitle className="text-lg">
            {report.isSuccess ? "Thank you for the report" : "Report this answer"}
          </DialogTitle>
          <DialogDescription>
            {report.isSuccess
              ? "Reviewers can now see this question and answer, and use your report to correct the company knowledge."
              : "Tell reviewers what is wrong, so the company knowledge can be corrected."}
          </DialogDescription>
        </DialogHeader>
        {report.isSuccess ? (
          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <Button variant="outline" onClick={() => onOpenChange(false)}>
              Close
            </Button>
            <Button onClick={onEscalate}>
              <LifeBuoy aria-hidden /> Ask a senior employee
            </Button>
          </div>
        ) : (
          <form
            noValidate
            className="space-y-4"
            onSubmit={(event) => {
              event.preventDefault();
              if (!reason) return setMissing(true);
              report.mutate({ reason, ...(details.trim() ? { details: details.trim() } : {}) });
            }}
          >
            {report.error && (
              <p role="alert" className="text-sm text-destructive">
                {errorMessage(report.error)}
              </p>
            )}
            <fieldset aria-describedby={missing ? `${id}-missing` : undefined}>
              <legend className="mb-2 text-sm font-medium">What is wrong with it?</legend>
              <div className="space-y-2">
                {(Object.keys(REPORT_REASONS) as ReportReason[]).map((value) => (
                  <label
                    key={value}
                    className="flex cursor-pointer items-start gap-2 rounded-lg border p-2.5 has-checked:border-primary has-checked:bg-primary/5"
                  >
                    <input
                      type="radio"
                      name={`${id}-reason`}
                      value={value}
                      checked={reason === value}
                      onChange={() => {
                        setReason(value);
                        setMissing(false);
                      }}
                      className="mt-1 accent-primary"
                    />
                    <span>
                      <span className="block text-sm font-medium">
                        {REPORT_REASONS[value].label}
                      </span>
                      <span className="block text-xs text-muted-foreground">
                        {REPORT_REASONS[value].help}
                      </span>
                    </span>
                  </label>
                ))}
              </div>
              {missing && (
                <p id={`${id}-missing`} className="mt-1 text-sm text-destructive">
                  Choose what is wrong
                </p>
              )}
            </fieldset>
            <div>
              <label htmlFor={`${id}-details`} className="mb-1 block text-sm font-medium">
                Details (optional)
              </label>
              <Textarea
                id={`${id}-details`}
                rows={3}
                maxLength={2000}
                value={details}
                onChange={(event) => setDetails(event.target.value)}
              />
              <p className="mt-1 text-xs text-muted-foreground">
                Do not include passwords or customer data.
              </p>
            </div>
            {/* Decision D15: people must know what leaves their private conversation. */}
            <p
              role="note"
              className="flex items-start gap-1.5 rounded-lg bg-muted p-3 text-sm text-muted-foreground"
            >
              <Eye aria-hidden className="mt-0.5 size-4 shrink-0" />
              Your question and this answer will be shared with reviewers, with your report. The
              rest of your conversation stays private, and your name is not shown to them.
            </p>
            <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
              <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={report.isPending}>
                {report.isPending ? "Sending…" : "Send report"}
              </Button>
            </div>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}
