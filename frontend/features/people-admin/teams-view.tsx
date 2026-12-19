"use client";

import { Building2, Plus, UsersRound } from "lucide-react";
import { type FormEvent, useId, useState } from "react";

import { EmptyState, ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Field, FieldLabel } from "@/components/ui/field";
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
import type { AdminDepartment, AdminTeam } from "@/types/api";

import { useDepartments, useSaveOrg, useTeams } from "./queries";

const DIALOG = "max-h-[calc(100dvh-2rem)] overflow-y-auto p-5 sm:max-w-lg";

/** Departments and teams (slice 6.3). People are placed in teams on the People page. */
export function TeamsView() {
  return (
    <>
      <PageHeader
        title="Teams"
        description="Departments and their teams. Documents and articles can be shared with a team, and members get them at once, also in AI answers. Renaming keeps every share."
      />
      <div className="space-y-10">
        <Teams />
        <Departments />
      </div>
    </>
  );
}

type Editing<T> = { mode: "new" } | { mode: "edit"; item: T } | null;

function Teams() {
  const teams = useTeams();
  const departments = useDepartments();
  const [editing, setEditing] = useState<Editing<AdminTeam>>(null);
  return (
    <Section
      title="Teams"
      description="Move a team to another department and its members move with it."
    >
      <div className="mb-3 flex justify-end">
        <Button
          size="sm"
          disabled={!departments.data?.length}
          onClick={() => setEditing({ mode: "new" })}
        >
          <Plus aria-hidden /> New team
        </Button>
      </div>
      {teams.isPending && <LoadingRows rows={3} />}
      {teams.isError && <ErrorState error={teams.error} onRetry={() => teams.refetch()} />}
      {teams.data?.length === 0 && (
        <EmptyState icon={UsersRound} title="No teams yet">
          Create a department first, then a team in it.
        </EmptyState>
      )}
      {!!teams.data?.length && (
        <div className="overflow-x-auto rounded-xl border bg-card">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Team</TableHead>
                <TableHead>Department</TableHead>
                <TableHead className="text-right">Active members</TableHead>
                <TableHead>
                  <span className="sr-only">Actions</span>
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {teams.data.map((team) => (
                <TableRow key={team.id}>
                  <TableCell>
                    <p className="font-medium">{team.name}</p>
                    {team.description && (
                      <p className="text-sm text-muted-foreground">{team.description}</p>
                    )}
                  </TableCell>
                  <TableCell>{team.department.name}</TableCell>
                  <TableCell className="text-right tabular-nums">{team.members}</TableCell>
                  <TableCell className="text-right">
                    <Button
                      variant="outline"
                      size="sm"
                      aria-label={`Change the team ${team.name}`}
                      onClick={() => setEditing({ mode: "edit", item: team })}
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
      {editing && (
        <TeamDialog
          editing={editing}
          departments={departments.data ?? []}
          onClose={() => setEditing(null)}
        />
      )}
    </Section>
  );
}

function TeamDialog({
  editing,
  departments,
  onClose,
}: {
  editing: NonNullable<Editing<AdminTeam>>;
  departments: AdminDepartment[];
  onClose: () => void;
}) {
  const team = editing.mode === "edit" ? editing.item : null;
  const [name, setName] = useState(team?.name ?? "");
  const [description, setDescription] = useState(team?.description ?? "");
  const [department, setDepartment] = useState(team?.department.id ?? departments[0]?.id ?? "");
  const save = useSaveOrg<object>(
    team ? `/admin/teams/${team.id}` : "/admin/teams",
    team ? "PATCH" : "POST",
    team ? "Team saved" : "Team created",
  );
  const ids = { name: useId(), department: useId(), description: useId() };
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await save.mutateAsync({ name: name.trim(), department_id: department, description });
      onClose();
    } catch {
      // Shown in the form.
    }
  };
  return (
    <Dialog open onOpenChange={(next) => !next && onClose()}>
      <DialogContent className={DIALOG}>
        <DialogHeader>
          <DialogTitle className="text-lg">{team ? `Change ${team.name}` : "New team"}</DialogTitle>
          <DialogDescription>Team names are unique within a department.</DialogDescription>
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
            <FieldLabel htmlFor={ids.department}>Department</FieldLabel>
            <NativeSelect
              id={ids.department}
              value={department}
              onChange={(event) => setDepartment(event.target.value)}
            >
              {departments.map((item) => (
                <NativeSelectOption key={item.id} value={item.id}>
                  {item.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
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
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={save.isPending || !name.trim() || !department}>
              {save.isPending ? "Saving…" : team ? "Save team" : "Create team"}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function Departments() {
  const departments = useDepartments();
  const [editing, setEditing] = useState<Editing<AdminDepartment>>(null);
  return (
    <Section title="Departments">
      <div className="mb-3 flex justify-end">
        <Button size="sm" variant="outline" onClick={() => setEditing({ mode: "new" })}>
          <Plus aria-hidden /> New department
        </Button>
      </div>
      {departments.isPending && <LoadingRows rows={2} />}
      {departments.isError && (
        <ErrorState error={departments.error} onRetry={() => departments.refetch()} />
      )}
      {departments.data?.length === 0 && (
        <EmptyState icon={Building2} title="No departments yet">
          Create one to start adding teams.
        </EmptyState>
      )}
      {!!departments.data?.length && (
        <ul className="divide-y rounded-xl border bg-card">
          {departments.data.map((department) => (
            <li key={department.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
              <div className="min-w-0 flex-1">
                <p className="font-medium">{department.name}</p>
                <p className="text-sm text-muted-foreground">
                  {department.teams} {department.teams === 1 ? "team" : "teams"} ·{" "}
                  {department.people} active {department.people === 1 ? "person" : "people"}
                </p>
              </div>
              <Button
                variant="outline"
                size="sm"
                aria-label={`Change the department ${department.name}`}
                onClick={() => setEditing({ mode: "edit", item: department })}
              >
                Change
              </Button>
            </li>
          ))}
        </ul>
      )}
      {editing && <DepartmentDialog editing={editing} onClose={() => setEditing(null)} />}
    </Section>
  );
}

function DepartmentDialog({
  editing,
  onClose,
}: {
  editing: NonNullable<Editing<AdminDepartment>>;
  onClose: () => void;
}) {
  const department = editing.mode === "edit" ? editing.item : null;
  const [name, setName] = useState(department?.name ?? "");
  const [description, setDescription] = useState(department?.description ?? "");
  const save = useSaveOrg<object>(
    department ? `/admin/departments/${department.id}` : "/admin/departments",
    department ? "PATCH" : "POST",
    department ? "Department saved" : "Department created",
  );
  const ids = { name: useId(), description: useId() };
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await save.mutateAsync({ name: name.trim(), description });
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
            {department ? `Change ${department.name}` : "New department"}
          </DialogTitle>
          <DialogDescription>Department names are unique.</DialogDescription>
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
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={save.isPending || !name.trim()}>
              {save.isPending ? "Saving…" : department ? "Save department" : "Create department"}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
