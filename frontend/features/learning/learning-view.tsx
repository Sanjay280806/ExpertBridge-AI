"use client";

import { BookOpen, ChartNoAxesColumn, Lightbulb } from "lucide-react";
import Link from "next/link";
import { useEffect, useId, useState } from "react";

import { EmptyState, ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Columns, Section } from "@/features/dashboard/section";
import { T } from "@/lib/i18n";
import type { Skill } from "@/types/api";

import { FromMentor, InterestChoices } from "./choices";
import { LearningPrivacyNote, ModuleRows, RecommendationRows } from "./parts";
import { LearningPaths } from "./paths";
import {
  type CatalogueFilters,
  LEVELS,
  NO_FILTERS,
  levelText,
  useAssessSkill,
  useModules,
  useRecommendations,
  useSetGoal,
  useSkills,
} from "./queries";

/** Rate your skills, see what to learn next and why, and find every module (spec §7.11). */
export function LearningView() {
  return (
    <>
      <PageHeader
        title="Learning"
        description="Rate your skills to get recommendations. Each one says why it was chosen."
        action={
          <Button asChild variant="outline">
            <Link href="/learning/progress">
              <ChartNoAxesColumn aria-hidden /> <T>My progress</T>
            </Link>
          </Button>
        }
      />
      <div className="space-y-10">
        <LearningPrivacyNote />
        <Columns>
          <div className="space-y-10">
            <Skills />
            <InterestChoices />
          </div>
          <div className="space-y-10">
            <FromMentor />
            <Recommendations />
            <LearningPaths />
            <Catalogue />
          </div>
        </Columns>
      </div>
    </>
  );
}

export function Skills() {
  const skills = useSkills();
  return (
    <Section
      title="Your skills"
      description="How confident are you today? Tick the skills you want to develop. You can change both at any time."
    >
      {skills.isPending && <LoadingRows rows={6} />}
      {skills.isError && <ErrorState error={skills.error} onRetry={() => skills.refetch()} />}
      {skills.data && (
        <ul className="divide-y rounded-xl border bg-card">
          {skills.data.map((skill) => (
            <SkillRow key={skill.id} skill={skill} />
          ))}
        </ul>
      )}
    </Section>
  );
}

function SkillRow({ skill }: { skill: Skill }) {
  const id = useId();
  const assess = useAssessSkill();
  const goal = useSetGoal();
  return (
    <li className="grid gap-2 px-4 py-3 sm:grid-cols-[minmax(0,1fr)_14rem] sm:items-center">
      <div>
        <label htmlFor={id} className="font-medium">
          {skill.name}
        </label>
        <p className="text-xs text-muted-foreground">
          Target: {levelText(skill.target_level)}
          {skill.assessed_level !== null && ` · Quizzes show ${levelText(skill.assessed_level)}`}
        </p>
        <label className="mt-1 flex w-fit items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="size-4 accent-primary"
            // While saving, the box shows the choice just made.
            checked={goal.isPending ? goal.variables.on : skill.is_learning_goal}
            disabled={goal.isPending}
            onChange={(event) => goal.mutate({ skillId: skill.id, on: event.target.checked })}
          />
          I want to develop {skill.name}
        </label>
      </div>
      <NativeSelect
        id={id}
        value={skill.self_assessed_level ?? ""}
        disabled={assess.isPending}
        onChange={(event) =>
          assess.mutate({ skillId: skill.id, level: Number(event.target.value) })
        }
      >
        {skill.self_assessed_level === null && (
          <NativeSelectOption value="" disabled>
            Choose your level
          </NativeSelectOption>
        )}
        {Object.entries(LEVELS).map(([level, name]) => (
          <NativeSelectOption key={level} value={level}>
            {level}. {name}
          </NativeSelectOption>
        ))}
      </NativeSelect>
    </li>
  );
}

function Recommendations() {
  const recommendations = useRecommendations();
  return (
    <Section
      title="Recommended for you"
      description="From your ratings, quiz results, your choices and your mentor. Each one says why."
    >
      {recommendations.isPending && <LoadingRows rows={2} />}
      {recommendations.isError && (
        <ErrorState error={recommendations.error} onRetry={() => recommendations.refetch()} />
      )}
      {recommendations.data &&
        (recommendations.data.length > 0 ? (
          <RecommendationRows recommendations={recommendations.data} />
        ) : (
          <EmptyState icon={Lightbulb} title="No recommendations yet">
            Rate a skill below its target, and the module that closes the gap appears here.
          </EmptyState>
        ))}
    </Section>
  );
}

function Catalogue() {
  const [filters, setFilters] = useState<CatalogueFilters>(NO_FILTERS);
  const [text, setText] = useState("");
  // Typing waits a moment before asking, so each letter is not a request.
  useEffect(() => {
    if (text === filters.search) return;
    const timer = setTimeout(() => setFilters((now) => ({ ...now, search: text })), 300);
    return () => clearTimeout(timer);
  }, [text, filters.search]);
  const modules = useModules(filters);
  const skills = useSkills();
  const filtered = filters.search.trim() !== "" || !!filters.skillId || !!filters.difficulty;
  return (
    <Section title="All modules">
      <div role="search" aria-label="Find a module" className="mb-3 grid gap-2 sm:grid-cols-3">
        <Input
          type="search"
          aria-label="Search modules"
          placeholder="Search modules"
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
        <NativeSelect
          aria-label="Skill"
          value={filters.skillId}
          onChange={(event) => setFilters({ ...filters, skillId: event.target.value })}
        >
          <NativeSelectOption value="">All skills</NativeSelectOption>
          {skills.data?.map((skill) => (
            <NativeSelectOption key={skill.id} value={skill.id}>
              {skill.name}
            </NativeSelectOption>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label="Level"
          value={filters.difficulty}
          onChange={(event) =>
            setFilters({
              ...filters,
              difficulty: event.target.value as CatalogueFilters["difficulty"],
            })
          }
        >
          <NativeSelectOption value="">All levels</NativeSelectOption>
          <NativeSelectOption value="beginner">Beginner</NativeSelectOption>
          <NativeSelectOption value="intermediate">Intermediate</NativeSelectOption>
          <NativeSelectOption value="advanced">Advanced</NativeSelectOption>
        </NativeSelect>
      </div>
      {modules.isPending && <LoadingRows rows={2} />}
      {modules.isError && <ErrorState error={modules.error} onRetry={() => modules.refetch()} />}
      {modules.data &&
        (modules.data.length > 0 ? (
          <>
            <p role="status" className="sr-only">
              {modules.data.length === 1 ? "1 module" : `${modules.data.length} modules`}
            </p>
            <ModuleRows modules={modules.data} />
          </>
        ) : filtered ? (
          <EmptyState
            icon={BookOpen}
            title="No modules match"
            action={
              <Button
                variant="outline"
                onClick={() => {
                  setText("");
                  setFilters(NO_FILTERS);
                }}
              >
                Show all modules
              </Button>
            }
          >
            Try other words, or another skill or level.
          </EmptyState>
        ) : (
          <EmptyState icon={BookOpen} title="No modules yet">
            Modules appear here once they are published.
          </EmptyState>
        ))}
    </Section>
  );
}
