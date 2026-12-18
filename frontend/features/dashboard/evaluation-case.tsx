"use client";

import { Copy, FlaskConical, ShieldAlert } from "lucide-react";
import { useId, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";

type Case = { id: string; question: string; file: string; words: string };

/** In the format of data/evaluation/questions.json. No file: no document answers the question. */
export function caseAsText({ id, question, file, words }: Case): string {
  const mustMention = words
    .split(",")
    .map((word) => word.trim())
    .filter(Boolean);
  return JSON.stringify(
    {
      id: `reported-${id.slice(0, 8)}`,
      question: question.trim(),
      expected: file.trim() || null,
      ...(mustMention.length > 0 && { must_mention: mustMention }),
    },
    null,
    2,
  );
}

/**
 * Prepares a reported question for the evaluation set, the fixed questions that the AI is checked
 * with. A person adds it to the file by hand, so nothing leaves this page by itself.
 */
export function EvaluationCase({ id, question: reported }: { id: string; question: string }) {
  const [question, setQuestion] = useState(reported);
  const [file, setFile] = useState("");
  const [words, setWords] = useState("");
  const field = useId();
  const text = caseAsText({ id, question, file, words });
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button variant="ghost">
          <FlaskConical aria-hidden /> Use as a test question
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto p-5 sm:max-w-xl">
        <DialogHeader>
          <DialogTitle className="text-lg">Use as a test question</DialogTitle>
          <DialogDescription>
            The AI is checked with a fixed set of questions before each change. Prepare this one
            here, copy it, and give it to a developer, who adds it to the set.
          </DialogDescription>
        </DialogHeader>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            // Browsers without access to the clipboard: the text below can still be selected.
            const copied =
              navigator.clipboard?.writeText(text) ?? Promise.reject(new Error("No clipboard"));
            void copied.then(
              () => toast.success("Test question copied"),
              () => toast.error("It could not be copied. Select the text below and copy it."),
            );
          }}
        >
          <FieldGroup className="gap-4">
            <p
              role="note"
              className="flex items-start gap-1.5 rounded-lg bg-warning-soft p-3 text-sm text-warning"
            >
              <ShieldAlert aria-hidden className="mt-0.5 size-4 shrink-0" />
              <span>
                First remove names, customers and everything else that is private. The set is saved
                with the program, where every developer can read it.
              </span>
            </p>
            <Field>
              <FieldLabel htmlFor={`${field}-question`}>Question</FieldLabel>
              <Textarea
                id={`${field}-question`}
                required
                rows={3}
                className="max-h-60"
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor={`${field}-file`}>Document with the right answer</FieldLabel>
              <Input
                id={`${field}-file`}
                placeholder="git-workflow.md"
                aria-describedby={`${field}-file-help`}
                value={file}
                onChange={(event) => setFile(event.target.value)}
              />
              <FieldDescription id={`${field}-file-help`}>
                The name of its file. Leave it empty if no document answers the question: the AI
                must then say so.
              </FieldDescription>
            </Field>
            <Field>
              <FieldLabel htmlFor={`${field}-words`}>Words that the answer must contain</FieldLabel>
              <Input
                id={`${field}-words`}
                aria-describedby={`${field}-words-help`}
                value={words}
                onChange={(event) => setWords(event.target.value)}
              />
              <FieldDescription id={`${field}-words-help`}>
                Optional, with commas between them. For example a command or an error code.
              </FieldDescription>
            </Field>
            <pre
              role="region"
              aria-label="The test question as it is copied"
              // Scrolls when it is long, which needs the keyboard too.
              tabIndex={0}
              className="max-h-48 overflow-auto rounded-lg border bg-muted p-3 text-xs wrap-break-word whitespace-pre-wrap outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
            >
              {text}
            </pre>
            <div className="flex justify-end">
              <Button type="submit">
                <Copy aria-hidden /> Copy test question
              </Button>
            </div>
          </FieldGroup>
        </form>
      </DialogContent>
    </Dialog>
  );
}
