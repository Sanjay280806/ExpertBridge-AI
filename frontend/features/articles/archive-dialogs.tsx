"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Archive, ArchiveRestore } from "lucide-react";
import { type ReactNode, useState } from "react";
import { useForm } from "react-hook-form";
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
import type { Article } from "@/types/api";

import { useArchiveArticle, useRestoreArticle } from "./queries";
import { forReaders } from "./readers";

const DIALOG = "max-h-[calc(100dvh-2rem)] overflow-y-auto p-5 sm:max-w-lg";

const schema = z.object({
  reason: z
    .string()
    .trim()
    .min(3, "Say why, so that others know whether to restore it")
    .max(2000, "Keep the reason within 2,000 characters"),
});

/** Takes the article out of use. Nothing is deleted. */
export function ArchiveDialog({ article }: { article: Article }) {
  const archive = useArchiveArticle(article.id);
  const [open, setOpen] = useState(false);
  const form = useForm({ resolver: zodResolver(schema), defaultValues: { reason: "" } });
  const problem = form.formState.errors.reason;
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        archive.reset();
        setOpen(next);
      }}
    >
      <DialogTrigger asChild>
        <Button variant="outline">
          <Archive aria-hidden /> Archive
        </Button>
      </DialogTrigger>
      <DialogContent className={DIALOG}>
        <DialogHeader>
          <DialogTitle className="text-lg">Archive this article?</DialogTitle>
          <DialogDescription className="wrap-break-word">
            Readers can no longer open “{article.title}”, and the AI stops using it at once. Nothing
            is deleted: a reviewer or an administrator can restore it.
          </DialogDescription>
        </DialogHeader>
        <form
          noValidate
          onSubmit={form.handleSubmit(async ({ reason }) => {
            try {
              await archive.mutateAsync({ reason, seen_updated_at: article.updated_at });
              setOpen(false);
            } catch {
              // Shown in the form.
            }
          })}
        >
          <FieldGroup>
            {archive.error ? <ErrorState error={archive.error} /> : null}
            <Field data-invalid={!!problem}>
              <FieldLabel htmlFor="archive-reason">Reason</FieldLabel>
              <Textarea
                id="archive-reason"
                rows={3}
                className="max-h-60"
                aria-invalid={!!problem}
                aria-describedby="archive-reason-help archive-reason-error"
                {...form.register("reason")}
              />
              <FieldDescription id="archive-reason-help">
                The people who look after the article see it in the history.
              </FieldDescription>
              <FieldError id="archive-reason-error" errors={[problem]} />
            </Field>
            <DialogButtons onCancel={() => setOpen(false)}>
              <Button type="submit" variant="destructive" disabled={archive.isPending}>
                {archive.isPending ? "Archiving…" : "Archive article"}
              </Button>
            </DialogButtons>
          </FieldGroup>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** Puts an archived article back into use. Asks first, because readers get it at once. */
export function RestoreDialog({ article }: { article: Article }) {
  const restore = useRestoreArticle(article.id);
  const [open, setOpen] = useState(false);
  const title = `“${article.title}”`;
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        restore.reset();
        setOpen(next);
      }}
    >
      <DialogTrigger asChild>
        <Button variant="outline">
          <ArchiveRestore aria-hidden /> Restore
        </Button>
      </DialogTrigger>
      <DialogContent className={DIALOG}>
        <DialogHeader>
          <DialogTitle className="text-lg">Restore this article?</DialogTitle>
          <DialogDescription className="wrap-break-word">
            {forReaders(article.access, {
              everyone: `Everyone in the company can then read ${title} again, and the AI will use it in its answers.`,
              nobody: `Nobody is chosen to read ${title}, so the AI will not use it.`,
              some: (readers) =>
                `${title} is for ${readers}. They can then read it again, and the AI will use it only in answers for them.`,
            })}
          </DialogDescription>
        </DialogHeader>
        {restore.error ? <ErrorState error={restore.error} /> : null}
        <DialogButtons onCancel={() => setOpen(false)}>
          <Button
            disabled={restore.isPending}
            onClick={() => restore.mutate(undefined, { onSuccess: () => setOpen(false) })}
          >
            {restore.isPending ? "Restoring…" : "Restore article"}
          </Button>
        </DialogButtons>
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
