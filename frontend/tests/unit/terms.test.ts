import { expect, test } from "vitest";

import { markTerms, termsOf } from "@/lib/terms";

test.each([
  ["My pipeline failed with CI-E221. What now?", ["pipeline", "failed", "CI-E221"]],
  ["Why does the API return 401?", ["return", "401"]],
  ["git push --force-with-lease is refused", ["push", "--force-with-lease", "refused"]],
  ["Run `git reset --soft HEAD~1` please", ["git reset --soft HEAD~1"]],
  ["How do I undo that follow-up?", ["undo", "follow"]],
])("the terms of %j", (question, terms) => {
  expect(termsOf(question)).toEqual(terms);
});

test("terms are marked as whole words, ignoring case, the longest first", () => {
  const parts = markTerms("See CI-E221, not CI-E2210. Pipeline pipelines.", [
    "E221",
    "CI-E221",
    "pipeline",
  ]);
  expect(parts.filter((part) => part.marked).map((part) => part.text)).toEqual([
    "CI-E221",
    "Pipeline",
  ]);
  expect(parts.map((part) => part.text).join("")).toBe(
    "See CI-E221, not CI-E2210. Pipeline pipelines.",
  );
});

test("text without terms stays one part", () => {
  expect(markTerms("Nothing here", [])).toEqual([{ text: "Nothing here", marked: false }]);
});
