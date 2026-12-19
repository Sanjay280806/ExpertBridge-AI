"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { ImageUp, Trash2 } from "lucide-react";
import { useRef, useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import { ErrorState, PageHeader } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { useCurrentUser } from "@/features/auth/session";
import { Section } from "@/features/dashboard/section";
import { Skills } from "@/features/learning/learning-view";
import { ApiError } from "@/lib/api";
import { roleNames } from "@/lib/format";
import type { Me, ProfileChanges } from "@/types/api";

import { Avatar } from "./avatar";
import { LanguageAndTime } from "./language-and-time";
import { useRemoveAvatar, useUpdateProfile, useUploadAvatar } from "./queries";

const AVATAR_TYPES = "image/png,image/jpeg";
const AVATAR_MAX_BYTES = 1024 * 1024;

const optional = (max: number, label: string) =>
  z.string().trim().max(max, `Keep the ${label} under ${max} characters`);

const schema = z.object({
  name: z.string().trim().min(1, "Enter your name").max(200, "Keep your name shorter"),
  email: z.string().trim().email("Enter a valid email address").max(320),
  current_password: z.string(),
  job_title: optional(200, "job title"),
  experience_level: optional(50, "experience level"),
  onboarding_date: z.string(),
});
type Values = z.infer<typeof schema>;

function startValues(user: Me): Values {
  return {
    name: user.name,
    email: user.email,
    current_password: "",
    job_title: user.job_title ?? "",
    experience_level: user.experience_level ?? "",
    onboarding_date: user.onboarding_date ?? "",
  };
}

/** Your profile (spec §7.1). Role, department and team are shown, and only an admin changes them. */
export function ProfileView() {
  const user = useCurrentUser();
  return (
    <>
      <PageHeader title="Your profile" description="How you appear to mentors and colleagues." />
      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-10 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="space-y-10">
          {/* A new profile from the server starts the form again, for example after saving. */}
          <ProfileForm key={JSON.stringify(startValues(user))} user={user} />
          <Skills />
        </div>
        <div className="space-y-10">
          <Picture user={user} />
          <LanguageAndTime user={user} />
          <Managed user={user} />
        </div>
      </div>
    </>
  );
}

function ProfileForm({ user }: { user: Me }) {
  const save = useUpdateProfile();
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: startValues(user) });
  const { errors, isDirty } = form.formState;
  const email = useWatch({ control: form.control, name: "email" });
  const newEmail = email.trim().toLowerCase() !== user.email;

  function send(values: Values) {
    const before = startValues(user);
    const changes: ProfileChanges = {};
    if (values.name !== before.name) changes.name = values.name;
    if (values.job_title !== before.job_title) changes.job_title = values.job_title || null;
    if (values.experience_level !== before.experience_level)
      changes.experience_level = values.experience_level || null;
    if (values.onboarding_date !== before.onboarding_date)
      changes.onboarding_date = values.onboarding_date || null;
    if (newEmail) {
      if (!values.current_password) {
        form.setError("current_password", {
          message: "Enter your current password to change your email",
        });
        return;
      }
      changes.email = values.email;
      changes.current_password = values.current_password;
    }
    save.mutate(changes, {
      onError: (error) => {
        // Problems with one field are shown next to it; others above the form.
        const fields = error instanceof ApiError ? error.details : [];
        for (const { field, message } of fields) {
          if (field in before) form.setError(field as keyof Values, { message });
        }
      },
    });
  }

  const fieldErrors = save.error instanceof ApiError && save.error.details.length > 0;
  return (
    <Section title="Details">
      <form onSubmit={form.handleSubmit(send)} noValidate>
        <FieldGroup>
          {save.error && !fieldErrors && <ErrorState error={save.error} />}
          <Field data-invalid={!!errors.name}>
            <FieldLabel htmlFor="profile-name">Name</FieldLabel>
            <Input
              id="profile-name"
              autoComplete="name"
              aria-invalid={!!errors.name}
              aria-describedby="profile-name-error"
              {...form.register("name")}
            />
            <FieldError id="profile-name-error" errors={[errors.name]} />
          </Field>
          <Field data-invalid={!!errors.email}>
            <FieldLabel htmlFor="profile-email">Work email</FieldLabel>
            <Input
              id="profile-email"
              type="email"
              autoComplete="email"
              readOnly={user.is_demo}
              aria-invalid={!!errors.email}
              aria-describedby="profile-email-help profile-email-error"
              {...form.register("email")}
            />
            <FieldDescription id="profile-email-help">
              {user.is_demo
                ? "Demo accounts keep their email, so that the sign-in details stay correct."
                : "You sign in with this address."}
            </FieldDescription>
            <FieldError id="profile-email-error" errors={[errors.email]} />
          </Field>
          {newEmail && (
            <Field data-invalid={!!errors.current_password}>
              <FieldLabel htmlFor="profile-password">Current password</FieldLabel>
              <Input
                id="profile-password"
                type="password"
                autoComplete="current-password"
                aria-invalid={!!errors.current_password}
                aria-describedby="profile-password-help profile-password-error"
                {...form.register("current_password")}
              />
              <FieldDescription id="profile-password-help">
                Needed to change your email.
              </FieldDescription>
              <FieldError id="profile-password-error" errors={[errors.current_password]} />
            </Field>
          )}
          <Field data-invalid={!!errors.job_title}>
            <FieldLabel htmlFor="profile-job">Job title</FieldLabel>
            <Input
              id="profile-job"
              autoComplete="organization-title"
              aria-invalid={!!errors.job_title}
              aria-describedby="profile-job-error"
              {...form.register("job_title")}
            />
            <FieldError id="profile-job-error" errors={[errors.job_title]} />
          </Field>
          <Field data-invalid={!!errors.experience_level}>
            <FieldLabel htmlFor="profile-experience">Experience</FieldLabel>
            <Input
              id="profile-experience"
              placeholder="For example: New graduate, or two years"
              aria-invalid={!!errors.experience_level}
              aria-describedby="profile-experience-error"
              {...form.register("experience_level")}
            />
            <FieldError id="profile-experience-error" errors={[errors.experience_level]} />
          </Field>
          <Field data-invalid={!!errors.onboarding_date}>
            <FieldLabel htmlFor="profile-start">Start date</FieldLabel>
            <Input
              id="profile-start"
              type="date"
              className="w-auto"
              aria-invalid={!!errors.onboarding_date}
              aria-describedby="profile-start-error"
              {...form.register("onboarding_date")}
            />
            <FieldError id="profile-start-error" errors={[errors.onboarding_date]} />
          </Field>
          <div className="flex gap-3">
            <Button type="submit" disabled={!isDirty || save.isPending}>
              {save.isPending ? "Saving…" : "Save changes"}
            </Button>
            {isDirty && (
              <Button type="button" variant="outline" onClick={() => form.reset()}>
                Undo changes
              </Button>
            )}
          </div>
        </FieldGroup>
      </form>
    </Section>
  );
}

function Picture({ user }: { user: Me }) {
  const input = useRef<HTMLInputElement>(null);
  const upload = useUploadAvatar();
  const remove = useRemoveAvatar();
  const [tooLarge, setTooLarge] = useState(false);

  function choose(file: File | undefined) {
    if (!file) return;
    // Checked here too, so that a large photo is not sent for nothing. The server checks again.
    setTooLarge(file.size > AVATAR_MAX_BYTES);
    if (file.size <= AVATAR_MAX_BYTES) upload.mutate(file);
  }

  return (
    <Section title="Picture" description="Optional. PNG or JPEG, up to 1 MB.">
      <div className="flex items-center gap-4">
        <Avatar user={user} className="size-20 text-xl" />
        <div className="flex flex-col gap-2">
          <input
            ref={input}
            type="file"
            accept={AVATAR_TYPES}
            className="sr-only"
            tabIndex={-1}
            aria-hidden
            onChange={(event) => {
              choose(event.target.files?.[0]);
              event.target.value = "";
            }}
          />
          <Button
            variant="outline"
            disabled={upload.isPending}
            onClick={() => input.current?.click()}
          >
            <ImageUp aria-hidden /> {user.avatar_url ? "Choose another picture" : "Add a picture"}
          </Button>
          {user.avatar_url && (
            <Button variant="ghost" disabled={remove.isPending} onClick={() => remove.mutate()}>
              <Trash2 aria-hidden /> Remove picture
            </Button>
          )}
        </div>
      </div>
      <p className="mt-3 text-xs text-muted-foreground">
        The picture is made smaller and saved again, without hidden details such as where a photo
        was taken.
      </p>
      {tooLarge && (
        <p role="alert" className="mt-2 text-sm text-destructive">
          This picture is larger than 1 MB. Choose a smaller one.
        </p>
      )}
    </Section>
  );
}

function Managed({ user }: { user: Me }) {
  const rows: [string, string][] = [
    ["Role", roleNames(user.roles) || "None"],
    ["Department", user.department ?? "None"],
    ["Team", user.team?.name ?? "None"],
  ];
  return (
    <Section title="Set by an administrator">
      <dl className="divide-y rounded-xl border bg-card">
        {rows.map(([term, value]) => (
          <div key={term} className="flex justify-between gap-4 px-4 py-3 text-sm">
            <dt className="text-muted-foreground">{term}</dt>
            <dd className="text-right font-medium">{value}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-2 text-xs text-muted-foreground">
        Ask an administrator if your role, department or team is wrong.
      </p>
    </Section>
  );
}
