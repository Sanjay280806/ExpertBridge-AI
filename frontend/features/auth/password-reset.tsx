"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { ErrorState, LoadingRows } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Field, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { ResetLookup } from "@/types/api";

import { NewAccountLayout, PasswordFields, password, passwordsMatch } from "./new-account";

/** Forgetting a password and choosing a new one with a reset link (slice 6.2). */

const SIGN_IN_LINK = "font-medium text-foreground underline underline-offset-4";

const forgotSchema = z.object({ email: z.email("Enter your work email address") });

export function ForgotPasswordForm() {
  const ask = useMutation({
    mutationFn: (values: { email: string }) =>
      api<{ message: string }>("/auth/forgot-password", { method: "POST", body: values }),
    meta: { showsOwnError: true },
  });
  const form = useForm({ resolver: zodResolver(forgotSchema), defaultValues: { email: "" } });
  const problem = form.formState.errors.email;

  if (ask.data) {
    return (
      <NewAccountLayout title="Request sent">
        <p role="status" className="mt-2 mb-6 text-muted-foreground">
          {ask.data.message}
        </p>
        <Button asChild variant="outline">
          <Link href="/login">Back to sign in</Link>
        </Button>
      </NewAccountLayout>
    );
  }
  return (
    <NewAccountLayout
      title="Forgot your password?"
      intro={
        <p>
          The application does not send email yet. An administrator is told of your request and
          gives you a link to choose a new password, once they have confirmed it is you.
        </p>
      }
    >
      <form noValidate onSubmit={form.handleSubmit((values) => ask.mutate(values))}>
        <FieldGroup>
          {ask.error && <ErrorState error={ask.error} />}
          <Field data-invalid={!!problem}>
            <FieldLabel htmlFor="email">Work email</FieldLabel>
            <Input
              id="email"
              type="email"
              autoComplete="username"
              className="h-10"
              aria-invalid={!!problem}
              {...form.register("email")}
            />
            <FieldError errors={[problem]} />
          </Field>
          <Button type="submit" className="h-10" disabled={ask.isPending}>
            {ask.isPending ? "Sending…" : "Ask for a new password"}
          </Button>
          <p className="text-sm text-muted-foreground">
            Remembered it?{" "}
            <Link href="/login" className={SIGN_IN_LINK}>
              Sign in
            </Link>
          </p>
        </FieldGroup>
      </form>
    </NewAccountLayout>
  );
}

const resetSchema = z
  .object({ password, confirm: z.string() })
  .refine(passwordsMatch.check, passwordsMatch.problem);

export function ResetPasswordForm({ token }: { token: string }) {
  const queryClient = useQueryClient();
  const path = `/auth/password-resets/${encodeURIComponent(token)}`;
  const lookup = useQuery({
    queryKey: ["password-reset", token],
    queryFn: () => api<ResetLookup>(path),
    retry: false,
  });
  const reset = useMutation({
    mutationFn: (values: { password: string }) =>
      api<void>(path, { method: "POST", body: { password: values.password } }),
    meta: { showsOwnError: true },
    // Every session has ended, this browser's too.
    onSuccess: () => queryClient.removeQueries({ queryKey: ["me"] }),
  });
  const form = useForm({
    resolver: zodResolver(resetSchema),
    defaultValues: { password: "", confirm: "" },
  });

  if (reset.isSuccess) {
    return (
      <NewAccountLayout title="Password changed">
        <p role="status" className="mt-2 mb-6 text-muted-foreground">
          You were signed out everywhere. Sign in with your new password.
        </p>
        <Button asChild>
          <Link href="/login">Sign in</Link>
        </Button>
      </NewAccountLayout>
    );
  }
  if (lookup.isPending) return <LoadingRows rows={3} />;
  if (lookup.isError) {
    return (
      <NewAccountLayout title="This link does not work">
        <div className="mt-6 space-y-4">
          <ErrorState error={lookup.error} />
          <Button asChild variant="outline">
            <Link href="/forgot-password">Ask for a new link</Link>
          </Button>
        </div>
      </NewAccountLayout>
    );
  }
  return (
    <NewAccountLayout
      title="Choose a new password"
      intro={
        <p>
          For <span className="font-medium text-foreground">{lookup.data.email}</span>. This link
          works once, until {formatDateTime(lookup.data.expires_at)}. Afterwards you are signed out
          everywhere.
        </p>
      }
    >
      <form noValidate onSubmit={form.handleSubmit((values) => reset.mutate(values))}>
        <FieldGroup>
          {reset.error && <ErrorState error={reset.error} />}
          <PasswordFields register={form.register} errors={form.formState.errors} />
          <Button type="submit" className="h-10" disabled={reset.isPending}>
            {reset.isPending ? "Saving…" : "Save new password"}
          </Button>
        </FieldGroup>
      </form>
    </NewAccountLayout>
  );
}
