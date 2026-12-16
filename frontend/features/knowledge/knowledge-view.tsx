"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CircleCheck,
  CircleX,
  FileText,
  Hourglass,
  LoaderCircle,
  type LucideIcon,
  ShieldQuestion,
  Upload,
} from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { EmptyState, ErrorState, LoadingRows, PageHeader, Pager } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { formatDateTime, formatFileSize } from "@/lib/format";
import type { KnowledgeSource, Page } from "@/types/api";

const PER_PAGE = 20;
const SOURCES = ["knowledge-sources"];
// The largest value that the API allows for MAX_UPLOAD_SIZE_MB.
const MAX_FILE_MB = 20;

function useRefreshSources() {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: SOURCES }),
      queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
    ]);
}

export function KnowledgeView() {
  const [offset, setOffset] = useState(0);
  const sources = useQuery({
    queryKey: [...SOURCES, offset],
    queryFn: () =>
      api<Page<KnowledgeSource>>(`/knowledge/sources?limit=${PER_PAGE}&offset=${offset}`),
    placeholderData: keepPreviousData,
    // Follow documents while the worker is busy with them.
    refetchInterval: ({ state }) =>
      state.data?.items.some(({ status }) => status === "pending" || status === "processing")
        ? 2_000
        : false,
  });

  return (
    <>
      <PageHeader
        title="Company documents"
        description="The AI answers only from documents that are approved here."
      />
      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-6 lg:grid-cols-[minmax(0,1fr)_19rem]">
        <section aria-label="Documents" className="max-lg:order-1">
          {sources.isPending ? (
            <LoadingRows rows={5} />
          ) : sources.isError ? (
            <ErrorState error={sources.error} onRetry={() => sources.refetch()} />
          ) : sources.data.total === 0 ? (
            <EmptyState icon={FileText} title="No documents yet">
              Upload a guide or checklist that your team already uses. After you approve it, the AI
              can answer questions about it.
            </EmptyState>
          ) : (
            <>
              <ul className="divide-y rounded-xl border bg-card">
                {sources.data.items.map((source) => (
                  <SourceRow key={source.id} source={source} />
                ))}
              </ul>
              <Pager
                offset={offset}
                limit={PER_PAGE}
                total={sources.data.total}
                onChange={setOffset}
              />
            </>
          )}
        </section>
        <UploadForm onUploaded={() => setOffset(0)} />
      </div>
    </>
  );
}

type State = { label: string; icon: LucideIcon; className: string; spin?: boolean };

function describe({ status, approval_status }: KnowledgeSource): State {
  if (status === "failed") {
    return { label: "Failed", icon: CircleX, className: "bg-destructive/10 text-destructive" };
  }
  if (status === "pending") {
    return { label: "Waiting to be processed", icon: Hourglass, className: "bg-secondary" };
  }
  if (status === "processing") {
    return {
      label: "Processing",
      icon: LoaderCircle,
      className: "bg-ai-soft text-ai",
      spin: true,
    };
  }
  if (status === "indexed" && approval_status === "approved") {
    return {
      label: "Used by the AI",
      icon: CircleCheck,
      className: "bg-success-soft text-success",
    };
  }
  return {
    label: "Indexed, needs approval",
    icon: ShieldQuestion,
    className: "bg-warning-soft text-warning",
  };
}

function SourceRow({ source }: { source: KnowledgeSource }) {
  const approve = useMutation({
    mutationFn: () => api(`/knowledge/sources/${source.id}/approve`, { method: "POST" }),
    onSuccess: () => toast.success(`The AI can now use “${source.title}”`),
    onSettled: useRefreshSources(),
  });
  const { label, icon: Icon, className, spin } = describe(source);
  const canApprove = source.status === "indexed" && source.approval_status === "pending";

  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
      <div className="min-w-0 flex-1 basis-64">
        <h2 className="truncate font-medium">{source.title}</h2>
        <p className="text-xs wrap-break-word text-muted-foreground">
          {source.file_name} · {formatFileSize(source.file_size)} · added by {source.owner.name},{" "}
          {formatDateTime(source.uploaded_at)}
        </p>
        {source.error_message && (
          <p className="mt-1 text-sm text-destructive">{source.error_message}</p>
        )}
      </div>
      <Badge className={className} variant="secondary">
        <Icon aria-hidden className={spin ? "animate-spin" : undefined} /> {label}
      </Badge>
      {canApprove && (
        <Button
          size="sm"
          aria-label={`Approve ${source.title}`}
          disabled={approve.isPending}
          onClick={() => approve.mutate()}
        >
          Approve
        </Button>
      )}
    </li>
  );
}

const schema = z.object({
  file: z
    .custom<FileList>((value) => value instanceof FileList && value.length > 0, "Choose a file")
    .refine(
      (files) => /\.(txt|md)$/i.test(files[0]?.name ?? ""),
      "Choose a text file (.txt) or a Markdown file (.md)",
    )
    .refine(
      (files) => (files[0]?.size ?? 0) <= MAX_FILE_MB * 1024 * 1024,
      `Choose a file of at most ${MAX_FILE_MB} MB`,
    ),
  title: z.string().trim().max(200, "Keep the title under 200 characters"),
});
type Values = z.infer<typeof schema>;

function UploadForm({ onUploaded }: { onUploaded: () => void }) {
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { title: "" } });
  const { errors } = form.formState;
  const upload = useMutation({
    mutationFn: ({ file, title }: Values) => {
      const body = new FormData();
      body.append("file", file[0]);
      body.append("title", title);
      return api<KnowledgeSource>("/knowledge/sources", { method: "POST", body });
    },
    meta: { showsOwnError: true },
    onSuccess: (source) => {
      form.reset();
      onUploaded();
      toast.success(`“${source.title}” was uploaded`);
    },
    onSettled: useRefreshSources(),
  });

  return (
    <section aria-labelledby="upload" className="rounded-xl border bg-card p-4">
      <h2 id="upload" className="mb-3 font-semibold">
        Add a document
      </h2>
      <form noValidate onSubmit={form.handleSubmit((values) => upload.mutate(values))}>
        <FieldGroup className="gap-4">
          {upload.error && <ErrorState error={upload.error} />}
          <Field data-invalid={!!errors.file}>
            <FieldLabel htmlFor="file">File</FieldLabel>
            <Input
              id="file"
              type="file"
              accept=".txt,.md"
              aria-invalid={!!errors.file}
              aria-describedby="file-help file-error"
              {...form.register("file")}
            />
            <FieldDescription id="file-help">
              Text (.txt) or Markdown (.md), up to {MAX_FILE_MB} MB. Every employee will be able to
              read parts of it in AI answers.
            </FieldDescription>
            <FieldError id="file-error" errors={[errors.file]} />
          </Field>
          <Field data-invalid={!!errors.title}>
            <FieldLabel htmlFor="title">Title (optional)</FieldLabel>
            <Input
              id="title"
              placeholder="The file name is used if empty"
              aria-invalid={!!errors.title}
              aria-describedby="title-error"
              {...form.register("title")}
            />
            <FieldError id="title-error" errors={[errors.title]} />
          </Field>
          <Button type="submit" disabled={upload.isPending}>
            <Upload aria-hidden /> {upload.isPending ? "Uploading…" : "Upload"}
          </Button>
        </FieldGroup>
      </form>
    </section>
  );
}
