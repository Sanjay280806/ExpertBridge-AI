"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  ArrowRight,
  BotMessageSquare,
  CircleAlert,
  ShieldAlert,
  UserRoundCheck,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { type FormEvent, type ReactNode, useId, useState } from "react";
import { toast } from "sonner";

import { ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { useCurrentUser } from "@/features/auth/session";
import { api } from "@/lib/api";
import { roleNames } from "@/lib/format";
import type { Me, Onboarding, OnboardingChoices } from "@/types/api";

const STEPS = ["About you", "How help works", "What you want to learn"] as const;

/** The welcome steps after the first sign-in (spec §7.2). Every choice can be skipped. */
export function WelcomeView() {
  const user = useCurrentUser();
  const options = useQuery({
    queryKey: ["onboarding"],
    queryFn: () => api<Onboarding>("/users/me/onboarding"),
  });
  return (
    <>
      <PageHeader
        title={`Welcome, ${user.name.split(" ")[0]}`}
        description="Three short steps to set up ExpertBridge for you. You can skip anything optional and change it later."
      />
      {options.isPending && <LoadingRows rows={4} />}
      {options.isError && <ErrorState error={options.error} onRetry={() => options.refetch()} />}
      {options.data && <Steps user={user} options={options.data} />}
    </>
  );
}

function Steps({ user, options }: { user: Me; options: Onboarding }) {
  const [step, setStep] = useState(0);
  const [jobTitle, setJobTitle] = useState(user.job_title ?? "");
  const [experience, setExperience] = useState(user.experience_level ?? "");
  const [interests, setInterests] = useState(new Set(options.interests));
  const [goals, setGoals] = useState(new Set(options.learning_goals));
  const finish = useFinish();

  function send(event: FormEvent) {
    event.preventDefault();
    if (step < STEPS.length - 1) {
      setStep(step + 1);
      return;
    }
    const choices: OnboardingChoices = { interests: [...interests], learning_goals: [...goals] };
    if (jobTitle.trim() !== (user.job_title ?? "")) choices.job_title = jobTitle.trim() || null;
    if (experience.trim() !== (user.experience_level ?? ""))
      choices.experience_level = experience.trim() || null;
    finish.mutate(choices);
  }

  return (
    <form onSubmit={send} className="max-w-3xl space-y-6">
      <ol aria-label="Steps" className="flex flex-wrap gap-2 text-sm">
        {STEPS.map((name, index) => (
          <li
            key={name}
            aria-current={index === step ? "step" : undefined}
            className={
              index === step
                ? "rounded-full bg-primary px-3 py-1 font-medium text-primary-foreground"
                : "rounded-full border px-3 py-1 text-muted-foreground"
            }
          >
            {index + 1}. {name}
          </li>
        ))}
      </ol>
      <h2 className="text-xl font-semibold">{STEPS[step]}</h2>
      {step === 0 && (
        <AboutYou
          user={user}
          options={options}
          jobTitle={jobTitle}
          setJobTitle={setJobTitle}
          experience={experience}
          setExperience={setExperience}
        />
      )}
      {step === 1 && <HowHelpWorks />}
      {step === 2 && (
        <>
          <Choices
            legend="Areas you are interested in"
            help="Optional. Modules about these areas are suggested to you."
            items={options.categories}
            chosen={interests}
            onChange={setInterests}
          />
          <Choices
            legend="Skills you want to develop"
            help="Optional. A module for each skill appears on your home page, with the reason."
            items={options.skills}
            chosen={goals}
            onChange={setGoals}
          />
        </>
      )}
      {finish.error && <ErrorState error={finish.error} />}
      <div className="flex flex-wrap gap-3">
        {step > 0 && (
          <Button type="button" variant="outline" onClick={() => setStep(step - 1)}>
            <ArrowLeft aria-hidden /> Back
          </Button>
        )}
        {step < STEPS.length - 1 ? (
          <Button type="submit">
            Next <ArrowRight aria-hidden />
          </Button>
        ) : (
          <Button type="submit" disabled={finish.isPending}>
            {finish.isPending ? "Saving…" : "Finish and go to my home page"}
          </Button>
        )}
      </div>
    </form>
  );
}

function AboutYou({
  user,
  options,
  jobTitle,
  setJobTitle,
  experience,
  setExperience,
}: {
  user: Me;
  options: Onboarding;
  jobTitle: string;
  setJobTitle: (value: string) => void;
  experience: string;
  setExperience: (value: string) => void;
}) {
  const { mentor } = options;
  return (
    <div className="space-y-6">
      <dl className="divide-y rounded-xl border bg-card text-sm">
        {[
          ["Role", roleNames(user.roles) || "None"],
          ["Team", user.team ? `${user.team.name}, ${user.team.department}` : "No team yet"],
        ].map(([term, value]) => (
          <div key={term} className="flex justify-between gap-4 px-4 py-3">
            <dt className="text-muted-foreground">{term}</dt>
            <dd className="text-right font-medium">{value}</dd>
          </div>
        ))}
      </dl>
      <p className="text-sm text-muted-foreground">
        Role and team are set by an administrator. Ask them if something is wrong.
      </p>
      <FieldGroup>
        <Field>
          <FieldLabel htmlFor="welcome-job">Job title (optional)</FieldLabel>
          <Input
            id="welcome-job"
            maxLength={200}
            value={jobTitle}
            onChange={(event) => setJobTitle(event.target.value)}
          />
        </Field>
        <Field>
          <FieldLabel htmlFor="welcome-experience">Experience (optional)</FieldLabel>
          <Input
            id="welcome-experience"
            maxLength={50}
            placeholder="For example: New graduate, or two years"
            value={experience}
            onChange={(event) => setExperience(event.target.value)}
          />
        </Field>
      </FieldGroup>
      <section aria-labelledby="welcome-mentor" className="rounded-xl border bg-card px-5 py-4">
        <h3 id="welcome-mentor" className="mb-1 flex items-center gap-2 font-semibold">
          <UserRoundCheck aria-hidden className="size-4" /> Your mentor
        </h3>
        {mentor ? (
          <>
            <p className="font-medium">{mentor.name}</p>
            <p className="text-sm text-muted-foreground">
              {[mentor.job_title, mentor.team && `${mentor.team} team`].filter(Boolean).join(" · ")}
            </p>
            {mentor.bio && <p className="mt-2 text-sm">{mentor.bio}</p>}
          </>
        ) : (
          <p className="text-sm text-muted-foreground">
            No mentor has been assigned to you yet. You can still ask any senior colleague for help
            from the AI assistant.
          </p>
        )}
      </section>
    </div>
  );
}

function HowHelpWorks() {
  return (
    <ul className="space-y-4">
      <Point icon={BotMessageSquare} title="Ask the AI first">
        The AI assistant answers from approved company documents and shows its sources, so you can
        check them. Your conversations are private: mentors see only what you choose to share.
      </Point>
      <Point icon={CircleAlert} title="The AI can be wrong">
        Read the sources, and treat an answer without enough evidence as a starting point, not a
        fact. Rate answers and report wrong ones, so they can be corrected.
      </Point>
      <Point icon={ShieldAlert} title="Ask a person for anything sensitive or risky">
        For production data, secrets, security problems, deleting shared work or exceptions to the
        rules, choose “Ask a senior employee”. A mentor answers, and the AI only gives general, safe
        guidance on these.
      </Point>
    </ul>
  );
}

function Point({
  icon: Icon,
  title,
  children,
}: {
  icon: typeof BotMessageSquare;
  title: string;
  children: ReactNode;
}) {
  return (
    <li className="flex gap-3 rounded-xl border bg-card px-5 py-4">
      <Icon aria-hidden className="mt-0.5 size-5 shrink-0 text-primary" />
      <div>
        <p className="font-medium">{title}</p>
        <p className="text-sm text-muted-foreground">{children}</p>
      </div>
    </li>
  );
}

function Choices({
  legend,
  help,
  items,
  chosen,
  onChange,
}: {
  legend: string;
  help: string;
  items: { id: string; name: string }[];
  chosen: Set<string>;
  onChange: (chosen: Set<string>) => void;
}) {
  const helpId = useId();
  function toggle(id: string, on: boolean) {
    const next = new Set(chosen);
    if (on) next.add(id);
    else next.delete(id);
    onChange(next);
  }
  return (
    <fieldset aria-describedby={helpId} className="space-y-2">
      <legend className="font-medium">{legend}</legend>
      <FieldDescription id={helpId}>{help}</FieldDescription>
      <div className="grid gap-2 sm:grid-cols-2">
        {items.map((item) => (
          <label
            key={item.id}
            className="flex items-center gap-2 rounded-lg border bg-card px-3 py-2 text-sm"
          >
            <input
              type="checkbox"
              checked={chosen.has(item.id)}
              onChange={(event) => toggle(item.id, event.target.checked)}
            />
            {item.name}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

function useFinish() {
  const queryClient = useQueryClient();
  const router = useRouter();
  return useMutation({
    mutationFn: (choices: OnboardingChoices) =>
      api<Me>("/users/me/complete-onboarding", { method: "POST", body: choices }),
    meta: { showsOwnError: true },
    onSuccess: async (me) => {
      queryClient.setQueryData(["me"], me);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
        queryClient.invalidateQueries({ queryKey: ["learning"] }),
        queryClient.invalidateQueries({ queryKey: ["onboarding"] }),
      ]);
      toast.success("You are all set");
      router.push("/");
    },
  });
}
