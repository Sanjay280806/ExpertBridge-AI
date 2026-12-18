"use client";

import { Download, FileText, Paperclip, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldLabel } from "@/components/ui/field";
import { ACCEPT, FILE_TYPE_ERROR, FILE_TYPES, MAX_FILE_MB } from "@/features/knowledge/shared";
import { download, errorMessage } from "@/lib/api";
import { formatFileSize } from "@/lib/format";
import type { Ticket, TicketAttachment } from "@/types/api";

import { useAddFiles, useTicketAttachments } from "./queries";

// The same limit as the API's MAX_ATTACHMENTS.
export const MAX_FILES = 10;

/** The same checks as for documents (D19), so most mistakes are found before sending. */
export function fileProblem(file: File): string | null {
  if (!FILE_TYPES.test(file.name)) return `${file.name}: ${FILE_TYPE_ERROR}`;
  if (file.size > MAX_FILE_MB * 1024 * 1024) {
    return `${file.name}: choose a file of at most ${MAX_FILE_MB} MB`;
  }
  return null;
}

type PickerProps = {
  id: string;
  label: string;
  files: File[];
  onChange: (files: File[]) => void;
  disabled?: boolean;
};

/** Chooses files to send later with a ticket or reply. Refused files are named, not added. */
export function FilePicker({ id, label, files, onChange, disabled }: PickerProps) {
  const [problems, setProblems] = useState<string[]>([]);
  const choose = (chosen: File[]) => {
    const found = chosen.map(fileProblem).filter((problem): problem is string => !!problem);
    const fine = chosen.filter((file) => !fileProblem(file));
    const next = [...files, ...fine];
    if (next.length > MAX_FILES) found.push(`Add at most ${MAX_FILES} files`);
    setProblems(found);
    onChange(next.slice(0, MAX_FILES));
  };
  return (
    <Field data-invalid={problems.length > 0}>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <input
        id={id}
        type="file"
        multiple
        accept={ACCEPT}
        disabled={disabled}
        aria-describedby={`${id}-help ${id}-error`}
        className="text-sm file:mr-3 file:rounded-md file:border file:bg-card file:px-3 file:py-1.5 file:text-sm"
        onChange={(event) => {
          choose(Array.from(event.target.files ?? []));
          event.target.value = ""; // The same file can be chosen again after removing it.
        }}
      />
      <FieldDescription id={`${id}-help`}>
        PDF, Word (.docx), text (.txt) or Markdown (.md), up to {MAX_FILE_MB} MB each. Only the
        people on this ticket can open them.
      </FieldDescription>
      <FieldError id={`${id}-error`} errors={problems.map((message) => ({ message }))} />
      {files.length > 0 && (
        <ul aria-label="Files to send" className="space-y-1">
          {files.map((file, index) => (
            <li
              key={`${file.name}-${index}`}
              className="flex items-center gap-2 rounded-md border px-2 py-1 text-sm"
            >
              <Paperclip aria-hidden className="size-4 shrink-0 text-muted-foreground" />
              <span className="min-w-0 flex-1 truncate">{file.name}</span>
              <span className="text-xs text-muted-foreground">{formatFileSize(file.size)}</span>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="size-7"
                aria-label={`Remove ${file.name}`}
                disabled={disabled}
                onClick={() => onChange(files.filter((_, other) => other !== index))}
              >
                <X aria-hidden />
              </Button>
            </li>
          ))}
        </ul>
      )}
    </Field>
  );
}

/** Says which files were refused after the rest was sent. */
export function refusedText(refused: { name: string; message: string }[]): string {
  return refused.map(({ name, message }) => `${name} was not added: ${message}`).join(" ");
}

/** Downloaded files are checked by the API every time: only people on the ticket get them. */
export function AttachmentList({
  ticketId,
  items,
  label = "Files",
}: {
  ticketId: string;
  items: TicketAttachment[];
  label?: string;
}) {
  if (items.length === 0) return null;
  const open = (item: TicketAttachment) =>
    download(`/tickets/${ticketId}/attachments/${item.id}`).catch((error) =>
      toast.error(errorMessage(error)),
    );
  return (
    <ul aria-label={label} className="mt-2 flex flex-wrap gap-2">
      {items.map((item) => (
        <li key={item.id}>
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="h-auto max-w-full py-1"
            aria-label={`Download ${item.file_name}`}
            onClick={() => open(item)}
          >
            <FileText aria-hidden />
            <span className="truncate">{item.file_name}</span>
            <span className="text-xs text-muted-foreground">{formatFileSize(item.size)}</span>
            <Download aria-hidden />
          </Button>
        </li>
      ))}
    </ul>
  );
}

/** Files on the ticket itself, and a way to add more while that is allowed. */
export function TicketFiles({ ticket }: { ticket: Ticket }) {
  const attachments = useTicketAttachments(ticket.id);
  const add = useAddFiles(ticket.id);
  const [files, setFiles] = useState<File[]>([]);
  const canAttach = ticket.allowed_actions.includes("attach");
  const own = attachments.data?.filter((item) => !item.message_id) ?? [];
  if (!canAttach && own.length === 0) return null;
  return (
    <section aria-labelledby="files" className="space-y-2">
      <h2 id="files" className="flex items-center gap-1.5 font-semibold">
        <Paperclip aria-hidden className="size-4" /> Files
      </h2>
      {own.length === 0 ? (
        <p className="text-sm text-muted-foreground">No files yet.</p>
      ) : (
        <AttachmentList ticketId={ticket.id} items={own} label="Files on the ticket" />
      )}
      {add.data && add.data.length > 0 && (
        <p role="alert" className="text-sm text-destructive">
          {refusedText(add.data)}
        </p>
      )}
      {canAttach && (
        <form
          className="space-y-2"
          onSubmit={(event) => {
            event.preventDefault();
            if (files.length) add.mutate(files, { onSuccess: () => setFiles([]) });
          }}
        >
          <FilePicker
            id="ticket-files"
            label="Add files"
            files={files}
            onChange={setFiles}
            disabled={add.isPending}
          />
          {files.length > 0 && (
            <Button type="submit" size="sm" disabled={add.isPending}>
              {add.isPending ? "Adding…" : files.length === 1 ? "Add file" : "Add files"}
            </Button>
          )}
        </form>
      )}
    </section>
  );
}
