"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useId, useState } from "react";
import { toast } from "sonner";

import { ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Section } from "@/features/dashboard/section";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { PrivacyPolicy, PrivateConversation, RetentionCounts } from "@/types/api";

const PERIODS: {
  key: keyof Omit<PrivacyPolicy, "admin_private_access">;
  label: string;
  help: string;
}[] = [
  {
    key: "conversation_days",
    label: "Conversations with the AI",
    help: "Removed when nobody used them for this long. Tickets keep their own copy.",
  },
  {
    key: "closed_ticket_days",
    label: "Finished tickets",
    help: "Their text and files are removed; the title, status and times stay for the figures.",
  },
  { key: "notification_days", label: "Notifications", help: "Removed after this long." },
  {
    key: "audit_days",
    label: "Audit log",
    help: "At least 90 days, so the record of a change cannot vanish with it.",
  },
];

function describeCounts(counts: RetentionCounts): string {
  return [
    `${counts.conversations} conversations`,
    `${counts.tickets} tickets`,
    `${counts.notifications} notifications`,
    `${counts.audit_entries} audit entries`,
  ].join(", ");
}

/** Retention periods and the access policy for private content (slice 6.7). */
export function PrivacyView() {
  const policy = useQuery({
    queryKey: ["privacy", "policy"],
    queryFn: () => api<PrivacyPolicy>("/admin/privacy"),
  });
  return (
    <>
      <PageHeader
        title="Privacy"
        description="How long records are kept, and whether administrators may read private conversations. Conversations are never used to train AI models."
      />
      {policy.isPending && <LoadingRows rows={4} />}
      {policy.isError && <ErrorState error={policy.error} onRetry={() => policy.refetch()} />}
      {policy.data && (
        <div className="space-y-10">
          <PolicyForm saved={policy.data} />
          <Retention />
          {policy.data.admin_private_access && <OpenConversation />}
        </div>
      )}
    </>
  );
}

function PolicyForm({ saved }: { saved: PrivacyPolicy }) {
  const queryClient = useQueryClient();
  const [values, setValues] = useState(saved);
  const save = useMutation({
    mutationFn: (body: PrivacyPolicy) =>
      api<PrivacyPolicy>("/admin/privacy", { method: "PUT", body }),
    meta: { showsOwnError: true },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["privacy"] });
      toast.success("Privacy settings saved");
    },
  });
  const ids = { access: useId(), period: useId() };
  const changed = (Object.keys(saved) as (keyof PrivacyPolicy)[]).some(
    (key) => saved[key] !== values[key],
  );
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(values);
  };
  return (
    <Section
      title="Retention"
      description="0 keeps records for ever, which is the default. The job runs once a day."
    >
      <form
        noValidate
        onSubmit={submit}
        aria-label="Privacy settings"
        className="space-y-4 rounded-xl border bg-card p-4"
      >
        {save.error ? <ErrorState error={save.error} /> : null}
        <div className="grid gap-4 sm:grid-cols-2">
          {PERIODS.map(({ key, label, help }) => (
            <Field key={key}>
              <FieldLabel htmlFor={`${ids.period}-${key}`}>{label} (days)</FieldLabel>
              <Input
                id={`${ids.period}-${key}`}
                type="number"
                min={0}
                max={3650}
                aria-describedby={`${ids.period}-${key}-help`}
                value={Number.isNaN(values[key]) ? "" : values[key]}
                onChange={(event) => setValues({ ...values, [key]: event.target.valueAsNumber })}
              />
              <FieldDescription id={`${ids.period}-${key}-help`}>{help}</FieldDescription>
            </Field>
          ))}
        </div>
        <label htmlFor={ids.access} className="flex items-start gap-3 text-sm">
          <input
            id={ids.access}
            type="checkbox"
            className="mt-1 size-4"
            checked={values.admin_private_access}
            onChange={(event) =>
              setValues({ ...values, admin_private_access: event.target.checked })
            }
          />
          <span>
            <span className="font-medium">Administrators may read private conversations</span>
            <span className="block text-muted-foreground">
              Off by default. When on, an administrator can read (never change) a conversation by
              its ID, and every opening is recorded in the audit log.
            </span>
          </span>
        </label>
        <div className="flex justify-end">
          <Button type="submit" disabled={!changed || save.isPending}>
            {save.isPending ? "Saving…" : "Save privacy settings"}
          </Button>
        </div>
      </form>
    </Section>
  );
}

function Retention() {
  const queryClient = useQueryClient();
  const preview = useQuery({
    queryKey: ["privacy", "preview"],
    queryFn: () => api<RetentionCounts>("/admin/privacy/retention-preview"),
  });
  const run = useMutation({
    mutationFn: () => api<RetentionCounts>("/admin/privacy/retention-run", { method: "POST" }),
    meta: { showsOwnError: true },
    onSuccess: async (counts) => {
      await queryClient.invalidateQueries({ queryKey: ["privacy"] });
      toast.success(`Removed or anonymised: ${describeCounts(counts)}`);
    },
  });
  const nothing =
    preview.data &&
    preview.data.conversations +
      preview.data.tickets +
      preview.data.notifications +
      preview.data.audit_entries ===
      0;
  return (
    <Section title="Next run" description="What the job would remove or anonymise now.">
      {run.error ? <ErrorState error={run.error} /> : null}
      {preview.isPending && <LoadingRows rows={1} />}
      {preview.isError && <ErrorState error={preview.error} onRetry={() => preview.refetch()} />}
      {preview.data && (
        <div className="flex flex-wrap items-center gap-3 rounded-xl border bg-card p-4">
          <p className="flex-1 text-sm">
            {nothing ? "Nothing is past its period." : describeCounts(preview.data)}
          </p>
          <Button
            variant="outline"
            disabled={!!nothing || run.isPending}
            onClick={() => run.mutate()}
          >
            {run.isPending ? "Running…" : "Run now"}
          </Button>
        </div>
      )}
    </Section>
  );
}

function OpenConversation() {
  const [id, setId] = useState("");
  const [opened, setOpened] = useState<PrivateConversation | null>(null);
  const open = useMutation({
    mutationFn: (conversationId: string) =>
      api<PrivateConversation>(`/admin/conversations/${conversationId}`),
    meta: { showsOwnError: true },
    onSuccess: setOpened,
  });
  const inputId = useId();
  return (
    <Section
      title="Read a conversation"
      description="Allowed by the policy above. This opening is recorded in the audit log."
    >
      <form
        aria-label="Read a conversation"
        className="flex items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          if (id.trim()) open.mutate(id.trim());
        }}
      >
        <Field className="flex-1">
          <FieldLabel htmlFor={inputId}>Conversation ID</FieldLabel>
          <Input id={inputId} value={id} onChange={(event) => setId(event.target.value)} />
        </Field>
        <Button type="submit" disabled={!id.trim() || open.isPending}>
          Open
        </Button>
      </form>
      {open.error ? <ErrorState error={open.error} /> : null}
      {opened && (
        <article aria-label={opened.title} className="mt-4 space-y-3 rounded-xl border bg-card p-4">
          <h3 className="font-semibold">
            {opened.title} · {opened.owner.name}
          </h3>
          {opened.messages.map((message, index) => (
            <div key={index} className="text-sm">
              <p className="text-xs text-muted-foreground">
                {message.sender_type === "user" ? opened.owner.name : "AI"} ·{" "}
                {formatDateTime(message.created_at)}
              </p>
              <p className="whitespace-pre-line">{message.content}</p>
            </div>
          ))}
        </article>
      )}
    </Section>
  );
}
