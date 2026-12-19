"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import type { ReactNode } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { ErrorState, LoadingRows } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { formatDateTime, roleNames } from "@/lib/format";
import { announceUser } from "@/lib/session-events";
import type { InvitationLookup, Me, Registration } from "@/types/api";

/** Accepting an invitation and self-registration (slice 6.1). Both sign the new person in. */

const PASSWORD_HINT = "At least 12 characters. A few unrelated words are easy to remember.";

export const password = z
  .string()
  .min(12, "Use at least 12 characters")
  .max(200, "Keep the password within 200 characters");

export const passwordsMatch = {
  check: (values: { password: string; confirm: string }) => values.password === values.confirm,
  problem: { message: "The two passwords are not the same", path: ["confirm"] },
};

/** Signed in: start afresh, then the welcome steps follow from the home page. */
function useSignedIn() {
  const router = useRouter();
  const queryClient = useQueryClient();
  return (me: Me) => {
    queryClient.clear();
    queryClient.setQueryData(["me"], me);
    announceUser(me.id);
    router.replace("/");
  };
}

export function PasswordFields({
  register,
  errors,
}: {
  register: (name: "password" | "confirm") => object;
  errors: { password?: { message?: string }; confirm?: { message?: string } };
}) {
  return (
    <>
      <Field data-invalid={!!errors.password}>
        <FieldLabel htmlFor="new-password">Choose a password</FieldLabel>
        <Input
          id="new-password"
          type="password"
          autoComplete="new-password"
          className="h-10"
          aria-invalid={!!errors.password}
          aria-describedby="new-password-hint"
          {...register("password")}
        />
        <FieldDescription id="new-password-hint">{PASSWORD_HINT}</FieldDescription>
        <FieldError errors={[errors.password]} />
      </Field>
      <Field data-invalid={!!errors.confirm}>
        <FieldLabel htmlFor="confirm-password">Type it again</FieldLabel>
        <Input
          id="confirm-password"
          type="password"
          autoComplete="new-password"
          className="h-10"
          aria-invalid={!!errors.confirm}
          {...register("confirm")}
        />
        <FieldError errors={[errors.confirm]} />
      </Field>
    </>
  );
}

export function NewAccountLayout({
  title,
  intro,
  children,
}: {
  title: string;
  intro?: ReactNode;
  children: ReactNode;
}) {
  return (
    <>
      <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
      {intro && <div className="mt-1 mb-8 text-muted-foreground">{intro}</div>}
      {children}
    </>
  );
}

// --- Invitations ------------------------------------------------------------------------------

const acceptSchema = z
  .object({ password, confirm: z.string() })
  .refine(passwordsMatch.check, passwordsMatch.problem);

export function AcceptInvitation({ token }: { token: string }) {
  const lookup = useQuery({
    queryKey: ["invitation", token],
    queryFn: () => api<InvitationLookup>(`/auth/invitations/${encodeURIComponent(token)}`),
    retry: false,
  });
  const signedIn = useSignedIn();
  const accept = useMutation({
    mutationFn: (values: { password: string }) =>
      api<Me>(`/auth/invitations/${encodeURIComponent(token)}/accept`, {
        method: "POST",
        body: { password: values.password },
      }),
    meta: { showsOwnError: true },
    onSuccess: signedIn,
  });
  const form = useForm({
    resolver: zodResolver(acceptSchema),
    defaultValues: { password: "", confirm: "" },
  });

  if (lookup.isPending) return <LoadingRows rows={3} />;
  if (lookup.isError) {
    return (
      <NewAccountLayout title="This link does not work">
        <div className="mt-6 space-y-4">
          <ErrorState error={lookup.error} />
          <Button asChild variant="outline">
            <Link href="/login">Go to sign in</Link>
          </Button>
        </div>
      </NewAccountLayout>
    );
  }
  const invitation = lookup.data;
  return (
    <NewAccountLayout
      title={`Welcome, ${invitation.name}`}
      intro={
        <p>
          You are joining as {roleNames([invitation.role]).toLowerCase()}
          {invitation.team && ` in ${invitation.team}`}. Your account will use{" "}
          <span className="font-medium text-foreground">{invitation.email}</span>. This link works
          until {formatDateTime(invitation.expires_at)}.
        </p>
      }
    >
      <form noValidate onSubmit={form.handleSubmit((values) => accept.mutate(values))}>
        <FieldGroup>
          {accept.error && <ErrorState error={accept.error} />}
          <PasswordFields register={form.register} errors={form.formState.errors} />
          <Button type="submit" className="h-10" disabled={accept.isPending || accept.isSuccess}>
            {accept.isPending ? "Creating your account…" : "Create my account"}
          </Button>
        </FieldGroup>
      </form>
    </NewAccountLayout>
  );
}

// --- Self-registration ------------------------------------------------------------------------

export function useRegistrationOpen() {
  return useQuery({
    queryKey: ["registration"],
    queryFn: () => api<Registration>("/auth/registration"),
    staleTime: 60_000,
  });
}

/** Shown on the sign-in page only while self-registration is on. */
export function RegisterLink() {
  const registration = useRegistrationOpen();
  if (!registration.data?.enabled) return null;
  return (
    <p className="mt-6 text-sm text-muted-foreground">
      New here?{" "}
      <Link href="/register" className="font-medium text-foreground underline underline-offset-4">
        Create an account
      </Link>
    </p>
  );
}

const registerSchema = z
  .object({
    name: z
      .string()
      .trim()
      .min(1, "Enter your name")
      .max(200, "Keep the name within 200 characters"),
    email: z.email("Enter your work email address"),
    password,
    confirm: z.string(),
  })
  .refine(passwordsMatch.check, passwordsMatch.problem);

export function RegisterForm() {
  const registration = useRegistrationOpen();
  const signedIn = useSignedIn();
  const register = useMutation({
    mutationFn: (values: { name: string; email: string; password: string }) =>
      api<Me>("/auth/register", {
        method: "POST",
        body: { name: values.name, email: values.email, password: values.password },
      }),
    meta: { showsOwnError: true },
    onSuccess: signedIn,
  });
  const form = useForm({
    resolver: zodResolver(registerSchema),
    defaultValues: { name: "", email: "", password: "", confirm: "" },
  });
  const { errors } = form.formState;

  if (registration.isPending) return <LoadingRows rows={3} />;
  if (registration.isError) {
    return <ErrorState error={registration.error} onRetry={() => registration.refetch()} />;
  }
  if (!registration.data.enabled) {
    return (
      <NewAccountLayout title="Ask for an invitation">
        <p className="mt-2 mb-6 text-muted-foreground">
          Creating an account yourself is switched off. Ask an administrator to invite you.
        </p>
        <Button asChild variant="outline">
          <Link href="/login">Go to sign in</Link>
        </Button>
      </NewAccountLayout>
    );
  }
  return (
    <NewAccountLayout
      title="Create an account"
      intro={
        <p>New accounts start as a junior employee. An administrator can change this later.</p>
      }
    >
      <form noValidate onSubmit={form.handleSubmit((values) => register.mutate(values))}>
        <FieldGroup>
          {register.error && <ErrorState error={register.error} />}
          <Field data-invalid={!!errors.name}>
            <FieldLabel htmlFor="name">Your name</FieldLabel>
            <Input
              id="name"
              autoComplete="name"
              className="h-10"
              aria-invalid={!!errors.name}
              {...form.register("name")}
            />
            <FieldError errors={[errors.name]} />
          </Field>
          <Field data-invalid={!!errors.email}>
            <FieldLabel htmlFor="email">Work email</FieldLabel>
            <Input
              id="email"
              type="email"
              autoComplete="email"
              className="h-10"
              aria-invalid={!!errors.email}
              {...form.register("email")}
            />
            <FieldError errors={[errors.email]} />
          </Field>
          <PasswordFields register={form.register} errors={errors} />
          <Button
            type="submit"
            className="h-10"
            disabled={register.isPending || register.isSuccess}
          >
            {register.isPending ? "Creating your account…" : "Create my account"}
          </Button>
          <p className="text-sm text-muted-foreground">
            Already have an account?{" "}
            <Link
              href="/login"
              className="font-medium text-foreground underline underline-offset-4"
            >
              Sign in
            </Link>
          </p>
        </FieldGroup>
      </form>
    </NewAccountLayout>
  );
}
