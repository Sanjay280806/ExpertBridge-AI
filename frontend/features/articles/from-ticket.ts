import type { Ticket } from "@/types/api";

import { EMPTY, type Values } from "./article-form";

/**
 * The first text of an article: the mentor's resolution and the latest correction of each reviewed
 * AI answer. An approved article can reach everyone in the company, so the employee's description,
 * the replies and the people on the ticket are not copied. The title and the tags are the
 * employee's own words, and the mentor's text can hold names too, so the page asks the author to
 * check all of them.
 */
export function articleFromTicket(ticket: Ticket): Values {
  const resolution = ticket.resolution_summary?.trim() ?? "";

  // Newest first, and only the latest review of an answer counts: a later "correct" also replaces
  // an earlier correction.
  const latest = new Map<string | null, string>();
  for (const review of ticket.answer_reviews) {
    if (!latest.has(review.message_id)) {
      latest.set(review.message_id, review.corrected_answer?.trim() ?? "");
    }
  }
  const corrections = [...latest.values()].filter((text) => text && text !== resolution);

  const sections = [
    ...(resolution ? [`## Solution\n\n${resolution}`] : []),
    ...corrections.map((text, index) => {
      const number = corrections.length > 1 ? ` ${index + 1}` : "";
      return `## Corrected answer${number}\n\n${text}`;
    }),
  ];
  return {
    ...EMPTY,
    title: ticket.title.trim(),
    body_markdown: sections.join("\n\n"),
    category_id: ticket.category?.id ?? "",
    tags: ticket.tags.join(", "),
  };
}
