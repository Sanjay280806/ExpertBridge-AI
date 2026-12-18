"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Archive, ArrowLeft, Check, FilePlus2, RotateCw, ThumbsDown } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { dayOf, endOfDay, formatDateTime, formatFileSize } from "@/lib/format";
import type { AccessInput, KnowledgeSource } from "@/types/api";

import { accessProblem, choiceOf, DocumentAccessFields } from "./access-fields";
import {
  ACCEPT,
  canApprove,
  FILE_TYPE_ERROR,
  FILE_TYPES,
  isBusy,
  MAX_FILE_MB,
  SOURCE,
  SourceBadge,
  useCategories,
  useRefreshSources,
} from "./shared";

export function SourceDetailView({ sourceId }: { sourceId: string }) {
  const source = useQuery({
    queryKey: [...SOURCE, sourceId],
    queryFn: () => api<KnowledgeSource>(`/knowledge/sources/${sourceId}`),
    refetchInterval: ({ state }) => (state.data && isBusy(state.data) ? 2_000 : false),
  });
  const versions = useQuery({
    queryKey: [...SOURCE, sourceId, "versions"],
    queryFn: () => api<KnowledgeSource[]>(`/knowledge/sources/${sourceId}/versions`),
  });

  const back = (
    <Button asChild variant="outline">
      <Link href="/admin/knowledge">
        <ArrowLeft aria-hidden /> All documents
      </Link>
    </Button>
  );

  if (source.isPending) {
    return (
      <>
        <PageHeader title="Document" action={back} />
        <LoadingRows rows={4} />
      </>
    );
  }
  if (source.isError) {
    return (
      <>
        <PageHeader title="Document" action={back} />
        <ErrorState error={source.error} onRetry={() => source.refetch()} />
      </>
    );
  }

  const document = source.data;
  const archived = document.status === "archived";
  return (
    <>
      <PageHeader
        title={document.title}
        description={`Version ${document.version} · ${document.file_name} · ${formatFileSize(document.file_size)} · added by ${document.owner.name}, ${formatDateTime(document.uploaded_at)}`}
        action={back}
      />
      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="space-y-6">
          <Status source={document} />
          <section aria-labelledby="details" className="rounded-xl border bg-card p-4">
            <h2 id="details" className="mb-3 font-semibold">
              Details
            </h2>
            <DetailsForm key={document.id} source={document} disabled={archived} />
          </section>
          <section aria-labelledby="access" className="rounded-xl border bg-card p-4">
            <h2 id="access" className="mb-3 font-semibold">
              Access
            </h2>
            <AccessForm key={document.id} source={document} disabled={archived} />
          </section>
        </div>
        <div className="space-y-6">
          {!archived && <Actions source={document} />}
          <section aria-labelledby="versions" className="rounded-xl border bg-card p-4">
            <h2 id="versions" className="mb-3 font-semibold">
              Version history
            </h2>
            {versions.isPending ? (
              <LoadingRows rows={2} />
            ) : versions.isError ? (
              <ErrorState error={versions.error} onRetry={() => versions.refetch()} />
            ) : (
              <ol className="space-y-3">
                {versions.data.map((version) => (
                  <li key={version.id} className="text-sm">
                    <Link
                      href={`/admin/knowledge/${version.id}`}
                      aria-current={version.id === document.id ? "page" : undefined}
                      className="font-medium underline-offset-4 hover:underline aria-[current=page]:no-underline"
                    >
                      Version {version.version}: {version.title}
                    </Link>
                    <p className="mb-1 text-xs text-muted-foreground">
                      {version.file_name} · {formatDateTime(version.uploaded_at)}
                    </p>
                    <SourceBadge source={version} />
                  </li>
                ))}
              </ol>
            )}
          </section>
        </div>
      </div>
    </>
  );
}

function Status({ source }: { source: KnowledgeSource }) {
  return (
    <section aria-label="Status" className="space-y-2 rounded-xl border bg-card p-4">
      <SourceBadge source={source} />
      {source.error_message && <p className="text-sm text-destructive">{source.error_message}</p>}
      {source.approval_status === "rejected" && source.review_note && (
        <p className="text-sm">
          <span className="font-medium">Reason for rejection:</span> {source.review_note}
        </p>
      )}
      {source.replaces_source_id && source.approval_status === "pending" && (
        <p className="text-sm text-muted-foreground">
          This is a new version. The previous version is used until this one is approved.
        </p>
      )}
      {source.is_expired && (
        <p className="text-sm text-muted-foreground">
          The expiry date has passed, so the AI no longer uses it. Set a later date to use it again.
        </p>
      )}
      {source.archived_at && (
        <p className="text-sm text-muted-foreground">
          Archived {formatDateTime(source.archived_at)}. The AI no longer uses it.
        </p>
      )}
    </section>
  );
}

const details = z.object({
  title: z.string().trim().min(1, "Enter a title").max(200, "Keep the title under 200 characters"),
  description: z.string().trim().max(2000, "Keep the description under 2,000 characters"),
  category_id: z.string(),
  expires_on: z.string(),
});
type Details = z.infer<typeof details>;

function DetailsForm({ source, disabled }: { source: KnowledgeSource; disabled: boolean }) {
  const categories = useCategories();
  const values: Details = {
    title: source.title,
    description: source.description,
    category_id: source.category?.id ?? "",
    expires_on: source.expires_at ? dayOf(source.expires_at) : "",
  };
  const form = useForm<Details>({ resolver: zodResolver(details), values });
  const { errors, isDirty } = form.formState;
  const save = useMutation({
    mutationFn: ({ title, description, category_id, expires_on }: Details) =>
      api<KnowledgeSource>(`/knowledge/sources/${source.id}`, {
        method: "PATCH",
        body: {
          title,
          description,
          category_id: category_id || null,
          // Unchanged dates are not sent, so a date that has passed can stay as it is.
          ...(expires_on !== values.expires_on && {
            expires_at: expires_on ? endOfDay(expires_on) : null,
          }),
        },
      }),
    meta: { showsOwnError: true },
    onSuccess: () => toast.success("The details were saved"),
    onSettled: useRefreshSources(),
  });

  return (
    <form noValidate onSubmit={form.handleSubmit((data) => save.mutate(data))}>
      <fieldset disabled={disabled || save.isPending}>
        <FieldGroup className="gap-4">
          {save.error && <ErrorState error={save.error} />}
          <Field data-invalid={!!errors.title}>
            <FieldLabel htmlFor="detail-title">Title</FieldLabel>
            <Input
              id="detail-title"
              aria-invalid={!!errors.title}
              aria-describedby="detail-title-error"
              {...form.register("title")}
            />
            <FieldError id="detail-title-error" errors={[errors.title]} />
          </Field>
          <Field data-invalid={!!errors.description}>
            <FieldLabel htmlFor="detail-description">Description</FieldLabel>
            <Textarea
              id="detail-description"
              rows={3}
              aria-invalid={!!errors.description}
              aria-describedby="detail-description-error"
              {...form.register("description")}
            />
            <FieldError id="detail-description-error" errors={[errors.description]} />
          </Field>
          <Field>
            <FieldLabel htmlFor="detail-category">Category</FieldLabel>
            <NativeSelect id="detail-category" className="w-full" {...form.register("category_id")}>
              <NativeSelectOption value="">No category</NativeSelectOption>
              {categories.data?.map((category) => (
                <NativeSelectOption key={category.id} value={category.id}>
                  {category.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field>
            <FieldLabel htmlFor="detail-expires">Stop using it after</FieldLabel>
            <Input
              id="detail-expires"
              type="date"
              aria-describedby="detail-expires-help"
              {...form.register("expires_on")}
            />
            <FieldDescription id="detail-expires-help">
              Leave empty to use it until it is archived.
            </FieldDescription>
          </Field>
          {!disabled && (
            <Button type="submit" className="w-fit" disabled={!isDirty}>
              {save.isPending ? "Saving…" : "Save details"}
            </Button>
          )}
        </FieldGroup>
      </fieldset>
    </form>
  );
}

function Actions({ source }: { source: KnowledgeSource }) {
  const refresh = useRefreshSources();
  const approve = useMutation({
    mutationFn: () => api(`/knowledge/sources/${source.id}/approve`, { method: "POST" }),
    onSuccess: () => toast.success(`The AI can now use “${source.title}”`),
    onSettled: refresh,
  });
  const reprocess = useMutation({
    mutationFn: () => api(`/knowledge/sources/${source.id}/reprocess`, { method: "POST" }),
    onSuccess: () => toast.success("The document is being processed again"),
    onSettled: refresh,
  });

  return (
    <section aria-labelledby="actions" className="rounded-xl border bg-card p-4">
      <h2 id="actions" className="mb-3 font-semibold">
        Actions
      </h2>
      <div className="flex flex-wrap gap-2">
        {canApprove(source) && (
          <Button disabled={approve.isPending} onClick={() => approve.mutate()}>
            <Check aria-hidden /> Approve
          </Button>
        )}
        {source.approval_status !== "rejected" && <RejectDialog source={source} />}
        {source.status === "failed" && (
          <Button
            variant="outline"
            disabled={reprocess.isPending}
            onClick={() => reprocess.mutate()}
          >
            <RotateCw aria-hidden /> Reprocess
          </Button>
        )}
        {!isBusy(source) && <ArchiveDialog source={source} />}
      </div>
      <NewVersionForm source={source} />
    </section>
  );
}

const rejection = z.object({
  reason: z
    .string()
    .trim()
    .min(1, "Say why, so that the uploader can fix it")
    .max(1000, "Keep the reason under 1,000 characters"),
});

function RejectDialog({ source }: { source: KnowledgeSource }) {
  const [open, setOpen] = useState(false);
  const form = useForm<z.infer<typeof rejection>>({
    resolver: zodResolver(rejection),
    defaultValues: { reason: "" },
  });
  const reject = useMutation({
    mutationFn: ({ reason }: z.infer<typeof rejection>) =>
      api(`/knowledge/sources/${source.id}/reject`, { method: "POST", body: { reason } }),
    meta: { showsOwnError: true },
    onSuccess: () => {
      setOpen(false);
      form.reset();
      toast.success("The document was rejected");
    },
    onSettled: useRefreshSources(),
  });
  const used = source.approval_status === "approved";

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="outline">
          <ThumbsDown aria-hidden /> {used ? "Withdraw approval" : "Reject"}
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{used ? "Withdraw approval" : "Reject this document"}</DialogTitle>
          <DialogDescription>
            The AI stops using it from the next question. It can be approved again later.
          </DialogDescription>
        </DialogHeader>
        <form noValidate onSubmit={form.handleSubmit((values) => reject.mutate(values))}>
          <FieldGroup className="gap-4">
            {reject.error && <ErrorState error={reject.error} />}
            <Field data-invalid={!!form.formState.errors.reason}>
              <FieldLabel htmlFor="reason">Reason</FieldLabel>
              <Textarea
                id="reason"
                rows={3}
                aria-invalid={!!form.formState.errors.reason}
                aria-describedby="reason-error"
                {...form.register("reason")}
              />
              <FieldError id="reason-error" errors={[form.formState.errors.reason]} />
            </Field>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" variant="destructive" disabled={reject.isPending}>
                {used ? "Withdraw approval" : "Reject"}
              </Button>
            </DialogFooter>
          </FieldGroup>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function ArchiveDialog({ source }: { source: KnowledgeSource }) {
  const [open, setOpen] = useState(false);
  const archive = useMutation({
    mutationFn: () => api(`/knowledge/sources/${source.id}`, { method: "DELETE" }),
    meta: { showsOwnError: true },
    onSuccess: () => {
      setOpen(false);
      toast.success("The document was archived");
    },
    onSettled: useRefreshSources(),
  });

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="outline">
          <Archive aria-hidden /> Archive
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Archive “{source.title}”?</DialogTitle>
          <DialogDescription>
            The AI stops using it from the next question. The file and its history are kept, but it
            cannot be used again. To change it instead, upload a new version.
          </DialogDescription>
        </DialogHeader>
        {archive.error && <ErrorState error={archive.error} />}
        <DialogFooter>
          <Button variant="outline" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button
            variant="destructive"
            disabled={archive.isPending}
            onClick={() => archive.mutate()}
          >
            Archive
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

const newVersion = z.object({
  file: z
    .custom<FileList>((value) => value instanceof FileList && value.length > 0, "Choose a file")
    .refine((files) => FILE_TYPES.test(files[0]?.name ?? ""), FILE_TYPE_ERROR)
    .refine(
      (files) => (files[0]?.size ?? 0) <= MAX_FILE_MB * 1024 * 1024,
      `Choose a file of at most ${MAX_FILE_MB} MB`,
    ),
});

function NewVersionForm({ source }: { source: KnowledgeSource }) {
  const router = useRouter();
  const form = useForm<z.infer<typeof newVersion>>({ resolver: zodResolver(newVersion) });
  const { errors } = form.formState;
  const replace = useMutation({
    mutationFn: ({ file }: z.infer<typeof newVersion>) => {
      const body = new FormData();
      body.append("file", file[0]);
      return api<KnowledgeSource>(`/knowledge/sources/${source.id}/replace`, {
        method: "POST",
        body,
      });
    },
    meta: { showsOwnError: true },
    onSuccess: (created) => {
      toast.success(`Version ${created.version} was uploaded`);
      router.push(`/admin/knowledge/${created.id}`);
    },
    onSettled: useRefreshSources(),
  });

  return (
    <form
      noValidate
      className="mt-4 border-t pt-4"
      onSubmit={form.handleSubmit((values) => replace.mutate(values))}
    >
      <FieldGroup className="gap-3">
        {replace.error && <ErrorState error={replace.error} />}
        <Field data-invalid={!!errors.file}>
          <FieldLabel htmlFor="new-version">New version</FieldLabel>
          <Input
            id="new-version"
            type="file"
            accept={ACCEPT}
            aria-invalid={!!errors.file}
            aria-describedby="new-version-help new-version-error"
            {...form.register("file")}
          />
          <FieldDescription id="new-version-help">
            This version stays in use until the new one is processed and approved.
          </FieldDescription>
          <FieldError id="new-version-error" errors={[errors.file]} />
        </Field>
        <Button type="submit" variant="outline" className="w-fit" disabled={replace.isPending}>
          <FilePlus2 aria-hidden /> {replace.isPending ? "Uploading…" : "Upload new version"}
        </Button>
      </FieldGroup>
    </form>
  );
}

function AccessForm({ source, disabled }: { source: KnowledgeSource; disabled: boolean }) {
  const saved = choiceOf(source.access);
  const [choice, setChoice] = useState<AccessInput>(saved);
  const [checked, setChecked] = useState(false);
  const save = useMutation({
    mutationFn: (value: AccessInput) =>
      api<KnowledgeSource>(`/knowledge/sources/${source.id}/access`, {
        method: "PUT",
        body: value,
      }),
    meta: { showsOwnError: true },
    onSuccess: (updated) => {
      setChoice(choiceOf(updated.access));
      setChecked(false);
      toast.success("Access was saved. It applies from the next question.");
    },
    onSettled: useRefreshSources(),
  });
  const changed = JSON.stringify(choice) !== JSON.stringify(saved);

  return (
    <form
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        setChecked(true);
        if (!accessProblem(choice)) save.mutate(choice);
      }}
    >
      <fieldset disabled={disabled || save.isPending}>
        <FieldGroup className="gap-4">
          {save.error && <ErrorState error={save.error} />}
          <DocumentAccessFields
            id="detail-access"
            value={choice}
            onChange={setChoice}
            problem={checked ? accessProblem(choice) : null}
          />
          {source.access.people > 0 && (
            <p className="text-sm text-muted-foreground">
              Also shared with {source.access.people} single{" "}
              {source.access.people === 1 ? "person" : "people"}. Saving here removes that.
            </p>
          )}
          {!disabled && (
            <Button type="submit" className="w-fit" disabled={!changed}>
              {save.isPending ? "Saving…" : "Save access"}
            </Button>
          )}
        </FieldGroup>
      </fieldset>
    </form>
  );
}
