"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { keepPreviousData, useMutation, useQuery } from "@tanstack/react-query";
import { FileText, RotateCw, Search, Upload } from "lucide-react";
import Link from "next/link";
import { useDeferredValue, useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { EmptyState, ErrorState, LoadingRows, PageHeader, Pager } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { endOfDay, formatDate, formatDateTime, formatFileSize, roleNames } from "@/lib/format";
import type { AccessInput, KnowledgeSource, Page, SourceState } from "@/types/api";

import { accessProblem, DocumentAccessFields, EVERYONE } from "./access-fields";
import {
  ACCEPT,
  canApprove,
  FILE_TYPE_ERROR,
  FILE_TYPES,
  isBusy,
  MAX_FILE_MB,
  SOURCES,
  SourceBadge,
  useCategories,
  useRefreshSources,
} from "./shared";

const PER_PAGE = 20;

const STATES: { value: SourceState | ""; label: string }[] = [
  { value: "", label: "All except archived" },
  { value: "in_use", label: "Used by the AI" },
  { value: "needs_approval", label: "Needs approval" },
  { value: "rejected", label: "Rejected" },
  { value: "processing", label: "Being processed" },
  { value: "failed", label: "Failed" },
  { value: "expired", label: "Expired" },
  { value: "archived", label: "Archived" },
];

export function KnowledgeView() {
  const [offset, setOffset] = useState(0);
  const [state, setState] = useState<SourceState | "">("");
  const [categoryId, setCategoryId] = useState("");
  const [search, setSearch] = useState("");
  const query = useDeferredValue(search.trim());
  const categories = useCategories();

  const params = new URLSearchParams({ limit: String(PER_PAGE), offset: String(offset) });
  if (state) params.set("state", state);
  if (categoryId) params.set("category_id", categoryId);
  if (query) params.set("search", query);
  const filtered = Boolean(state || categoryId || query);

  const sources = useQuery({
    queryKey: [...SOURCES, params.toString()],
    queryFn: () => api<Page<KnowledgeSource>>(`/knowledge/sources?${params}`),
    placeholderData: keepPreviousData,
    // Follow documents while the worker is busy with them.
    refetchInterval: ({ state }) => (state.data?.items.some(isBusy) ? 2_000 : false),
  });

  function filter(change: () => void) {
    change();
    setOffset(0);
  }

  return (
    <>
      <PageHeader
        title="Company documents"
        description="The AI answers only from documents that are approved, current and not archived."
      />
      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-6 lg:grid-cols-[minmax(0,1fr)_19rem]">
        <section aria-label="Documents" className="max-lg:order-1">
          <div role="search" className="mb-4 flex flex-wrap gap-2">
            <div className="relative min-w-48 flex-1">
              <Search
                aria-hidden
                className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground"
              />
              <Input
                aria-label="Search by title or file name"
                placeholder="Search by title or file name"
                className="pl-8"
                value={search}
                maxLength={200}
                onChange={(event) => filter(() => setSearch(event.target.value))}
              />
            </div>
            <NativeSelect
              aria-label="Status"
              value={state}
              onChange={(event) => filter(() => setState(event.target.value as SourceState | ""))}
            >
              {STATES.map((item) => (
                <NativeSelectOption key={item.value} value={item.value}>
                  {item.label}
                </NativeSelectOption>
              ))}
            </NativeSelect>
            <NativeSelect
              aria-label="Category"
              value={categoryId}
              onChange={(event) => filter(() => setCategoryId(event.target.value))}
            >
              <NativeSelectOption value="">All categories</NativeSelectOption>
              {categories.data?.map((category) => (
                <NativeSelectOption key={category.id} value={category.id}>
                  {category.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </div>
          {sources.isPending ? (
            <LoadingRows rows={5} />
          ) : sources.isError ? (
            <ErrorState error={sources.error} onRetry={() => sources.refetch()} />
          ) : sources.data.total === 0 ? (
            filtered ? (
              <EmptyState icon={Search} title="No documents match">
                Change the search or the filters to see more documents.
              </EmptyState>
            ) : (
              <EmptyState icon={FileText} title="No documents yet">
                Upload a guide or checklist that your team already uses. After you approve it, the
                AI can answer questions about it.
              </EmptyState>
            )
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
        <UploadForm onUploaded={() => filter(() => setState(""))} />
      </div>
    </>
  );
}

function SourceRow({ source }: { source: KnowledgeSource }) {
  const refresh = useRefreshSources();
  const approve = useMutation({
    mutationFn: () => api(`/knowledge/sources/${source.id}/approve`, { method: "POST" }),
    onSuccess: () => toast.success(`The AI can now use “${source.title}”`),
    onSettled: refresh,
  });
  const reprocess = useMutation({
    mutationFn: () => api(`/knowledge/sources/${source.id}/reprocess`, { method: "POST" }),
    onSuccess: () => toast.success(`“${source.title}” is being processed again`),
    onSettled: refresh,
  });

  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
      <div className="min-w-0 flex-1 basis-64">
        <h2 className="truncate font-medium">
          <Link
            href={`/admin/knowledge/${source.id}`}
            className="underline-offset-4 hover:underline"
          >
            {source.title}
          </Link>
        </h2>
        <p className="text-xs wrap-break-word text-muted-foreground">
          {source.category?.name ?? "No category"} · version {source.version} · {source.file_name} ·{" "}
          {formatFileSize(source.file_size)} · added by {source.owner.name},{" "}
          {formatDateTime(source.uploaded_at)}
          {source.expires_at && ` · expires ${formatDate(source.expires_at)}`}
          {source.access.scope !== "organisation" &&
            ` · only ${[...source.access.teams.map((team) => team.name), ...(source.access.roles.length ? [roleNames(source.access.roles)] : [])].join(", ") || "selected people"}`}
        </p>
        {source.error_message && (
          <p className="mt-1 text-sm text-destructive">{source.error_message}</p>
        )}
      </div>
      <SourceBadge source={source} />
      {canApprove(source) && source.approval_status === "pending" && (
        <Button
          size="sm"
          aria-label={`Approve ${source.title}`}
          disabled={approve.isPending}
          onClick={() => approve.mutate()}
        >
          Approve
        </Button>
      )}
      {source.status === "failed" && (
        <Button
          size="sm"
          variant="outline"
          aria-label={`Reprocess ${source.title}`}
          disabled={reprocess.isPending}
          onClick={() => reprocess.mutate()}
        >
          <RotateCw aria-hidden /> Reprocess
        </Button>
      )}
    </li>
  );
}

const schema = z.object({
  file: z
    .custom<FileList>((value) => value instanceof FileList && value.length > 0, "Choose a file")
    .refine((files) => FILE_TYPES.test(files[0]?.name ?? ""), FILE_TYPE_ERROR)
    .refine(
      (files) => (files[0]?.size ?? 0) <= MAX_FILE_MB * 1024 * 1024,
      `Choose a file of at most ${MAX_FILE_MB} MB`,
    ),
  title: z.string().trim().max(200, "Keep the title under 200 characters"),
  description: z.string().trim().max(2000, "Keep the description under 2,000 characters"),
  category_id: z.string(),
  expires_on: z
    .string()
    .refine((day) => !day || new Date(endOfDay(day)) > new Date(), "Choose a date in the future"),
});
type Values = z.infer<typeof schema>;

const EMPTY = { title: "", description: "", category_id: "", expires_on: "" };

function UploadForm({ onUploaded }: { onUploaded: () => void }) {
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: EMPTY });
  const { errors } = form.formState;
  const categories = useCategories();
  const [access, setAccess] = useState<AccessInput>(EVERYONE);
  const [checkAccess, setCheckAccess] = useState(false);
  const problem = checkAccess ? accessProblem(access) : null;
  const upload = useMutation({
    mutationFn: ({ file, title, description, category_id, expires_on }: Values) => {
      const body = new FormData();
      body.append("access_scope", access.scope);
      access.team_ids.forEach((id) => body.append("team_ids", id));
      access.roles.forEach((role) => body.append("roles", role));
      body.append("file", file[0]);
      body.append("title", title);
      body.append("description", description);
      if (category_id) body.append("category_id", category_id);
      if (expires_on) body.append("expires_at", endOfDay(expires_on));
      return api<KnowledgeSource>("/knowledge/sources", { method: "POST", body });
    },
    meta: { showsOwnError: true },
    onSuccess: (source) => {
      form.reset(EMPTY);
      setAccess(EVERYONE);
      setCheckAccess(false);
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
      <form
        noValidate
        onSubmit={(event) => {
          setCheckAccess(true);
          return form.handleSubmit((values) => {
            if (!accessProblem(access)) upload.mutate(values);
          })(event);
        }}
      >
        <FieldGroup className="gap-4">
          {upload.error && <ErrorState error={upload.error} />}
          <Field data-invalid={!!errors.file}>
            <FieldLabel htmlFor="file">File</FieldLabel>
            <Input
              id="file"
              type="file"
              accept={ACCEPT}
              aria-invalid={!!errors.file}
              aria-describedby="file-help file-error"
              {...form.register("file")}
            />
            <FieldDescription id="file-help">
              PDF, Word (.docx), text (.txt) or Markdown (.md), up to {MAX_FILE_MB} MB. Scanned PDFs
              without selectable text cannot be read. Everyone it is shared with can read parts of
              it in AI answers, and open it.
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
          <Field>
            <FieldLabel htmlFor="category">Category (optional)</FieldLabel>
            <NativeSelect id="category" className="w-full" {...form.register("category_id")}>
              <NativeSelectOption value="">No category</NativeSelectOption>
              {categories.data?.map((category) => (
                <NativeSelectOption key={category.id} value={category.id}>
                  {category.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field data-invalid={!!errors.description}>
            <FieldLabel htmlFor="description">Description (optional)</FieldLabel>
            <Textarea
              id="description"
              rows={2}
              aria-invalid={!!errors.description}
              aria-describedby="description-error"
              {...form.register("description")}
            />
            <FieldError id="description-error" errors={[errors.description]} />
          </Field>
          <Field data-invalid={!!errors.expires_on}>
            <FieldLabel htmlFor="expires">Stop using it after (optional)</FieldLabel>
            <Input
              id="expires"
              type="date"
              aria-invalid={!!errors.expires_on}
              aria-describedby="expires-help expires-error"
              {...form.register("expires_on")}
            />
            <FieldDescription id="expires-help">
              For guidance that goes out of date, such as a yearly process.
            </FieldDescription>
            <FieldError id="expires-error" errors={[errors.expires_on]} />
          </Field>
          <DocumentAccessFields
            id="upload-access"
            value={access}
            onChange={setAccess}
            problem={problem}
          />
          <Button type="submit" disabled={upload.isPending}>
            <Upload aria-hidden /> {upload.isPending ? "Uploading…" : "Upload"}
          </Button>
        </FieldGroup>
      </form>
    </section>
  );
}
