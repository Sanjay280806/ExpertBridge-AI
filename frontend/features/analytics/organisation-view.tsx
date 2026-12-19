"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useId, useState } from "react";

import { ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { Field, FieldLabel } from "@/components/ui/field";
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
import { Columns, Section } from "@/features/dashboard/section";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/format";
import type { AdminTeam, Measure, OrganisationAnalytics } from "@/types/api";

import { BarChart } from "./bar-chart";

const PERIODS = { "30d": "Last 30 days", "90d": "Last 90 days", "365d": "Last 12 months" };

function shown(measure: Measure): string {
  if (measure.hidden) return "Hidden";
  if (measure.value === null) return "—";
  if (measure.unit === "%") return `${measure.value}%`;
  if (measure.unit === "hours") return `${measure.value} h`;
  if (measure.unit === "points") return `${measure.value > 0 ? "+" : ""}${measure.value}`;
  return String(measure.value);
}

function detail(measure: Measure, minGroup: number): string {
  if (measure.hidden) return `Fewer than ${minGroup} records, so it is not shown.`;
  const parts: string[] = [];
  if (measure.numerator != null && measure.denominator != null) {
    parts.push(`${measure.numerator} of ${measure.denominator}`);
  } else if (measure.denominator != null) {
    parts.push(`from ${measure.denominator}`);
  }
  if (measure.share_rated != null) parts.push(`${measure.share_rated}% of answers rated`);
  if (measure.average_quiz_score != null) parts.push(`quiz average ${measure.average_quiz_score}%`);
  return parts.join(" · ");
}

/** Organisation figures (slice 6.9): totals and rates only, never a ranking of people. */
export function OrganisationView() {
  const user = useCurrentUser();
  const admin = user.permissions.includes("analytics.view");
  const [period, setPeriod] = useState<keyof typeof PERIODS>("30d");
  const [team, setTeam] = useState("");
  const ids = { period: useId(), team: useId() };
  const teams = useQuery({
    queryKey: ["people", "teams"],
    queryFn: () => api<AdminTeam[]>("/admin/teams"),
    enabled: admin && user.permissions.includes("users.manage"),
  });
  const params = new URLSearchParams({ period });
  if (team) params.set("team_id", team);
  const figures = useQuery({
    queryKey: ["analytics", "organisation", period, team],
    queryFn: () => api<OrganisationAnalytics>(`/analytics/organisation?${params}`),
    placeholderData: keepPreviousData,
  });
  const data = figures.data;
  return (
    <>
      <PageHeader
        title={data?.team ? `Figures for ${data.team.name}` : "Organisation figures"}
        description="Totals, rates and medians from stored records. Small groups are hidden, and no person is ranked or scored. Definitions are in docs/analytics.md."
      />
      <form
        aria-label="Choose the figures"
        className="mb-6 flex flex-wrap gap-3"
        onSubmit={(event) => event.preventDefault()}
      >
        <Field className="w-48">
          <FieldLabel htmlFor={ids.period}>Period</FieldLabel>
          <NativeSelect
            id={ids.period}
            value={period}
            onChange={(event) => setPeriod(event.target.value as keyof typeof PERIODS)}
          >
            {Object.entries(PERIODS).map(([value, label]) => (
              <NativeSelectOption key={value} value={value}>
                {label}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        {admin && !!teams.data?.length && (
          <Field className="w-56">
            <FieldLabel htmlFor={ids.team}>Team</FieldLabel>
            <NativeSelect
              id={ids.team}
              value={team}
              onChange={(event) => setTeam(event.target.value)}
            >
              <NativeSelectOption value="">Everyone</NativeSelectOption>
              {teams.data.map((item) => (
                <NativeSelectOption key={item.id} value={item.id}>
                  {item.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
        )}
      </form>
      {figures.isPending && <LoadingRows rows={6} />}
      {figures.isError && <ErrorState error={figures.error} onRetry={() => figures.refetch()} />}
      {data && (
        <div className="space-y-10">
          <Section title="Measures" description={`Since ${formatDate(data.since)}.`}>
            <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {data.measures.map((measure) => (
                <div key={measure.key} className="rounded-xl border bg-card p-4">
                  <dt className="text-sm text-muted-foreground">{measure.label}</dt>
                  <dd className="mt-1 text-2xl font-semibold tabular-nums">{shown(measure)}</dd>
                  <dd className="mt-1 text-xs text-muted-foreground">
                    {detail(measure, data.min_group)}
                  </dd>
                </div>
              ))}
            </dl>
          </Section>
          <Columns>
            <Section title="Questions to the AI">
              <BarChart
                title="Questions per week"
                unit="questions"
                data={data.weekly.map((week) => ({
                  label: formatDate(week.week),
                  value: week.questions,
                }))}
              />
            </Section>
            <Section title="Escalations">
              <BarChart
                title="Tickets sent per week"
                unit="tickets"
                data={data.weekly.map((week) => ({
                  label: formatDate(week.week),
                  value: week.escalations,
                }))}
              />
            </Section>
          </Columns>
          <Columns>
            <Section title="AI feedback">
              <BarChart
                title="Answers rated helpful per week"
                unit="ratings"
                data={data.weekly.map((week) => ({
                  label: formatDate(week.week),
                  value: week.helpful,
                }))}
              />
              <p className="mt-2 text-xs text-muted-foreground">
                Not helpful in the period:{" "}
                {data.weekly.reduce((sum, week) => sum + week.not_helpful, 0)}
              </p>
            </Section>
            <Section
              title="Unresolved tickets"
              description={`${data.unresolved.count} open now, by how long they have waited.`}
            >
              <BarChart
                title="Open tickets by age"
                unit="tickets"
                data={data.unresolved.by_age.map((item) => ({
                  label: item.age,
                  value: item.tickets,
                }))}
              />
            </Section>
          </Columns>
          <Columns>
            <Section title="Articles">
              <dl className="grid grid-cols-3 gap-3 text-sm">
                {data.articles.uses.map((use) => (
                  <div key={use.kind}>
                    <dt className="text-muted-foreground">
                      {use.kind === "cited" ? "Cited by the AI" : "Opened"}
                    </dt>
                    <dd className="text-lg font-semibold tabular-nums">{use.count}</dd>
                  </div>
                ))}
                <div>
                  <dt className="text-muted-foreground">Rated helpful</dt>
                  <dd className="text-lg font-semibold tabular-nums">
                    {data.articles.helpful.hidden
                      ? "Hidden"
                      : `${data.articles.helpful.value ?? "—"}%`}
                  </dd>
                </div>
              </dl>
            </Section>
            {data.ingestion && (
              <Section title="Documents">
                <ul className="divide-y rounded-xl border bg-card text-sm">
                  {data.ingestion.by_status.map((item) => (
                    <li key={item.status} className="flex justify-between px-4 py-2">
                      <span>{item.status}</span>
                      <span className="tabular-nums">{item.documents}</span>
                    </li>
                  ))}
                </ul>
              </Section>
            )}
          </Columns>
          <Section
            title="AI answers by model and prompt"
            description="Ratings, reports and mentors' review verdicts for each model and prompt version."
          >
            {data.ai_quality.length === 0 ? (
              <p className="text-sm text-muted-foreground">No AI answers in this period.</p>
            ) : (
              <div className="overflow-x-auto rounded-xl border bg-card">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Model</TableHead>
                      <TableHead>Prompt</TableHead>
                      <TableHead className="text-right">Answers</TableHead>
                      <TableHead className="text-right">Helpful</TableHead>
                      <TableHead className="text-right">Reports</TableHead>
                      <TableHead>Reviews</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {data.ai_quality.map((row) => (
                      <TableRow key={`${row.provider}-${row.model}-${row.prompt_version}`}>
                        <TableCell>
                          {row.model ?? "—"}
                          <span className="block text-xs text-muted-foreground">
                            {row.provider}
                          </span>
                        </TableCell>
                        <TableCell>{row.prompt_version ?? "—"}</TableCell>
                        <TableCell className="text-right tabular-nums">{row.answers}</TableCell>
                        <TableCell className="text-right tabular-nums">
                          {row.helpful_rate === null ? "Hidden" : `${row.helpful_rate}%`}
                        </TableCell>
                        <TableCell className="text-right tabular-nums">{row.reports}</TableCell>
                        <TableCell className="text-sm">
                          {Object.entries(row.verdicts)
                            .map(([verdict, n]) => `${verdict.replaceAll("_", " ")} ${n}`)
                            .join(", ") || "—"}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </Section>
        </div>
      )}
    </>
  );
}
