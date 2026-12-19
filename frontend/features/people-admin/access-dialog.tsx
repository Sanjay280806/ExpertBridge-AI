"use client";

import { type ReactNode, useId, useState } from "react";

import { ErrorState } from "@/components/states";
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
import { roleNames } from "@/lib/format";
import type { AdminUser, RoleName } from "@/types/api";

import {
  usePeopleOptions,
  useSetExpertise,
  useSetMentor,
  useSetRoles,
  useSetTeam,
} from "./queries";

const DIALOG = "max-h-[calc(100dvh-2rem)] overflow-y-auto p-5 sm:max-w-lg";
const ROLES: RoleName[] = ["junior", "mentor", "reviewer", "admin"];

/** Roles, team, mentor and expertise of one person (slice 6.3). Each part is saved on its own. */
export function AccessDialog({
  person,
  open,
  onOpenChange,
}: {
  person: AdminUser;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className={DIALOG}>
        <DialogHeader>
          <DialogTitle className="text-lg">Roles and team of {person.name}</DialogTitle>
          <DialogDescription>
            Changes apply at their next request, without signing in again, and are recorded in the
            audit log.
          </DialogDescription>
        </DialogHeader>
        {open && <Parts person={person} />}
      </DialogContent>
    </Dialog>
  );
}

function Parts({ person }: { person: AdminUser }) {
  return (
    <div className="space-y-6">
      <Roles person={person} />
      <TeamPart person={person} />
      {person.roles.includes("junior") && <MentorPart person={person} />}
      {person.roles.includes("mentor") && <ExpertisePart person={person} />}
    </div>
  );
}

function Part({
  title,
  error,
  pending,
  onSave,
  children,
}: {
  title: string;
  error: unknown;
  pending: boolean;
  onSave: () => void;
  children: ReactNode;
}) {
  return (
    <section aria-label={title} className="space-y-3 rounded-xl border p-4">
      <h3 className="font-medium">{title}</h3>
      {error ? <ErrorState error={error} /> : null}
      {children}
      <div className="flex justify-end">
        <Button size="sm" variant="outline" disabled={pending} onClick={onSave}>
          {pending ? "Saving…" : `Save ${title.toLowerCase()}`}
        </Button>
      </div>
    </section>
  );
}

function Roles({ person }: { person: AdminUser }) {
  const [roles, setRoles] = useState<string[]>(person.roles);
  const save = useSetRoles(person.id);
  const options = usePeopleOptions();
  const description = (role: RoleName) =>
    options.data?.roles.find((item) => item.name === role)?.description;
  return (
    <Part
      title="Roles"
      error={save.error}
      pending={save.isPending}
      onSave={() => save.mutate({ roles })}
    >
      <fieldset className="space-y-2">
        <legend className="sr-only">Roles</legend>
        {ROLES.map((role) => (
          <label key={role} className="flex items-start gap-2 text-sm">
            <input
              type="checkbox"
              className="mt-0.5 size-4 accent-primary"
              checked={roles.includes(role)}
              onChange={(event) =>
                setRoles((current) =>
                  event.target.checked
                    ? [...current, role]
                    : current.filter((item) => item !== role),
                )
              }
            />
            <span>
              <span className="font-medium">{roleNames([role])}</span>
              {description(role) && (
                <span className="block text-muted-foreground">{description(role)}</span>
              )}
            </span>
          </label>
        ))}
      </fieldset>
      {roles.length === 0 && <p className="text-sm text-destructive">Choose at least one role.</p>}
    </Part>
  );
}

function TeamPart({ person }: { person: AdminUser }) {
  const options = usePeopleOptions();
  const [team, setTeam] = useState(person.team?.id ?? "");
  const [department, setDepartment] = useState(person.team ? "" : (person.department?.id ?? ""));
  const save = useSetTeam(person.id);
  const ids = { team: useId(), department: useId() };
  return (
    <Part
      title="Team"
      error={save.error}
      pending={save.isPending}
      onSave={() =>
        save.mutate({ team_id: team || null, department_id: team ? null : department || null })
      }
    >
      <Field>
        <FieldLabel htmlFor={ids.team}>Team</FieldLabel>
        <NativeSelect id={ids.team} value={team} onChange={(event) => setTeam(event.target.value)}>
          <NativeSelectOption value="">No team</NativeSelectOption>
          {options.data?.teams.map((item) => (
            <NativeSelectOption key={item.id} value={item.id}>
              {item.name} ({item.department})
            </NativeSelectOption>
          ))}
        </NativeSelect>
        <FieldDescription>
          Team documents and articles, also for the AI, follow the team at once.
        </FieldDescription>
      </Field>
      {!team && (
        <Field>
          <FieldLabel htmlFor={ids.department}>Department</FieldLabel>
          <NativeSelect
            id={ids.department}
            value={department}
            onChange={(event) => setDepartment(event.target.value)}
          >
            <NativeSelectOption value="">No department</NativeSelectOption>
            {options.data?.departments.map((item) => (
              <NativeSelectOption key={item.id} value={item.id}>
                {item.name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
      )}
    </Part>
  );
}

function MentorPart({ person }: { person: AdminUser }) {
  const options = usePeopleOptions();
  const [mentor, setMentor] = useState(person.mentor?.id ?? "");
  const save = useSetMentor(person.id);
  const id = useId();
  const choices = (options.data?.mentors ?? []).filter((item) => item.id !== person.id);
  return (
    <Part
      title="Mentor"
      error={save.error}
      pending={save.isPending}
      onSave={() => save.mutate({ mentor_user_id: mentor || null })}
    >
      <Field>
        <FieldLabel htmlFor={id}>Mentor</FieldLabel>
        <NativeSelect id={id} value={mentor} onChange={(event) => setMentor(event.target.value)}>
          <NativeSelectOption value="">No mentor</NativeSelectOption>
          {choices.map((item) => (
            <NativeSelectOption key={item.id} value={item.id}>
              {item.name}
              {item.job_title ? ` (${item.job_title})` : ""}
            </NativeSelectOption>
          ))}
        </NativeSelect>
        <FieldDescription>
          Both are notified. Progress shared with an earlier mentor stops being shared.
        </FieldDescription>
      </Field>
    </Part>
  );
}

function ExpertisePart({ person }: { person: AdminUser }) {
  const [text, setText] = useState(person.expertise_tags.join(", "));
  const save = useSetExpertise(person.id);
  const id = useId();
  const tags = text
    .split(",")
    .map((tag) => tag.trim())
    .filter(Boolean);
  return (
    <Part
      title="Expertise"
      error={save.error}
      pending={save.isPending}
      onSave={() => save.mutate({ expertise_tags: tags })}
    >
      <Field>
        <FieldLabel htmlFor={id}>Expertise tags</FieldLabel>
        <Input
          id={id}
          value={text}
          maxLength={1000}
          onChange={(event) => setText(event.target.value)}
        />
        <FieldDescription>
          Separate tags with commas, such as “Databases and SQL, PostgreSQL”. Shown on Find a mentor
          and used to route tickets.
        </FieldDescription>
      </Field>
    </Part>
  );
}
