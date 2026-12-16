"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { SendHorizontal } from "lucide-react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { FieldError } from "@/components/ui/field";
import { Textarea } from "@/components/ui/textarea";

const MAX_LENGTH = 4000;
const schema = z.object({
  content: z
    .string()
    .trim()
    .min(1, "Write a question first")
    .max(MAX_LENGTH, `Keep the question under ${MAX_LENGTH} characters`),
});
type Values = z.infer<typeof schema>;

export function Composer({
  onSend,
  busy,
}: {
  onSend: (content: string) => Promise<boolean>;
  busy: boolean;
}) {
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { content: "" } });
  const error = form.formState.errors.content;

  const submit = form.handleSubmit(async ({ content }) => {
    if (busy) return;
    if (await onSend(content)) form.reset();
  });

  return (
    <form
      onSubmit={submit}
      className="rounded-xl border bg-card p-2 shadow-xs focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/30"
    >
      <label htmlFor="question" className="sr-only">
        Write your question
      </label>
      <Textarea
        id="question"
        rows={2}
        placeholder="Ask about a tool, a process or a problem you are stuck on"
        aria-invalid={!!error}
        aria-describedby="question-help question-error"
        className="max-h-60 min-h-14 resize-none border-0 bg-transparent text-base shadow-none focus-visible:ring-0 md:text-[0.95rem]"
        {...form.register("content")}
        onKeyDown={(event) => {
          if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault();
            void submit();
          }
        }}
      />
      <div className="flex items-center justify-between gap-3 px-1 pt-1">
        <div className="min-w-0 pl-1.5">
          <FieldError id="question-error" errors={[error]} />
          {!error && (
            <p id="question-help" className="text-xs text-muted-foreground">
              Do not include passwords or customer data.
            </p>
          )}
        </div>
        <Button type="submit" disabled={busy}>
          <SendHorizontal aria-hidden /> Ask
        </Button>
      </div>
    </form>
  );
}
