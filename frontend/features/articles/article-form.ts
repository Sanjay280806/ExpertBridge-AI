import { z } from "zod";

import { accessProblem, choiceOf, EVERYONE } from "@/features/knowledge/access-fields";
import { splitTags, tagsText } from "@/lib/tags";
import type { Article, ArticleInput } from "@/types/api";

export const MAX_DOCUMENTS = 10;

const access = z.object({
  scope: z.enum(["organisation", "team", "restricted"]),
  team_ids: z.array(z.string()),
  roles: z.array(z.string()),
});

// The same limits as the API.
const schema = z.object({
  title: z
    .string()
    .trim()
    .min(3, "Write a title of at least 3 characters")
    .max(200, "Keep the title within 200 characters"),
  summary: z
    .string()
    .trim()
    .min(10, "Write a summary of at least 10 characters")
    .max(500, "Keep the summary within 500 characters"),
  body_markdown: z
    .string()
    .trim()
    .min(20, "Write an article of at least 20 characters")
    .max(20_000, "Keep the article within 20,000 characters"),
  // An empty text is "No category" in one list, and the author in the other.
  category_id: z.string(),
  owner_user_id: z.string(),
  tags: tagsText,
  // With their titles, to show them. The list itself stops at the limit.
  related_documents: z.array(z.object({ id: z.string(), title: z.string() })),
  access,
  // Only asked for in a new version.
  change_summary: z.string(),
});

const changeSummary = z
  .string()
  .trim()
  .min(3, "Say in a few words what is different")
  .max(500, "Keep this within 500 characters");

/**
 * The checks for a new article, or for the saved one. How that is shared now is always accepted: it
 * can be for single people only, who are chosen in the database, or for a team that is gone by now.
 */
export function schemaFor(saved: Article | undefined, isNewVersion: boolean) {
  const known = saved && accessProblem(choiceOf(saved.access));
  return schema.extend({
    change_summary: isNewVersion ? changeSummary : z.string(),
    access: access.superRefine((choice, context) => {
      const message = accessProblem(choice);
      if (message && message !== known) context.addIssue({ code: "custom", message });
    }),
  });
}

/** An article as the editor holds it. */
export type Values = z.infer<typeof schema>;

export const EMPTY: Values = {
  title: "",
  summary: "",
  body_markdown: "",
  category_id: "",
  owner_user_id: "",
  tags: "",
  related_documents: [],
  access: EVERYONE,
  change_summary: "",
};

export function valuesOf(article: Article): Values {
  const { title, summary, body_markdown, category, author, owner } = article;
  return {
    title,
    summary,
    body_markdown,
    category_id: category?.id ?? "",
    owner_user_id: owner.id === author.id ? "" : owner.id,
    tags: article.tags.join(", "),
    related_documents: article.related_documents,
    access: choiceOf(article.access),
    change_summary: article.change_summary ?? "",
  };
}

/** An article as the API takes it. */
export function toInput(values: Values): ArticleInput {
  return {
    title: values.title,
    summary: values.summary,
    body_markdown: values.body_markdown,
    category_id: values.category_id || null,
    owner_user_id: values.owner_user_id || null,
    tags: splitTags(values.tags),
    related_source_ids: values.related_documents.map(({ id }) => id),
    access: values.access,
    change_summary: values.change_summary || null,
  };
}

/** Whether an article holds exactly this. The API tidies the title and the order of lists. */
export function isSaved(input: ArticleInput, article: Article): boolean {
  const comparable = ({ title, tags, related_source_ids, access, ...rest }: ArticleInput) =>
    JSON.stringify([
      title.split(/\s+/).join(" "),
      tags.toSorted(),
      related_source_ids.toSorted(),
      [access.scope, access.team_ids.toSorted(), access.roles.toSorted()],
      rest,
    ]);
  return comparable(input) === comparable(toInput(valuesOf(article)));
}

/** Where the form shows a problem that the API found, such as "tags.0" or "access.team_ids". */
export function fieldOf(name: string): keyof Values | null {
  const [field] = name.split(".");
  if (field === "related_source_ids") return "related_documents";
  return Object.hasOwn(schema.shape, field) ? (field as keyof Values) : null;
}
