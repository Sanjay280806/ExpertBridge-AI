"use client";

import { ArrowDown, ArrowUp, Plus, X } from "lucide-react";
import { type FormEvent, useId, useState } from "react";

import { ErrorState, LoadingRows } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { Section } from "@/features/dashboard/section";
import type { ManagedModule, ManagedPath, ModuleStatus } from "@/types/api";

import {
  moved,
  useManagedModules,
  useManagedPaths,
  useSavePath,
  useSetPrerequisites,
} from "./queries";

const STATUS_NAME: Record<ModuleStatus, string> = {
  draft: "Draft",
  published: "Published",
  archived: "Archived",
};

/** Paths through several modules (slice 7.5). */
export function PathsAdmin() {
  const paths = useManagedPaths();
  const [editing, setEditing] = useState<string | null>(null);
  return (
    <Section
      title="Learning paths"
      description="Modules in the order you recommend. Learners see published paths and can still start any module."
    >
      {paths.isPending && <LoadingRows rows={2} />}
      {paths.isError && <ErrorState error={paths.error} onRetry={() => paths.refetch()} />}
      <div className="space-y-4">
        {!!paths.data?.length && (
          <ul className="divide-y rounded-xl border bg-card">
            {paths.data.map((path) =>
              editing === path.id ? (
                <li key={path.id} className="p-4">
                  <PathForm path={path} onClose={() => setEditing(null)} />
                </li>
              ) : (
                <PathRow key={path.id} path={path} onEdit={() => setEditing(path.id)} />
              ),
            )}
          </ul>
        )}
        {editing === "new" ? (
          <div className="rounded-xl border bg-card p-4">
            <PathForm onClose={() => setEditing(null)} />
          </div>
        ) : (
          <Button variant="outline" onClick={() => setEditing("new")}>
            <Plus aria-hidden /> New path
          </Button>
        )}
      </div>
    </Section>
  );
}

function PathRow({ path, onEdit }: { path: ManagedPath; onEdit: () => void }) {
  const save = useSavePath();
  const next: ModuleStatus = path.status === "published" ? "archived" : "published";
  return (
    <li className="px-4 py-3">
      <div className="flex flex-wrap items-center gap-3">
        <div className="min-w-0 flex-1">
          <p className="font-medium">
            {path.title}{" "}
            <Badge variant={path.status === "published" ? "default" : "secondary"}>
              {STATUS_NAME[path.status]}
            </Badge>
          </p>
          <p className="text-sm text-muted-foreground">
            {path.steps.map((step) => step.title).join(" → ") || "No modules yet"}
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={onEdit} aria-label={`Change ${path.title}`}>
          Change
        </Button>
        <Button
          variant={next === "published" ? "default" : "outline"}
          size="sm"
          disabled={save.isPending}
          onClick={() => save.mutate({ id: path.id, fields: { status: next } })}
          aria-label={`${next === "published" ? "Publish" : "Archive"} ${path.title}`}
        >
          {next === "published" ? "Publish" : "Archive"}
        </Button>
      </div>
      {save.error && (
        <div className="mt-2">
          <ErrorState error={save.error} />
        </div>
      )}
    </li>
  );
}

function PathForm({ path, onClose }: { path?: ManagedPath; onClose: () => void }) {
  const id = useId();
  const save = useSavePath();
  const modules = useManagedModules();
  const [title, setTitle] = useState(path?.title ?? "");
  const [description, setDescription] = useState(path?.description ?? "");
  const [ids, setIds] = useState(path?.steps.map((step) => step.id) ?? []);
  const titles = new Map((modules.data ?? []).map((module) => [module.id, module.title]));
  const rest = (modules.data ?? []).filter(
    (module) => !ids.includes(module.id) && module.status !== "archived",
  );

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!title.trim()) return;
    save.mutate(
      {
        id: path?.id,
        fields: { title: title.trim(), description: description.trim(), module_ids: ids },
      },
      { onSuccess: onClose },
    );
  }

  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      {save.error && <ErrorState error={save.error} />}
      <Field>
        <FieldLabel htmlFor={`${id}-title`}>Title</FieldLabel>
        <Input
          id={`${id}-title`}
          value={title}
          maxLength={200}
          onChange={(event) => setTitle(event.target.value)}
        />
      </Field>
      <Field>
        <FieldLabel htmlFor={`${id}-description`}>Description (optional)</FieldLabel>
        <Textarea
          id={`${id}-description`}
          rows={2}
          value={description}
          maxLength={2000}
          onChange={(event) => setDescription(event.target.value)}
        />
      </Field>
      <div className="space-y-2">
        <p className="text-sm font-medium">Modules in order</p>
        <ol className="space-y-1">
          {ids.map((moduleId, index) => {
            const name = titles.get(moduleId) ?? "Module";
            return (
              <li key={moduleId} className="flex items-center gap-1 text-sm">
                <span className="min-w-0 flex-1">
                  {index + 1}. {name}
                </span>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  disabled={index === 0}
                  aria-label={`Move “${name}” up`}
                  onClick={() => setIds(moved(ids, index, -1))}
                >
                  <ArrowUp aria-hidden />
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  disabled={index === ids.length - 1}
                  aria-label={`Move “${name}” down`}
                  onClick={() => setIds(moved(ids, index, 1))}
                >
                  <ArrowDown aria-hidden />
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label={`Remove “${name}”`}
                  onClick={() => setIds(ids.filter((item) => item !== moduleId))}
                >
                  <X aria-hidden />
                </Button>
              </li>
            );
          })}
        </ol>
        <NativeSelect
          aria-label="Add a module"
          value=""
          onChange={(event) => event.target.value && setIds([...ids, event.target.value])}
        >
          <NativeSelectOption value="">Add a module…</NativeSelectOption>
          {rest.map((module) => (
            <NativeSelectOption key={module.id} value={module.id}>
              {module.title}
              {module.status === "draft" ? " (draft)" : ""}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      </div>
      <div className="flex gap-2">
        <Button type="submit" disabled={save.isPending || !title.trim()}>
          {save.isPending ? "Saving…" : path ? "Save path" : "Create draft"}
        </Button>
        <Button type="button" variant="ghost" onClick={onClose}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

/** On the editor of one module: what to complete before it. Saved with each tick. */
export function Prerequisites({ module }: { module: ManagedModule }) {
  const modules = useManagedModules();
  const save = useSetPrerequisites(module.id);
  const chosen = (module.prerequisites ?? []).map((item) => item.id);
  const others = (modules.data ?? []).filter(
    (item) => item.id !== module.id && (item.status !== "archived" || chosen.includes(item.id)),
  );
  return (
    <Section
      title="Builds on"
      description="Modules to complete first. Learners get this as advice, and recommendations start with them. It never locks this module."
    >
      {modules.isPending && <LoadingRows rows={2} />}
      {modules.isError && <ErrorState error={modules.error} onRetry={() => modules.refetch()} />}
      {save.error && <ErrorState error={save.error} />}
      {modules.data && others.length === 0 && (
        <p className="text-sm text-muted-foreground">There are no other modules yet.</p>
      )}
      {others.length > 0 && (
        <ul className="mt-2 space-y-2 rounded-xl border bg-card p-4">
          {others.map((item) => (
            <li key={item.id}>
              <label className="flex w-fit items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  className="size-4 accent-primary"
                  checked={chosen.includes(item.id)}
                  disabled={save.isPending}
                  onChange={(event) =>
                    save.mutate(
                      event.target.checked
                        ? [...chosen, item.id]
                        : chosen.filter((other) => other !== item.id),
                    )
                  }
                />
                {item.title}
              </label>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}
