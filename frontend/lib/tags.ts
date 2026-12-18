import { z } from "zod";

// Tags of tickets and articles, typed into one field with commas. The same limits as the API.
export const MAX_TAGS = 5;
const MAX_TAG_LENGTH = 30;

/** "Docker, #CI" becomes ["docker", "ci"]: lower case, without "#" and repeats. */
export function splitTags(text: string): string[] {
  const tags = text
    .split(/[,\n]/)
    .map((tag) => tag.trim().replace(/^#+/, "").trim().toLowerCase())
    .filter(Boolean);
  return [...new Set(tags)];
}

/** The field with tags in a form. */
export const tagsText = z.string().superRefine((text, context) => {
  const tags = splitTags(text);
  if (tags.length > MAX_TAGS) {
    context.addIssue({ code: "custom", message: `Use at most ${MAX_TAGS} tags` });
  } else if (tags.some((tag) => tag.length > MAX_TAG_LENGTH)) {
    context.addIssue({
      code: "custom",
      message: `Keep each tag within ${MAX_TAG_LENGTH} characters`,
    });
  }
});
