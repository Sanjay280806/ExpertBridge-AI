import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Logo } from "@/components/logo";
import { LoginForm } from "@/features/auth/login-form";
import { RegisterLink } from "@/features/auth/new-account";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <div className="grid min-h-dvh lg:grid-cols-[1fr_1.1fr]">
      <main className="flex flex-col p-6 sm:p-10">
        <Logo />
        <div className="m-auto w-full max-w-sm py-12">
          <h1 className="text-2xl font-semibold tracking-tight">Sign in</h1>
          <p className="mt-1 mb-8 text-muted-foreground">Use the account your company gave you.</p>
          <Suspense>
            <LoginForm />
          </Suspense>
          <RegisterLink />
        </div>
        <Link
          href="/status"
          className="w-fit text-sm text-muted-foreground underline-offset-4 hover:text-foreground hover:underline"
        >
          System status
        </Link>
      </main>
      <aside className="hidden flex-col justify-center gap-8 bg-primary p-16 text-primary-foreground lg:flex">
        <h2 className="max-w-md text-3xl leading-tight font-semibold">
          Get unstuck without guessing who to ask.
        </h2>
        <ol className="max-w-md space-y-5">
          {[
            ["Ask the AI", "It answers from approved company documents and shows its sources."],
            ["See when it does not know", "It says so instead of inventing an answer."],
            ["Bring in a senior colleague", "They see your question and take it from there."],
          ].map(([title, text], index) => (
            <li key={title} className="flex gap-4">
              <span
                aria-hidden
                className="grid size-8 shrink-0 place-items-center rounded-full bg-primary-foreground/12 text-sm font-semibold"
              >
                {index + 1}
              </span>
              <div>
                <p className="font-medium">{title}</p>
                <p className="text-sm text-primary-foreground/80">{text}</p>
              </div>
            </li>
          ))}
        </ol>
      </aside>
    </div>
  );
}
