"use client";

import { useQuery } from "@tanstack/react-query";

import { Field, FieldDescription, FieldLabel, FieldLegend, FieldSet } from "@/components/ui/field";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { api } from "@/lib/api";
import { roleNames } from "@/lib/format";
import type { Access, AccessOptions, AccessScope } from "@/types/api";

export type AccessChoice = { scope: AccessScope; team_ids: string[]; roles: string[] };

export const EVERYONE: AccessChoice = { scope: "organisation", team_ids: [], roles: [] };

const SCOPES: { value: AccessScope; label: string; help: string }[] = [
  {
    value: "organisation",
    label: "Everyone in the organisation",
    help: "Every employee can get answers from it.",
  },
  {
    value: "team",
    label: "Selected teams",
    help: "Only members of the chosen teams get answers from it. Others see no sign of it.",
  },
  {
    value: "restricted",
    label: "Restricted group",
    help: "Only the chosen teams and roles get answers from it. Others see no sign of it.",
  },
];

export function choiceOf(access: Access): AccessChoice {
  return {
    scope: access.scope,
    team_ids: access.teams.map((team) => team.id),
    roles: access.roles,
  };
}

/** What is wrong with a choice, in the words the backend would use, or null. */
export function accessProblem(choice: AccessChoice): string | null {
  if (choice.scope === "team" && choice.team_ids.length === 0) return "Choose at least one team.";
  if (choice.scope === "restricted" && choice.team_ids.length + choice.roles.length === 0) {
    return "Choose at least one team or role.";
  }
  return null;
}

function toggle(list: string[], item: string, on: boolean): string[] {
  return on ? [...list, item] : list.filter((value) => value !== item);
}

export function AccessFields({
  id,
  value,
  onChange,
  problem,
}: {
  id: string;
  value: AccessChoice;
  onChange: (value: AccessChoice) => void;
  problem?: string | null;
}) {
  const options = useQuery({
    queryKey: ["knowledge-access-options"],
    queryFn: () => api<AccessOptions>("/knowledge/access-options"),
    staleTime: 5 * 60_000,
  });
  const scope = SCOPES.find((item) => item.value === value.scope) ?? SCOPES[0];

  return (
    <>
      <Field data-invalid={!!problem}>
        <FieldLabel htmlFor={`${id}-scope`}>Who may get answers from it</FieldLabel>
        <NativeSelect
          id={`${id}-scope`}
          className="w-full"
          value={value.scope}
          aria-describedby={`${id}-scope-help`}
          onChange={(event) => {
            const next = event.target.value as AccessScope;
            // Team documents cannot name roles, and organisation documents name nobody.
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
        <FieldDescription id={`${id}-scope-help`}>{scope.help}</FieldDescription>
      </Field>
      {value.scope !== "organisation" && (
        <FieldSet>
          <FieldLegend variant="label">Teams</FieldLegend>
          {options.isError && (
            <p className="text-sm text-destructive">The teams could not be loaded.</p>
          )}
          {options.data?.teams.length === 0 && (
            <p className="text-sm text-muted-foreground">No teams have been set up yet.</p>
          )}
          {options.data?.teams.map((team) => (
            <label key={team.id} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                className="size-4 accent-primary"
                checked={value.team_ids.includes(team.id)}
                onChange={(event) =>
                  onChange({
                    ...value,
                    team_ids: toggle(value.team_ids, team.id, event.target.checked),
                  })
                }
              />
              {team.name} <span className="text-muted-foreground">({team.department})</span>
            </label>
          ))}
        </FieldSet>
      )}
      {value.scope === "restricted" && (
        <FieldSet>
          <FieldLegend variant="label">Roles</FieldLegend>
          {options.data?.roles.map((role) => (
            <label key={role} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                className="size-4 accent-primary"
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
        <p role="alert" className="text-sm text-destructive">
          {problem}
        </p>
      )}
    </>
  );
}
