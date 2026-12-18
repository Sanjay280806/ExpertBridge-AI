"use client";

import { useQuery } from "@tanstack/react-query";
import type { Ref } from "react";

import { Field, FieldDescription, FieldLabel, FieldLegend, FieldSet } from "@/components/ui/field";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { api } from "@/lib/api";
import { roleNames } from "@/lib/format";
import type { Access, AccessInput, AccessOptions, AccessScope } from "@/types/api";

export const EVERYONE: AccessInput = { scope: "organisation", team_ids: [], roles: [] };

// The words fit documents and articles.
const SCOPES: { value: AccessScope; label: string; help: string }[] = [
  {
    value: "organisation",
    label: "Everyone in the organisation",
    help: "Every employee can read it and get answers from it.",
  },
  {
    value: "team",
    label: "Selected teams",
    help: "Only members of the chosen teams can read it and get answers from it. Others see no sign of it.",
  },
  {
    value: "restricted",
    label: "Restricted group",
    help: "Only the chosen teams and roles can read it and get answers from it. Others see no sign of it.",
  },
];

export function choiceOf(access: Access): AccessInput {
  return {
    scope: access.scope,
    team_ids: access.teams.map((team) => team.id),
    roles: access.roles,
  };
}

/** What is wrong with a choice, in the words the backend would use, or null. */
export function accessProblem(choice: AccessInput): string | null {
  if (choice.scope === "team" && choice.team_ids.length === 0) return "Choose at least one team.";
  if (choice.scope === "restricted" && choice.team_ids.length + choice.roles.length === 0) {
    return "Choose at least one team or role.";
  }
  return null;
}

function toggle(list: string[], item: string, on: boolean): string[] {
  return on ? [...list, item] : list.filter((value) => value !== item);
}

type Props = {
  id: string;
  value: AccessInput;
  onChange: (value: AccessInput) => void;
  problem?: string | null;
  /** The list of scopes, so that a form can move the focus to it. */
  ref?: Ref<HTMLSelectElement>;
};

type AccessFieldsProps = Props & {
  label: string;
  /** What can be chosen. Undefined until it is loaded. */
  options: AccessOptions | undefined;
  hasFailed: boolean;
  /** More help for a choice that is not for everyone. */
  note?: string;
};

/** For managers of documents. Only they may ask for these teams and roles. */
export function DocumentAccessFields(props: Props) {
  const options = useQuery({
    queryKey: ["knowledge-access-options"],
    queryFn: () => api<AccessOptions>("/knowledge/access-options"),
    staleTime: 5 * 60_000,
  });
  return (
    <AccessFields
      label="Who may get answers from it"
      options={options.data}
      hasFailed={options.isLoadingError}
      {...props}
    />
  );
}

/** Who a document or an article is for: everyone, teams, or a restricted group (D8). */
export function AccessFields({
  id,
  label,
  value,
  onChange,
  problem,
  options,
  hasFailed,
  note,
  ref,
}: AccessFieldsProps) {
  const scope = SCOPES.find((item) => item.value === value.scope) ?? SCOPES[0];
  const listState = (name: string) =>
    hasFailed ? (
      <p className="text-sm text-destructive">The {name} could not be loaded.</p>
    ) : !options ? (
      <p className="text-sm text-muted-foreground">Loading the {name}…</p>
    ) : null;

  return (
    <>
      <Field data-invalid={!!problem}>
        <FieldLabel htmlFor={`${id}-scope`}>{label}</FieldLabel>
        <NativeSelect
          ref={ref}
          id={`${id}-scope`}
          className="w-full"
          value={value.scope}
          aria-invalid={!!problem}
          aria-describedby={`${id}-scope-help ${id}-problem`}
          onChange={(event) => {
            const next = event.target.value as AccessScope;
            // "Selected teams" cannot name roles, and "Everyone" names nobody.
            onChange({
              scope: next,
              team_ids: next === "organisation" ? [] : value.team_ids,
              roles: next === "restricted" ? value.roles : [],
            });
          }}
        >
          {SCOPES.map((item) => (
            <NativeSelectOption key={item.value} value={item.value}>
              {item.label}
            </NativeSelectOption>
          ))}
        </NativeSelect>
        <FieldDescription id={`${id}-scope-help`}>
          {scope.help} {value.scope !== "organisation" && note}
        </FieldDescription>
      </Field>
      {value.scope !== "organisation" && (
        <FieldSet>
          <FieldLegend variant="label">Teams</FieldLegend>
          {listState("teams")}
          {options?.teams.length === 0 && !hasFailed && (
            <p className="text-sm text-muted-foreground">No teams have been set up yet.</p>
          )}
          {options?.teams.map((team) => (
            <label key={team.id} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                className="size-4 shrink-0 accent-primary"
                checked={value.team_ids.includes(team.id)}
                onChange={(event) =>
                  onChange({
                    ...value,
                    team_ids: toggle(value.team_ids, team.id, event.target.checked),
                  })
                }
              />
              <span>
                {team.name} <span className="text-muted-foreground">({team.department})</span>
              </span>
            </label>
          ))}
        </FieldSet>
      )}
      {value.scope === "restricted" && (
        <FieldSet>
          <FieldLegend variant="label">Roles</FieldLegend>
          {listState("roles")}
          {options?.roles.map((role) => (
            <label key={role} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                className="size-4 shrink-0 accent-primary"
                checked={value.roles.includes(role)}
                onChange={(event) =>
                  onChange({ ...value, roles: toggle(value.roles, role, event.target.checked) })
                }
              />
              {roleNames([role])}
            </label>
          ))}
        </FieldSet>
      )}
      {problem && (
        <p id={`${id}-problem`} role="alert" className="text-sm text-destructive">
          {problem}
        </p>
      )}
    </>
  );
}
