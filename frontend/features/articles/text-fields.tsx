"use client";

import { Eye, PencilLine } from "lucide-react";
import { type Control, type UseFormReturn, useWatch } from "react-hook-form";

import { Markdown } from "@/components/markdown";
import { TagsField } from "@/components/tags-field";
import { Field, FieldDescription, FieldError, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";

import type { Values } from "./article-form";

// Each field is a component of its own. They are then registered in the order of the page, and the
// first one with a problem gets the focus.
type Props = {
  form: UseFormReturn<Values>;
  /** While the article is saved, so that no letter gets lost. */
  readOnly: boolean;
};

export function TitleField({ form, readOnly }: Props) {
  const error = form.formState.errors.title;
  return (
    <Field data-invalid={!!error}>
      <FieldLabel htmlFor="article-title">Title</FieldLabel>
      <Input
        id="article-title"
        readOnly={readOnly}
        aria-invalid={!!error}
        aria-describedby="article-title-help article-title-error"
        {...form.register("title")}
      />
      <FieldDescription id="article-title-help">
        The problem in a few words, as a colleague would search for it.
      </FieldDescription>
      <FieldError id="article-title-error" errors={[error]} />
    </Field>
  );
}

export function ArticleTagsField({ form, readOnly }: Props) {
  const error = form.formState.errors.tags;
  return (
    <TagsField id="article-tags" error={error} readOnly={readOnly} {...form.register("tags")} />
  );
}

export function SummaryField({ form, readOnly }: Props) {
  const error = form.formState.errors.summary;
  return (
    <Field data-invalid={!!error}>
      <FieldLabel htmlFor="article-summary">Summary</FieldLabel>
      <Textarea
        id="article-summary"
        rows={3}
        className="max-h-60"
        readOnly={readOnly}
        aria-invalid={!!error}
        aria-describedby="article-summary-help article-summary-error"
        {...form.register("summary")}
      />
      <FieldDescription id="article-summary-help">
        One or two sentences: which problem this solves, and when to use it. Up to 500 characters.
      </FieldDescription>
      <FieldError id="article-summary-error" errors={[error]} />
    </Field>
  );
}

/** Only for a new version. Reviewers read it first, and readers see it in the version history. */
export function ChangeSummaryField({ form, readOnly }: Props) {
  const error = form.formState.errors.change_summary;
  return (
    <Field data-invalid={!!error}>
      <FieldLabel htmlFor="article-change">What is different in this version</FieldLabel>
      <Textarea
        id="article-change"
        rows={2}
        className="max-h-60"
        readOnly={readOnly}
        aria-invalid={!!error}
        aria-describedby="article-change-help article-change-error"
        {...form.register("change_summary")}
      />
      <FieldDescription id="article-change-help">
        For example “New command for release 2.4”. Everyone who can read the article sees it in the
        version history. Up to 500 characters.
      </FieldDescription>
      <FieldError id="article-change-error" errors={[error]} />
    </Field>
  );
}

export type BodyTab = "write" | "preview";

export function BodyField({
  form,
  readOnly,
  tab,
  onTab,
}: Props & { tab: BodyTab; onTab: (tab: BodyTab) => void }) {
  const error = form.formState.errors.body_markdown;
  return (
    <Field data-invalid={!!error}>
      <FieldLabel htmlFor="article-body">Article text</FieldLabel>
      <Tabs value={tab} onValueChange={(next) => onTab(next as BodyTab)}>
        <TabsList aria-label="Write or preview">
          <TabsTrigger value="write">
            <PencilLine aria-hidden /> Write
          </TabsTrigger>
          <TabsTrigger value="preview">
            <Eye aria-hidden /> Preview
          </TabsTrigger>
        </TabsList>
        {/* Stays on the page while hidden, so undo and the cursor survive a preview. */}
        <TabsContent value="write" forceMount hidden={tab !== "write"} tabIndex={-1}>
          <Textarea
            id="article-body"
            rows={16}
            className="max-h-[70dvh]"
            readOnly={readOnly}
            aria-invalid={!!error}
            aria-describedby="article-body-help article-body-error"
            {...form.register("body_markdown")}
          />
        </TabsContent>
        <TabsContent value="preview">
          <Preview control={form.control} />
        </TabsContent>
      </Tabs>
      <FieldDescription id="article-body-help">
        Markdown supported: ## for a heading, - for a list, ** before and after bold text, and three
        backticks (```) on the lines before and after code. Up to 20,000 characters.
      </FieldDescription>
      <FieldError id="article-body-error" errors={[error]} />
    </Field>
  );
}

function Preview({ control }: { control: Control<Values> }) {
  const text = useWatch({ control, name: "body_markdown" });
  return (
    <div className="min-h-40 rounded-lg border bg-card p-4">
      {text.trim() ? (
        <Markdown article>{text}</Markdown>
      ) : (
        <p className="text-sm text-muted-foreground">
          Nothing to show yet. Write the article first.
        </p>
      )}
    </div>
  );
}
