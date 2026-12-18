import { roleNames } from "@/lib/format";
import type { Access, ArticleSummary } from "@/types/api";

const and = new Intl.ListFormat("en-GB", { type: "conjunction" });
const or = new Intl.ListFormat("en-GB", { type: "disjunction" });

type Sentences<T> = { everyone: T; nobody: T; some: (readers: string) => T };

/**
 * Says whom an article is for. `some` gets the readers in words, such as "the team Payments and
 * people with the role Senior mentor". Nobody is left when the only chosen team does not exist any
 * more. Each case needs a sentence of its own, so that none of them promises too much.
 */
export function forReaders<T>(access: Access, { everyone, nobody, some }: Sentences<T>): T {
  const { scope, teams, roles, people } = access;
  if (scope === "organisation") return everyone;
  const groups: string[] = [];
  if (teams.length > 0) {
    const names = and.format(teams.map(({ name }) => name));
    groups.push(teams.length === 1 ? `the team ${names}` : `the teams ${names}`);
  }
  if (roles.length > 0) {
    groups.push(`people with the role ${or.format(roles.map((role) => roleNames([role])))}`);
  }
  // Single people are only counted, and can only be chosen in the database.
  if (people > 0) groups.push(people === 1 ? "1 chosen person" : `${people} chosen people`);
  return groups.length > 0 ? some(and.format(groups)) : nobody;
}

/** The people who can change it: the author, and the owner when that is somebody else. */
export function writersOf({ author, owner }: ArticleSummary): string {
  return author.id === owner.id ? author.name : `${author.name} and ${owner.name}`;
}
