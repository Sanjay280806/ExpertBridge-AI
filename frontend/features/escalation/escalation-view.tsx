"use client";

import { Plus, Tags } from "lucide-react";
import { type FormEvent, useId, useState } from "react";

import { EmptyState, ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { Section } from "@/features/dashboard/section";
import { usePeopleOptions } from "@/features/people-admin/queries";
import type { AdminCategory, AdminTag, EscalationSettings } from "@/types/api";

import {
  useAdminCategories,
  useAdminTags,
  useEscalationChange,
  useEscalationSettings,
} from "./queries";
import { RulesSection } from "./rules-section";
import { TicketSuggestions } from "./suggestions";

const DIALOG = "max-h-[calc(100dvh-2rem)] overflow-y-auto p-5 sm:max-w-lg";

/** Categories, tags, routing rules and escalation settings (slice 6.4). */
export function EscalationView() {
  const categories = useAdminCategories();
  const options = usePeopleOptions();
  const active = (categories.data ?? []).filter((category) => category.active);
  return (
    <>
      <PageHeader
        title="Escalation"
        description="How questions become tickets and who gets them. Changes apply to the next question and the next ticket."
      />
      <div className="space-y-10">
        <TicketSuggestions />
        <SettingsSection />
        <Categories />
        <RulesSection
          categories={active}
          mentors={options.data?.mentors ?? []}
          description="Tried in order, after the mentor the employee asked for and before matching by expertise. A rule is skipped while its mentor is away or not taking requests."
        />
        <TagsSection />
      </div>
    </>
  );
}

// --- Settings ---------------------------------------------------------------------------------

function SettingsSection() {
  const settings = useEscalationSettings();
  return (
    <Section title="Settings">
      {settings.isPending && <LoadingRows rows={2} />}
      {settings.isError && <ErrorState error={settings.error} onRetry={() => settings.refetch()} />}
      {settings.data && <SettingsForm saved={settings.data} />}
    </Section>
  );
}

function SettingsForm({ saved }: { saved: EscalationSettings }) {
  const [values, setValues] = useState(saved);
  const save = useEscalationChange<EscalationSettings>("Settings saved");
  const ids = { attempts: useId(), priority: useId(), leads: useId(), help: useId() };
  const more = useId();
  const attemptsValid =
    Number.isInteger(values.unresolved_attempts) &&
    values.unresolved_attempts >= 2 &&
    values.unresolved_attempts <= 10;
  const limit = values.mentor_ticket_limit ?? 0;
  const after = values.suggest_after_hours ?? 0;
  const inRange = (value: number, max: number) =>
    Number.isInteger(value) && value >= 0 && value <= max;
  const routingValid = inRange(limit, 100) && inRange(after, 720);
  const changed = (Object.keys(saved) as (keyof EscalationSettings)[]).some(
    (key) => saved[key] !== values[key],
  );
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate({ path: "/admin/escalation-settings", method: "PUT", body: values });
  };
  return (
    <form
      noValidate
      onSubmit={submit}
      aria-label="Escalation settings"
      className="space-y-4 rounded-xl border bg-card p-4"
    >
      {save.error ? <ErrorState error={save.error} /> : null}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field>
          <FieldLabel htmlFor={ids.attempts}>Unclear answers before suggesting a mentor</FieldLabel>
          <Input
            id={ids.attempts}
            type="number"
            min={2}
            max={10}
            aria-describedby={ids.help}
            aria-invalid={!attemptsValid}
            value={Number.isNaN(values.unresolved_attempts) ? "" : values.unresolved_attempts}
            onChange={(event) =>
              setValues({ ...values, unresolved_attempts: event.target.valueAsNumber })
            }
          />
          <FieldDescription id={ids.help}>
            From 2 to 10 questions in a row without a clear answer.
          </FieldDescription>
        </Field>
        <Field>
          <FieldLabel htmlFor={ids.priority}>Default ticket priority</FieldLabel>
          <NativeSelect
            id={ids.priority}
            value={values.default_priority}
            onChange={(event) =>
              setValues({
                ...values,
                default_priority: event.target.value as EscalationSettings["default_priority"],
              })
            }
          >
            <NativeSelectOption value="low">Low</NativeSelectOption>
            <NativeSelectOption value="normal">Normal</NativeSelectOption>
            <NativeSelectOption value="high">High</NativeSelectOption>
          </NativeSelect>
        </Field>
      </div>
      <label htmlFor={ids.leads} className="flex items-start gap-3 text-sm">
        <input
          id={ids.leads}
          type="checkbox"
          className="mt-1 size-4"
          checked={values.team_leads_manage}
          onChange={(event) => setValues({ ...values, team_leads_manage: event.target.checked })}
        />
        <span>
          <span className="font-medium">Team leads choose mentors and routing rules</span>
          <span className="block text-muted-foreground">
            A reviewer with a team can then choose mentors for its juniors and send tickets to its
            mentors. Nothing outside their team.
          </span>
        </span>
      </label>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field>
          <FieldLabel htmlFor={`${more}-limit`}>Open tickets for each mentor, at most</FieldLabel>
          <Input
            id={`${more}-limit`}
            type="number"
            min={0}
            max={100}
            aria-describedby={`${more}-limit-help`}
            aria-invalid={!inRange(limit, 100)}
            value={Number.isNaN(limit) ? "" : limit}
            onChange={(event) =>
              setValues({ ...values, mentor_ticket_limit: event.target.valueAsNumber })
            }
          />
          <FieldDescription id={`${more}-limit-help`}>
            0 means no limit. A mentor with this many gets a new one only when an employee asks for
            them by name.
          </FieldDescription>
        </Field>
        <Field>
          <FieldLabel htmlFor={`${more}-after`}>Suggest another mentor after (hours)</FieldLabel>
          <Input
            id={`${more}-after`}
            type="number"
            min={0}
            max={720}
            aria-describedby={`${more}-after-help`}
            aria-invalid={!inRange(after, 720)}
            value={Number.isNaN(after) ? "" : after}
            onChange={(event) =>
              setValues({ ...values, suggest_after_hours: event.target.valueAsNumber })
            }
          />
          <FieldDescription id={`${more}-after-help`}>
            For tickets that wait this long. 0 turns suggestions off. Nothing moves by itself.
          </FieldDescription>
        </Field>
      </div>
      <label htmlFor={`${more}-hours`} className="flex items-start gap-3 text-sm">
        <input
          id={`${more}-hours`}
          type="checkbox"
          className="mt-1 size-4"
          checked={values.respect_working_hours ?? false}
          onChange={(event) =>
            setValues({ ...values, respect_working_hours: event.target.checked })
          }
        />
        <span>
          <span className="font-medium">Mentors who are at work come first</span>
          <span className="block text-muted-foreground">
            Between mentors who fit equally well, by the regular hours in their profile. Someone
            without regular hours counts as at work.
          </span>
        </span>
      </label>
      <div className="flex justify-end">
        <Button
          type="submit"
          disabled={!changed || !attemptsValid || !routingValid || save.isPending}
        >
          {save.isPending ? "Saving…" : "Save settings"}
        </Button>
      </div>
    </form>
  );
}

// --- Categories -------------------------------------------------------------------------------

type Editing = { mode: "new" } | { mode: "edit"; item: AdminCategory } | null;

function Categories() {
  const categories = useAdminCategories();
  const [editing, setEditing] = useState<Editing>(null);
  return (
    <Section
      title="Categories"
      description="Offered on tickets and suggested by the AI. An inactive category keeps every ticket and rule that has it."
    >
      <div className="mb-3 flex justify-end">
        <Button size="sm" onClick={() => setEditing({ mode: "new" })}>
          <Plus aria-hidden /> New category
        </Button>
      </div>
      {categories.isPending && <LoadingRows rows={3} />}
      {categories.isError && (
        <ErrorState error={categories.error} onRetry={() => categories.refetch()} />
      )}
      {!!categories.data?.length && (
        <div className="overflow-x-auto rounded-xl border bg-card">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Category</TableHead>
                <TableHead>Keywords</TableHead>
                <TableHead className="text-right">Tickets</TableHead>
                <TableHead className="text-right">Rules</TableHead>
                <TableHead>
                  <span className="sr-only">Actions</span>
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {categories.data.map((category) => (
                <TableRow key={category.id}>
                  <TableCell>
                    <p className="font-medium">
                      {category.name}{" "}
                      {!category.active && <Badge variant="outline">Inactive</Badge>}
                    </p>
                    {category.description && (
                      <p className="text-sm text-muted-foreground">{category.description}</p>
                    )}
                  </TableCell>
                  <TableCell className="max-w-xs text-sm whitespace-normal">
                    {category.keywords.join(", ") || "—"}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">{category.tickets}</TableCell>
                  <TableCell className="text-right tabular-nums">{category.rules}</TableCell>
                  <TableCell className="text-right">
                    <Button
                      variant="outline"
                      size="sm"
                      aria-label={`Change the category ${category.name}`}
                      onClick={() => setEditing({ mode: "edit", item: category })}
                    >
                      Change
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
      {editing && <CategoryDialog editing={editing} onClose={() => setEditing(null)} />}
    </Section>
  );
}

function splitWords(text: string): string[] {
  return text
    .split(",")
    .map((word) => word.trim())
    .filter(Boolean);
}

function CategoryDialog({
  editing,
  onClose,
}: {
  editing: NonNullable<Editing>;
  onClose: () => void;
}) {
  const category = editing.mode === "edit" ? editing.item : null;
  const [name, setName] = useState(category?.name ?? "");
  const [description, setDescription] = useState(category?.description ?? "");
  const [keywords, setKeywords] = useState(category?.keywords.join(", ") ?? "");
  const [active, setActive] = useState(category?.active ?? true);
  const save = useEscalationChange<object>(category ? "Category saved" : "Category created");
  const ids = {
    name: useId(),
    description: useId(),
    keywords: useId(),
    help: useId(),
    active: useId(),
  };
  const words = splitWords(keywords);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const body = { name: name.trim(), description, keywords: words };
    try {
      await save.mutateAsync(
        category
          ? { path: `/admin/categories/${category.id}`, method: "PATCH", body: { ...body, active } }
          : { path: "/admin/categories", method: "POST", body },
      );
      onClose();
    } catch {
      // Shown in the form.
    }
  };
  return (
    <Dialog open onOpenChange={(next) => !next && onClose()}>
      <DialogContent className={DIALOG}>
        <DialogHeader>
          <DialogTitle className="text-lg">
            {category ? `Change ${category.name}` : "New category"}
          </DialogTitle>
          <DialogDescription>Category names are unique.</DialogDescription>
        </DialogHeader>
        <form noValidate onSubmit={submit} className="space-y-4">
          {save.error ? <ErrorState error={save.error} /> : null}
          <Field>
            <FieldLabel htmlFor={ids.name}>Name</FieldLabel>
            <Input
              id={ids.name}
              required
              maxLength={100}
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </Field>
          <Field>
            <FieldLabel htmlFor={ids.description}>Description (optional)</FieldLabel>
            <Textarea
              id={ids.description}
              rows={2}
              maxLength={1000}
              value={description}
              onChange={(event) => setDescription(event.target.value)}
            />
          </Field>
          <Field>
            <FieldLabel htmlFor={ids.keywords}>Keywords (optional)</FieldLabel>
            <Input
              id={ids.keywords}
              aria-describedby={ids.help}
              value={keywords}
              onChange={(event) => setKeywords(event.target.value)}
            />
            <FieldDescription id={ids.help}>
              Separate with commas, up to 30. A question with these words suggests this category.
            </FieldDescription>
          </Field>
          {category && (
            <label htmlFor={ids.active} className="flex items-start gap-3 text-sm">
              <input
                id={ids.active}
                type="checkbox"
                className="mt-1 size-4"
                checked={active}
                onChange={(event) => setActive(event.target.checked)}
              />
              <span>
                <span className="font-medium">Active</span>
                <span className="block text-muted-foreground">
                  An inactive category is not offered or suggested. Its {category.tickets}{" "}
                  {category.tickets === 1 ? "ticket keeps" : "tickets keep"} it.
                </span>
              </span>
            </label>
          )}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={save.isPending || !name.trim() || words.length > 30}>
              {save.isPending ? "Saving…" : category ? "Save category" : "Create category"}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

// --- Tags -------------------------------------------------------------------------------------

function TagsSection() {
  const tags = useAdminTags();
  const [editing, setEditing] = useState<AdminTag | null>(null);
  return (
    <Section
      title="Tags"
      description="Added by people on tickets and articles. Rename a tag, or merge two that mean the same."
    >
      {tags.isPending && <LoadingRows rows={3} />}
      {tags.isError && <ErrorState error={tags.error} onRetry={() => tags.refetch()} />}
      {tags.data?.length === 0 && (
        <EmptyState icon={Tags} title="No tags yet">
          Tags appear here once someone adds one to a ticket or an article.
        </EmptyState>
      )}
      {!!tags.data?.length && (
        <ul className="divide-y rounded-xl border bg-card">
          {tags.data.map((tag) => (
            <li key={tag.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
              <div className="min-w-0 flex-1">
                <p className="font-medium">{tag.name}</p>
                <p className="text-sm text-muted-foreground">
                  {tag.tickets} {tag.tickets === 1 ? "ticket" : "tickets"} · {tag.articles}{" "}
                  {tag.articles === 1 ? "article" : "articles"}
                </p>
              </div>
              <Button
                variant="outline"
                size="sm"
                aria-label={`Change the tag ${tag.name}`}
                onClick={() => setEditing(tag)}
              >
                Change
              </Button>
            </li>
          ))}
        </ul>
      )}
      {editing && (
        <TagDialog tag={editing} others={tags.data ?? []} onClose={() => setEditing(null)} />
      )}
    </Section>
  );
}

function TagDialog({
  tag,
  others,
  onClose,
}: {
  tag: AdminTag;
  others: AdminTag[];
  onClose: () => void;
}) {
  const [name, setName] = useState(tag.name);
  const [into, setInto] = useState("");
  const rename = useEscalationChange<object>("Tag renamed");
  const merge = useEscalationChange<object>("Tags merged");
  const ids = { name: useId(), into: useId() };
  const done = (promise: Promise<unknown>) => promise.then(onClose).catch(() => undefined);
  return (
    <Dialog open onOpenChange={(next) => !next && onClose()}>
      <DialogContent className={DIALOG}>
        <DialogHeader>
          <DialogTitle className="text-lg">Change the tag {tag.name}</DialogTitle>
          <DialogDescription>
            Changes every ticket, article and routing rule that has it.
          </DialogDescription>
        </DialogHeader>
        {rename.error ? <ErrorState error={rename.error} /> : null}
        {merge.error ? <ErrorState error={merge.error} /> : null}
        <form
          noValidate
          aria-label="Rename"
          className="flex items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            void done(
              rename.mutateAsync({
                path: `/admin/tags/${tag.id}`,
                method: "PATCH",
                body: { name: name.trim() },
              }),
            );
          }}
        >
          <Field className="flex-1">
            <FieldLabel htmlFor={ids.name}>New name</FieldLabel>
            <Input
              id={ids.name}
              maxLength={30}
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </Field>
          <Button type="submit" disabled={rename.isPending || !name.trim()}>
            Rename
          </Button>
        </form>
        <form
          noValidate
          aria-label="Merge"
          className="flex items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            void done(
              merge.mutateAsync({
                path: `/admin/tags/${tag.id}/merge`,
                method: "POST",
                body: { into_id: into },
              }),
            );
          }}
        >
          <Field className="flex-1">
            <FieldLabel htmlFor={ids.into}>Merge into</FieldLabel>
            <NativeSelect
              id={ids.into}
              value={into}
              onChange={(event) => setInto(event.target.value)}
            >
              <NativeSelectOption value="">Choose a tag</NativeSelectOption>
              {others
                .filter((other) => other.id !== tag.id)
                .map((other) => (
                  <NativeSelectOption key={other.id} value={other.id}>
                    {other.name}
                  </NativeSelectOption>
                ))}
            </NativeSelect>
          </Field>
          <Button type="submit" variant="outline" disabled={merge.isPending || !into}>
            Merge
          </Button>
        </form>
      </DialogContent>
    </Dialog>
  );
}
