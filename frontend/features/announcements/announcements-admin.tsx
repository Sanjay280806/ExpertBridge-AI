"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Megaphone } from "lucide-react";
import { type FormEvent, useId, useState } from "react";
import { toast } from "sonner";

import { EmptyState, ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Section } from "@/features/dashboard/section";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { AdminAnnouncement } from "@/types/api";

const STATUS: Record<AdminAnnouncement["status"], string> = {
  scheduled: "Scheduled",
  showing: "Showing",
  ended: "Ended",
  withdrawn: "Withdrawn",
};

/** A `datetime-local` value as an ISO time with its offset, or null when empty. */
function toIso(local: string): string | null {
  return local ? new Date(local).toISOString() : null;
}

function useAnnouncementChange(done: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ path, body }: { path: string; body?: unknown }) =>
      api<AdminAnnouncement>(path, { method: "POST", body }),
    meta: { showsOwnError: true },
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["announcements"] }),
        queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
      ]);
      toast.success(done);
    },
  });
}

/** Announcements (slice 6.5): shown on every home page and sent once as a notification. */
export function AnnouncementsAdmin() {
  const list = useQuery({
    queryKey: ["announcements", "admin"],
    queryFn: () => api<AdminAnnouncement[]>("/admin/announcements"),
  });
  const withdraw = useAnnouncementChange("Announcement withdrawn");
  return (
    <>
      <PageHeader
        title="Announcements"
        description="News for everyone. It shows at the top of every home page from its start until its end, and everyone gets a notification when it starts."
      />
      <div className="space-y-10">
        <NewAnnouncement />
        <Section title="All announcements">
          {withdraw.error ? <ErrorState error={withdraw.error} /> : null}
          {list.isPending && <LoadingRows rows={3} />}
          {list.isError && <ErrorState error={list.error} onRetry={() => list.refetch()} />}
          {list.data?.length === 0 && (
            <EmptyState icon={Megaphone} title="No announcements yet">
              The first one appears here and on every home page.
            </EmptyState>
          )}
          {!!list.data?.length && (
            <ul className="divide-y rounded-xl border bg-card">
              {list.data.map((item) => (
                <li key={item.id} className="flex flex-wrap items-start gap-3 px-4 py-3">
                  <div className="min-w-0 flex-1">
                    <p className="font-medium">
                      {item.title} <Badge variant="outline">{STATUS[item.status]}</Badge>
                    </p>
                    <p className="mt-1 text-sm whitespace-pre-line">{item.body}</p>
                    <p className="mt-1 text-xs text-muted-foreground">
                      From {formatDateTime(item.starts_at)}
                      {item.ends_at ? ` until ${formatDateTime(item.ends_at)}` : ", no end"}
                      {item.author ? ` · ${item.author.name}` : ""}
                    </p>
                  </div>
                  {(item.status === "scheduled" || item.status === "showing") && (
                    <Button
                      variant="outline"
                      size="sm"
                      aria-label={`Withdraw ${item.title}`}
                      disabled={withdraw.isPending}
                      onClick={() =>
                        withdraw.mutate({ path: `/admin/announcements/${item.id}/withdraw` })
                      }
                    >
                      Withdraw
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Section>
      </div>
    </>
  );
}

function NewAnnouncement() {
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [starts, setStarts] = useState("");
  const [ends, setEnds] = useState("");
  const create = useAnnouncementChange("Announcement published");
  const ids = { title: useId(), body: useId(), starts: useId(), ends: useId(), help: useId() };
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await create.mutateAsync({
        path: "/admin/announcements",
        body: {
          title: title.trim(),
          body: body.trim(),
          starts_at: toIso(starts),
          ends_at: toIso(ends),
        },
      });
      setTitle("");
      setBody("");
      setStarts("");
      setEnds("");
    } catch {
      // Shown in the form.
    }
  };
  return (
    <Section title="New announcement">
      <form
        noValidate
        onSubmit={submit}
        aria-label="New announcement"
        className="space-y-4 rounded-xl border bg-card p-4"
      >
        {create.error ? <ErrorState error={create.error} /> : null}
        <Field>
          <FieldLabel htmlFor={ids.title}>Title</FieldLabel>
          <Input
            id={ids.title}
            maxLength={200}
            value={title}
            onChange={(event) => setTitle(event.target.value)}
          />
        </Field>
        <Field>
          <FieldLabel htmlFor={ids.body}>Text</FieldLabel>
          <Textarea
            id={ids.body}
            rows={3}
            maxLength={5000}
            value={body}
            onChange={(event) => setBody(event.target.value)}
          />
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field>
            <FieldLabel htmlFor={ids.starts}>Start (optional)</FieldLabel>
            <Input
              id={ids.starts}
              type="datetime-local"
              aria-describedby={ids.help}
              value={starts}
              onChange={(event) => setStarts(event.target.value)}
            />
          </Field>
          <Field>
            <FieldLabel htmlFor={ids.ends}>End (optional)</FieldLabel>
            <Input
              id={ids.ends}
              type="datetime-local"
              value={ends}
              onChange={(event) => setEnds(event.target.value)}
            />
          </Field>
        </div>
        <FieldDescription id={ids.help}>
          Without a start it shows now. Without an end it shows until you withdraw it.
        </FieldDescription>
        <div className="flex justify-end">
          <Button type="submit" disabled={create.isPending || !title.trim() || !body.trim()}>
            {create.isPending ? "Publishing…" : "Publish"}
          </Button>
        </div>
      </form>
    </Section>
  );
}
