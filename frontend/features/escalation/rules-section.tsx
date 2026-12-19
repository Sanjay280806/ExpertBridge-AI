"use client";

import { ArrowDown, ArrowUp, Plus, Waypoints } from "lucide-react";
import { type FormEvent, useId, useState } from "react";

import { EmptyState, ErrorState, LoadingRows } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Section } from "@/features/dashboard/section";
import type { Category, Person, RoutingRule } from "@/types/api";

import { useEscalationChange, useRoutingRules } from "./queries";

/** What a rule matches, in words. */
export function ruleMatch(rule: RoutingRule): string {
  const parts = [
    rule.category ? `Category ${rule.category.name}` : null,
    rule.tag ? `tag ${rule.tag}` : null,
  ];
  return parts.filter(Boolean).join(" and ");
}

/**
 * Routing rules, tried in order after the employee's own choice of mentor and before the
 * built-in expertise rules. Administrators see every rule; a team lead those for their team.
 */
export function RulesSection({
  categories,
  mentors,
  description,
}: {
  categories: Category[];
  mentors: Person[];
  description: string;
}) {
  const rules = useRoutingRules();
  const change = useEscalationChange<object>("Routing rules saved");
  const [adding, setAdding] = useState(false);
  const list = rules.data ?? [];

  /** Renumbers the rules 1, 2, 3… in the new order, changing only those that move. */
  const move = async (index: number, by: -1 | 1) => {
    const order = [...list];
    const [rule] = order.splice(index, 1);
    if (!rule) return;
    order.splice(index + by, 0, rule);
    try {
      for (const [at, item] of order.entries()) {
        if (item.position !== at + 1) {
          await change.mutateAsync({
            path: `/routing-rules/${item.id}`,
            method: "PATCH",
            body: { position: at + 1 },
          });
        }
      }
    } catch {
      // Shown above the list.
    }
  };

  return (
    <Section title="Routing rules" description={description}>
      <div className="mb-3 flex justify-end">
        <Button size="sm" onClick={() => setAdding(true)} disabled={adding || !mentors.length}>
          <Plus aria-hidden /> New rule
        </Button>
      </div>
      {adding && (
        <NewRule categories={categories} mentors={mentors} onClose={() => setAdding(false)} />
      )}
      {change.error ? <ErrorState error={change.error} /> : null}
      {rules.isPending && <LoadingRows rows={2} />}
      {rules.isError && <ErrorState error={rules.error} onRetry={() => rules.refetch()} />}
      {rules.data?.length === 0 && (
        <EmptyState icon={Waypoints} title="No routing rules">
          Tickets go to the mentor the employee asked for, then to the mentor whose expertise
          matches best.
        </EmptyState>
      )}
      {!!list.length && (
        <ol className="divide-y rounded-xl border bg-card" aria-label="Routing rules in order">
          {list.map((rule, index) => (
            <li key={rule.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
              <span className="w-6 text-sm text-muted-foreground tabular-nums">{index + 1}.</span>
              <div className="min-w-0 flex-1">
                <p className="font-medium">
                  {ruleMatch(rule)} → {rule.mentor.name}
                </p>
                <div className="mt-1 flex flex-wrap gap-2">
                  {!rule.active && <Badge variant="outline">Off</Badge>}
                  {rule.category && !rule.category.active && (
                    <Badge variant="outline">Category inactive</Badge>
                  )}
                </div>
              </div>
              <div className="flex flex-wrap gap-1">
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Move up: ${ruleMatch(rule)}`}
                  disabled={index === 0 || change.isPending}
                  onClick={() => move(index, -1)}
                >
                  <ArrowUp aria-hidden />
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Move down: ${ruleMatch(rule)}`}
                  disabled={index === list.length - 1 || change.isPending}
                  onClick={() => move(index, 1)}
                >
                  <ArrowDown aria-hidden />
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  aria-label={`${rule.active ? "Switch off" : "Switch on"}: ${ruleMatch(rule)}`}
                  disabled={change.isPending}
                  onClick={() =>
                    change.mutate({
                      path: `/routing-rules/${rule.id}`,
                      method: "PATCH",
                      body: { active: !rule.active },
                    })
                  }
                >
                  {rule.active ? "Switch off" : "Switch on"}
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  aria-label={`Delete: ${ruleMatch(rule)}`}
                  disabled={change.isPending}
                  onClick={() =>
                    change.mutate({ path: `/routing-rules/${rule.id}`, method: "DELETE" })
                  }
                >
                  Delete
                </Button>
              </div>
            </li>
          ))}
        </ol>
      )}
    </Section>
  );
}

function NewRule({
  categories,
  mentors,
  onClose,
}: {
  categories: Category[];
  mentors: Person[];
  onClose: () => void;
}) {
  const [category, setCategory] = useState("");
  const [tag, setTag] = useState("");
  const [mentor, setMentor] = useState(mentors[0]?.id ?? "");
  const create = useEscalationChange<object>("Routing rule added");
  const ids = { category: useId(), tag: useId(), mentor: useId(), help: useId() };
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await create.mutateAsync({
        path: "/routing-rules",
        method: "POST",
        body: {
          category_id: category || null,
          tag: tag.trim() || null,
          mentor_user_id: mentor,
        },
      });
      onClose();
    } catch {
      // Shown in the form.
    }
  };
  return (
    <form
      noValidate
      onSubmit={submit}
      aria-label="New routing rule"
      className="mb-4 space-y-4 rounded-xl border bg-card p-4"
    >
      {create.error ? <ErrorState error={create.error} /> : null}
      <div className="grid gap-4 sm:grid-cols-3">
        <Field>
          <FieldLabel htmlFor={ids.category}>Category</FieldLabel>
          <NativeSelect
            id={ids.category}
            value={category}
            onChange={(event) => setCategory(event.target.value)}
          >
            <NativeSelectOption value="">Any category</NativeSelectOption>
            {categories.map((item) => (
              <NativeSelectOption key={item.id} value={item.id}>
                {item.name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <Field>
          <FieldLabel htmlFor={ids.tag}>Tag (optional)</FieldLabel>
          <Input
            id={ids.tag}
            maxLength={30}
            value={tag}
            aria-describedby={ids.help}
            onChange={(event) => setTag(event.target.value)}
          />
        </Field>
        <Field>
          <FieldLabel htmlFor={ids.mentor}>Send to</FieldLabel>
          <NativeSelect
            id={ids.mentor}
            value={mentor}
            onChange={(event) => setMentor(event.target.value)}
          >
            {mentors.map((item) => (
              <NativeSelectOption key={item.id} value={item.id}>
                {item.name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
      </div>
      <FieldDescription id={ids.help}>
        Choose a category, a tag, or both. With both, a ticket must have both. If the mentor is away
        or not taking requests, the next rule is tried.
      </FieldDescription>
      <div className="flex justify-end gap-2">
        <Button type="button" variant="ghost" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" disabled={create.isPending || (!category && !tag.trim()) || !mentor}>
          {create.isPending ? "Adding…" : "Add rule"}
        </Button>
      </div>
    </form>
  );
}
