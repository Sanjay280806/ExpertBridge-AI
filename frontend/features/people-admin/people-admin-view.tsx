"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Copy, MailPlus, Search, UserRound } from "lucide-react";
import { type ReactNode, useId, useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { EmptyState, ErrorState, LoadingRows, PageHeader, Pager } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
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
import { useCurrentUser } from "@/features/auth/session";
import { Section } from "@/features/dashboard/section";
import { formatDate, formatDateTime, roleNames } from "@/lib/format";
import type { AdminUser, CreatedInvitation, Invitation, RoleName } from "@/types/api";

import { AccessDialog } from "./access-dialog";
import {
  PAGE_SIZE,
  type PeopleFilters,
  useInvitations,
  useInvite,
  useIssueResetLink,
  usePeople,
  usePeopleOptions,
  useRegistration,
  useRevokeInvitation,
  useSetActive,
  useSetRegistration,
  useUpdatePerson,
} from "./queries";

const DIALOG = "max-h-[calc(100dvh-2rem)] overflow-y-auto p-5 sm:max-w-lg";
const ROLES: RoleName[] = ["junior", "mentor", "reviewer", "admin"];

/** Everyone in the organisation, open invitations and self-registration (slice 6.1). */
export function PeopleAdminView() {
  const [inviting, setInviting] = useState(false);
  return (
    <>
      <PageHeader
        title="People"
        description="Invite people, keep their details up to date, and deactivate accounts that should no longer sign in. Conversations, tickets and learning progress are never shown here."
        action={
          <Button onClick={() => setInviting(true)}>
            <MailPlus aria-hidden /> Invite someone
          </Button>
        }
      />
      <div className="space-y-10">
        <PeopleList />
        <OpenInvitations />
        <RegistrationSetting />
      </div>
      <InviteDialog open={inviting} onOpenChange={setInviting} />
    </>
  );
}

// --- The list ---------------------------------------------------------------------------------

const NO_FILTERS: PeopleFilters = { q: "", role: "", team: "", status: "", offset: 0 };

function PeopleList() {
  const [filters, setFilters] = useState(NO_FILTERS);
  const people = usePeople(filters);
  const options = usePeopleOptions();
  const ids = { q: useId(), role: useId(), team: useId(), status: useId() };
  const change = (next: Partial<PeopleFilters>) =>
    setFilters((current) => ({ ...current, offset: 0, ...next }));
  const filtered = JSON.stringify({ ...filters, offset: 0 }) !== JSON.stringify(NO_FILTERS);

  return (
    <Section title="Everyone" description="Search by name or email, or narrow the list.">
      <div role="search" className="mb-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-[2fr_1fr_1fr_1fr]">
        <Field>
          <FieldLabel htmlFor={ids.q}>Search</FieldLabel>
          <div className="relative">
            <Search
              aria-hidden
              className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground"
            />
            <Input
              id={ids.q}
              type="search"
              className="pl-8"
              value={filters.q}
              maxLength={200}
              onChange={(event) => change({ q: event.target.value })}
            />
          </div>
        </Field>
        <Field>
          <FieldLabel htmlFor={ids.role}>Role</FieldLabel>
          <NativeSelect
            id={ids.role}
            value={filters.role}
            onChange={(event) => change({ role: event.target.value })}
          >
            <NativeSelectOption value="">Any role</NativeSelectOption>
            {ROLES.map((role) => (
              <NativeSelectOption key={role} value={role}>
                {roleNames([role])}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <Field>
          <FieldLabel htmlFor={ids.team}>Team</FieldLabel>
          <NativeSelect
            id={ids.team}
            value={filters.team}
            onChange={(event) => change({ team: event.target.value })}
          >
            <NativeSelectOption value="">Any team</NativeSelectOption>
            {options.data?.teams.map((team) => (
              <NativeSelectOption key={team.id} value={team.id}>
                {team.name} ({team.department})
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        <Field>
          <FieldLabel htmlFor={ids.status}>Status</FieldLabel>
          <NativeSelect
            id={ids.status}
            value={filters.status}
            onChange={(event) => change({ status: event.target.value })}
          >
            <NativeSelectOption value="">Active and deactivated</NativeSelectOption>
            <NativeSelectOption value="active">Active</NativeSelectOption>
            <NativeSelectOption value="inactive">Deactivated</NativeSelectOption>
          </NativeSelect>
        </Field>
      </div>

      {people.isPending && <LoadingRows rows={4} />}
      {people.isError && <ErrorState error={people.error} onRetry={() => people.refetch()} />}
      {people.data && people.data.items.length === 0 && (
        <EmptyState
          icon={UserRound}
          title="Nobody matches"
          action={
            filtered && (
              <Button variant="outline" size="sm" onClick={() => setFilters(NO_FILTERS)}>
                Clear filters
              </Button>
            )
          }
        >
          Try another name, or clear the filters.
        </EmptyState>
      )}
      {people.data && people.data.items.length > 0 && (
        <>
          <div className="overflow-x-auto rounded-xl border bg-card">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Name</TableHead>
                  <TableHead>Role</TableHead>
                  <TableHead>Team</TableHead>
                  <TableHead>Last signed in</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>
                    <span className="sr-only">Actions</span>
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {people.data.items.map((person) => (
                  <PersonRow key={person.id} person={person} />
                ))}
              </TableBody>
            </Table>
          </div>
          <Pager
            offset={filters.offset}
            limit={PAGE_SIZE}
            total={people.data.total}
            onChange={(offset) => setFilters((current) => ({ ...current, offset }))}
          />
        </>
      )}
    </Section>
  );
}

function PersonRow({ person }: { person: AdminUser }) {
  const me = useCurrentUser();
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [access, setAccess] = useState(false);
  // Demo accounts keep their public password, and a deactivated person cannot sign in anyway.
  const mayReset = person.is_active && !person.is_demo;
  return (
    <TableRow>
      <TableCell>
        <p className="font-medium">{person.name}</p>
        <p className="text-sm text-muted-foreground">{person.email}</p>
        {person.job_title && <p className="text-sm text-muted-foreground">{person.job_title}</p>}
      </TableCell>
      <TableCell>{roleNames(person.roles) || "No role"}</TableCell>
      <TableCell>
        <p>{person.team ? person.team.name : "No team"}</p>
        {!person.team && person.department && (
          <p className="text-sm text-muted-foreground">{person.department.name}</p>
        )}
        {person.mentor && (
          <p className="text-sm text-muted-foreground">Mentor: {person.mentor.name}</p>
        )}
      </TableCell>
      <TableCell className="tabular-nums">
        {person.last_login_at ? formatDateTime(person.last_login_at) : "Never"}
      </TableCell>
      <TableCell>
        <div className="flex flex-wrap gap-1">
          {person.is_active ? (
            <Badge variant="secondary">Active</Badge>
          ) : (
            <Badge variant="outline">Deactivated</Badge>
          )}
          {!person.onboarding_completed && person.is_active && (
            <Badge variant="outline">Not onboarded</Badge>
          )}
          {person.is_demo && <Badge variant="outline">Demo</Badge>}
        </div>
      </TableCell>
      <TableCell>
        <div className="flex justify-end gap-2">
          <Button
            variant="outline"
            size="sm"
            aria-label={`Edit ${person.name}`}
            onClick={() => setEditing(true)}
          >
            Edit
          </Button>
          <Button
            variant="outline"
            size="sm"
            aria-label={`Roles and team of ${person.name}`}
            onClick={() => setAccess(true)}
          >
            Roles and team
          </Button>
          {mayReset && (
            <Button
              variant="outline"
              size="sm"
              aria-label={`Reset the password of ${person.name}`}
              onClick={() => setResetting(true)}
            >
              Reset password
            </Button>
          )}
          {person.id !== me.id && (
            <Button
              variant="outline"
              size="sm"
              aria-label={`${person.is_active ? "Deactivate" : "Reactivate"} ${person.name}`}
              onClick={() => setConfirming(true)}
            >
              {person.is_active ? "Deactivate" : "Reactivate"}
            </Button>
          )}
        </div>
        <EditDialog person={person} open={editing} onOpenChange={setEditing} />
        <ActiveDialog person={person} open={confirming} onOpenChange={setConfirming} />
        <AccessDialog person={person} open={access} onOpenChange={setAccess} />
        {mayReset && <ResetDialog person={person} open={resetting} onOpenChange={setResetting} />}
      </TableCell>
    </TableRow>
  );
}

// --- Editing and deactivating -----------------------------------------------------------------

const editSchema = z.object({
  name: z.string().trim().min(1, "Enter a name").max(200, "Keep the name within 200 characters"),
  email: z.email("Enter a valid email address"),
  job_title: z.string().trim().max(200, "Keep the job title within 200 characters"),
  experience_level: z.string().trim().max(50, "Keep this within 50 characters"),
});

function EditDialog({
  person,
  open,
  onOpenChange,
}: {
  person: AdminUser;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const update = useUpdatePerson(person.id);
  const form = useForm({
    resolver: zodResolver(editSchema),
    values: {
      name: person.name,
      email: person.email,
      job_title: person.job_title ?? "",
      experience_level: person.experience_level ?? "",
    },
  });
  const { errors } = form.formState;
  const ids = { name: useId(), email: useId(), job: useId(), level: useId() };
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        update.reset();
        form.reset();
        onOpenChange(next);
      }}
    >
      <DialogContent className={DIALOG}>
        <DialogHeader>
          <DialogTitle className="text-lg">Edit {person.name}</DialogTitle>
          <DialogDescription>
            Roles and team are changed under “Roles and team”. Changes are recorded in the audit log
            by field name only.
          </DialogDescription>
        </DialogHeader>
        <form
          noValidate
          onSubmit={form.handleSubmit(async (values) => {
            const changes = {
              name: values.name,
              email: values.email,
              job_title: values.job_title || null,
              experience_level: values.experience_level || null,
            };
            if (person.is_demo) delete (changes as Partial<typeof changes>).email;
            try {
              await update.mutateAsync(changes);
              onOpenChange(false);
            } catch {
              // Shown in the form.
            }
          })}
        >
          <FieldGroup>
            {update.error ? <ErrorState error={update.error} /> : null}
            <TextField id={ids.name} label="Name" error={errors.name?.message}>
              <Input id={ids.name} aria-invalid={!!errors.name} {...form.register("name")} />
            </TextField>
            <TextField
              id={ids.email}
              label="Email"
              error={errors.email?.message}
              description={
                person.is_demo
                  ? "Demo accounts keep their email, so that the sign-in details stay correct."
                  : undefined
              }
            >
              <Input
                id={ids.email}
                type="email"
                readOnly={person.is_demo}
                aria-invalid={!!errors.email}
                {...form.register("email")}
              />
            </TextField>
            <TextField id={ids.job} label="Job title" error={errors.job_title?.message}>
              <Input id={ids.job} {...form.register("job_title")} />
            </TextField>
            <TextField
              id={ids.level}
              label="Experience level"
              error={errors.experience_level?.message}
            >
              <Input id={ids.level} {...form.register("experience_level")} />
            </TextField>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={update.isPending}>
                {update.isPending ? "Saving…" : "Save changes"}
              </Button>
            </div>
          </FieldGroup>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function TextField({
  id,
  label,
  error,
  description,
  children,
}: {
  id: string;
  label: string;
  error?: string;
  description?: string;
  children: ReactNode;
}) {
  return (
    <Field data-invalid={!!error}>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      {children}
      {description && <FieldDescription>{description}</FieldDescription>}
      <FieldError errors={error ? [{ message: error }] : []} />
    </Field>
  );
}

function ActiveDialog({
  person,
  open,
  onOpenChange,
}: {
  person: AdminUser;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const setActive = useSetActive(person.id);
  const deactivating = person.is_active;
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        setActive.reset();
        onOpenChange(next);
      }}
    >
      <DialogContent className={DIALOG}>
        <DialogHeader>
          <DialogTitle className="text-lg">
            {deactivating ? `Deactivate ${person.name}?` : `Reactivate ${person.name}?`}
          </DialogTitle>
          <DialogDescription>
            {deactivating
              ? "They are signed out everywhere at once and cannot sign in again. Their tickets, articles and history are kept, and you can reactivate the account later."
              : "They can sign in again with their existing password."}
          </DialogDescription>
        </DialogHeader>
        {setActive.error ? <ErrorState error={setActive.error} /> : null}
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button
            variant={deactivating ? "destructive" : "default"}
            disabled={setActive.isPending}
            onClick={async () => {
              try {
                await setActive.mutateAsync(!deactivating);
                onOpenChange(false);
              } catch {
                // Shown in the dialog.
              }
            }}
          >
            {deactivating ? "Deactivate" : "Reactivate"}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

// --- Password reset links (slice 6.2) ---------------------------------------------------------

function ResetDialog({
  person,
  open,
  onOpenChange,
}: {
  person: AdminUser;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const issue = useIssueResetLink(person.id);
  const close = (next: boolean) => {
    if (!next) issue.reset();
    onOpenChange(next);
  };
  return (
    <Dialog open={open} onOpenChange={close}>
      <DialogContent className={DIALOG}>
        {issue.data ? (
          <OneTimeLink
            title={`Reset link for ${person.name}`}
            description={`${issue.data.emailed ? `It was sent to ${person.name} by email. You can also copy it now.` : `Copy it now and give it to ${person.name} yourself.`} It is shown only once, works once, and expires on ${formatDateTime(issue.data.expires_at)}. When it is used, they are signed out everywhere and told that their password changed.`}
            path={issue.data.link}
            onDone={() => close(false)}
          />
        ) : (
          <>
            <DialogHeader>
              <DialogTitle className="text-lg">Reset the password of {person.name}?</DialogTitle>
              <DialogDescription>
                First make sure the request really comes from {person.name}, for example in person
                or by phone. You get a link that lets them choose a new password. Any earlier reset
                link for them stops working. Issuing the link is recorded in the audit log.
              </DialogDescription>
            </DialogHeader>
            {issue.error ? <ErrorState error={issue.error} /> : null}
            <div className="flex justify-end gap-2">
              <Button variant="ghost" onClick={() => close(false)}>
                Cancel
              </Button>
              <Button disabled={issue.isPending} onClick={() => issue.mutate()}>
                {issue.isPending ? "Creating link…" : "Create reset link"}
              </Button>
            </div>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}

// --- Inviting ---------------------------------------------------------------------------------

const inviteSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, "Enter their name")
    .max(200, "Keep the name within 200 characters"),
  email: z.email("Enter a valid email address"),
  role: z.enum(ROLES),
  team_id: z.string(),
  job_title: z.string().trim().max(200, "Keep the job title within 200 characters"),
});
type InviteValues = z.infer<typeof inviteSchema>;
const EMPTY_INVITE: InviteValues = {
  name: "",
  email: "",
  role: "junior",
  team_id: "",
  job_title: "",
};

function InviteDialog({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const invite = useInvite();
  const options = usePeopleOptions();
  const [created, setCreated] = useState<CreatedInvitation | null>(null);
  const form = useForm<InviteValues>({
    resolver: zodResolver(inviteSchema),
    defaultValues: EMPTY_INVITE,
  });
  const { errors } = form.formState;
  const ids = { name: useId(), email: useId(), role: useId(), team: useId(), job: useId() };
  const close = (next: boolean) => {
    if (!next) {
      invite.reset();
      form.reset(EMPTY_INVITE);
      setCreated(null);
    }
    onOpenChange(next);
  };
  return (
    <Dialog open={open} onOpenChange={close}>
      <DialogContent className={DIALOG}>
        {created ? (
          <InvitationLink invitation={created} onDone={() => close(false)} />
        ) : (
          <>
            <DialogHeader>
              <DialogTitle className="text-lg">Invite someone</DialogTitle>
              <DialogDescription>
                They get a link that works once and expires. If email is set up, it is sent to them.
                You also see it here, to pass on yourself.
              </DialogDescription>
            </DialogHeader>
            <form
              noValidate
              onSubmit={form.handleSubmit(async (values) => {
                try {
                  const result = await invite.mutateAsync({
                    name: values.name,
                    email: values.email,
                    role: values.role,
                    team_id: values.team_id || null,
                    job_title: values.job_title || null,
                  });
                  setCreated(result);
                } catch {
                  // Shown in the form.
                }
              })}
            >
              <FieldGroup>
                {invite.error ? <ErrorState error={invite.error} /> : null}
                <TextField id={ids.name} label="Name" error={errors.name?.message}>
                  <Input id={ids.name} aria-invalid={!!errors.name} {...form.register("name")} />
                </TextField>
                <TextField id={ids.email} label="Work email" error={errors.email?.message}>
                  <Input
                    id={ids.email}
                    type="email"
                    aria-invalid={!!errors.email}
                    {...form.register("email")}
                  />
                </TextField>
                <TextField id={ids.role} label="Role">
                  <NativeSelect id={ids.role} {...form.register("role")}>
                    {ROLES.map((role) => (
                      <NativeSelectOption key={role} value={role}>
                        {roleNames([role])}
                      </NativeSelectOption>
                    ))}
                  </NativeSelect>
                </TextField>
                <TextField
                  id={ids.team}
                  label="Team"
                  description="Team documents become available to them as soon as they join."
                >
                  <NativeSelect id={ids.team} {...form.register("team_id")}>
                    <NativeSelectOption value="">No team</NativeSelectOption>
                    {options.data?.teams.map((team) => (
                      <NativeSelectOption key={team.id} value={team.id}>
                        {team.name} ({team.department})
                      </NativeSelectOption>
                    ))}
                  </NativeSelect>
                </TextField>
                <TextField
                  id={ids.job}
                  label="Job title (optional)"
                  error={errors.job_title?.message}
                >
                  <Input id={ids.job} {...form.register("job_title")} />
                </TextField>
                <div className="flex justify-end gap-2">
                  <Button type="button" variant="ghost" onClick={() => close(false)}>
                    Cancel
                  </Button>
                  <Button type="submit" disabled={invite.isPending}>
                    {invite.isPending ? "Creating link…" : "Create invitation link"}
                  </Button>
                </div>
              </FieldGroup>
            </form>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}

/** Shown once: only a hash of the link is stored, so it cannot be shown again. */
function OneTimeLink({
  title,
  description,
  path,
  onDone,
}: {
  title: string;
  description: string;
  path: string;
  onDone: () => void;
}) {
  const id = useId();
  const link = `${window.location.origin}${path}`;
  return (
    <>
      <DialogHeader>
        <DialogTitle className="text-lg">{title}</DialogTitle>
        <DialogDescription>{description}</DialogDescription>
      </DialogHeader>
      <Field>
        <FieldLabel htmlFor={id}>Link</FieldLabel>
        <Input id={id} readOnly value={link} onFocus={(event) => event.target.select()} />
      </Field>
      <div className="flex justify-end gap-2">
        <Button
          variant="outline"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(link);
              toast.success("Link copied");
            } catch {
              toast.error("Could not copy. Select the link and copy it yourself.");
            }
          }}
        >
          <Copy aria-hidden /> Copy link
        </Button>
        <Button onClick={onDone}>Done</Button>
      </div>
    </>
  );
}

function InvitationLink({
  invitation,
  onDone,
}: {
  invitation: CreatedInvitation;
  onDone: () => void;
}) {
  return (
    <OneTimeLink
      title={`Invitation link for ${invitation.name}`}
      description={`${invitation.emailed ? `It was sent to ${invitation.email}. You can also copy it now.` : `Copy it now and send it to ${invitation.email} yourself.`} It is shown only once, works once, and expires on ${formatDateTime(invitation.expires_at)}.`}
      path={invitation.link}
      onDone={onDone}
    />
  );
}

const INVITATION_STATUS: Record<Invitation["status"], string> = {
  pending: "Waiting",
  expired: "Expired",
  accepted: "Accepted",
  revoked: "Withdrawn",
};

function OpenInvitations() {
  const invitations = useInvitations();
  const revoke = useRevokeInvitation();
  return (
    <Section
      title="Open invitations"
      description="Invitations that have not been used. Withdraw one to stop its link working, or invite the person again for a new link."
    >
      {invitations.isPending && <LoadingRows rows={2} />}
      {invitations.isError && (
        <ErrorState error={invitations.error} onRetry={() => invitations.refetch()} />
      )}
      {invitations.data && invitations.data.length === 0 && (
        <EmptyState icon={MailPlus} title="No open invitations">
          Invited people appear here until they set their password.
        </EmptyState>
      )}
      {invitations.data && invitations.data.length > 0 && (
        <ul className="divide-y rounded-xl border bg-card">
          {invitations.data.map((invitation) => (
            <li key={invitation.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
              <div className="min-w-0 flex-1">
                <p className="font-medium">
                  {invitation.name}{" "}
                  <span className="font-normal text-muted-foreground">{invitation.email}</span>
                </p>
                <p className="text-sm text-muted-foreground">
                  {roleNames([invitation.role])}
                  {invitation.team && ` · ${invitation.team.name}`} · invited{" "}
                  {formatDate(invitation.created_at)}
                  {invitation.invited_by && ` by ${invitation.invited_by.name}`} ·{" "}
                  {invitation.status === "expired"
                    ? `expired ${formatDate(invitation.expires_at)}`
                    : `expires ${formatDateTime(invitation.expires_at)}`}
                </p>
              </div>
              <Badge variant={invitation.status === "pending" ? "secondary" : "outline"}>
                {INVITATION_STATUS[invitation.status]}
              </Badge>
              <Button
                variant="outline"
                size="sm"
                disabled={revoke.isPending}
                aria-label={`Withdraw the invitation for ${invitation.name}`}
                onClick={() => revoke.mutate(invitation.id)}
              >
                Withdraw
              </Button>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

// --- Self-registration ------------------------------------------------------------------------

function RegistrationSetting() {
  const registration = useRegistration();
  const change = useSetRegistration();
  return (
    <Section
      title="Self-registration"
      description="When on, anyone who can reach the sign-in page can create an account. It is always a junior employee account with no team. Off by default."
    >
      {registration.isPending && <LoadingRows rows={1} />}
      {registration.isError && (
        <ErrorState error={registration.error} onRetry={() => registration.refetch()} />
      )}
      {registration.data && (
        <label className="flex w-fit items-center gap-2 rounded-xl border bg-card px-4 py-3 text-sm">
          <input
            type="checkbox"
            className="size-4 accent-primary"
            checked={change.isPending ? change.variables.enabled : registration.data.enabled}
            disabled={change.isPending}
            onChange={(event) => change.mutate({ enabled: event.target.checked })}
          />
          Let people create their own junior account
        </label>
      )}
    </Section>
  );
}
