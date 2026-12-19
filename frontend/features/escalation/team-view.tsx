"use client";

import { UsersRound } from "lucide-react";

import { EmptyState, ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Section } from "@/features/dashboard/section";
import type { TeamLeadView } from "@/types/api";

import { useEscalationChange, useTeamLead } from "./queries";
import { RulesSection } from "./rules-section";

/** A team lead's page (slice 6.4): mentors for the team's juniors and rules for its mentors. */
export function TeamView() {
  const team = useTeamLead();
  return (
    <>
      <PageHeader
        title={team.data ? `My team: ${team.data.team.name}` : "My team"}
        description="Choose mentors for the juniors of your team, and send tickets to the mentors of your team. Administrators allow this and can see every change."
      />
      {team.isPending && <LoadingRows rows={3} />}
      {team.isError && <ErrorState error={team.error} onRetry={() => team.refetch()} />}
      {team.data && (
        <div className="space-y-10">
          <Members view={team.data} />
          <RulesSection
            categories={team.data.categories}
            mentors={team.data.mentors.filter((mentor) => mentor.in_team)}
            description="Tried in order, after the mentor the employee asked for. You see and change only the rules for mentors of your team."
          />
        </div>
      )}
    </>
  );
}

function Members({ view }: { view: TeamLeadView }) {
  const change = useEscalationChange<{ mentor_user_id: string | null }>("Mentor saved");
  return (
    <Section title="Juniors and their mentors" description="Both people are told of a change.">
      {change.error ? <ErrorState error={change.error} /> : null}
      {view.members.length === 0 ? (
        <EmptyState icon={UsersRound} title="No juniors in your team">
          An administrator places people in teams on the People page.
        </EmptyState>
      ) : (
        <ul className="divide-y rounded-xl border bg-card">
          {view.members.map((member) => (
            <li key={member.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
              <div className="min-w-0 flex-1">
                <p className="font-medium">{member.name}</p>
                {member.job_title && (
                  <p className="text-sm text-muted-foreground">{member.job_title}</p>
                )}
              </div>
              <NativeSelect
                aria-label={`Mentor of ${member.name}`}
                value={member.mentor?.id ?? ""}
                disabled={change.isPending}
                onChange={(event) =>
                  change.mutate({
                    path: `/team/members/${member.id}/mentor`,
                    method: "PUT",
                    body: { mentor_user_id: event.target.value || null },
                  })
                }
              >
                <NativeSelectOption value="">No mentor</NativeSelectOption>
                {view.mentors.map((mentor) => (
                  <NativeSelectOption key={mentor.id} value={mentor.id}>
                    {mentor.in_team ? mentor.name : `${mentor.name} (other team)`}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}
