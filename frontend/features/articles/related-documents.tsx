"use client";

import { ChevronDown, FileText, X } from "lucide-react";
import { useDeferredValue, useState } from "react";
import { type Control, useController } from "react-hook-form";

import { ErrorState, LoadMore } from "@/components/states";
import { Button } from "@/components/ui/button";
import {
  Field,
  FieldDescription,
  FieldError,
  FieldLabel,
  FieldLegend,
  FieldSet,
} from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";
import type { RelatedDocument } from "@/types/api";

import { MAX_DOCUMENTS, type Values } from "./article-form";
import { useArticleDocuments } from "./queries";

const OPEN_ID = "article-documents-open";
const removeId = ({ id }: RelatedDocument) => `article-document-${id}-remove`;

/** The documents that go with an article. They are only asked for when the writer opens the list. */
export function RelatedDocumentsField({
  control,
  disabled,
}: {
  control: Control<Values>;
  disabled: boolean;
}) {
  const {
    field: { value: chosen, onChange, ref },
    fieldState,
  } = useController({ control, name: "related_documents" });
  const [isOpen, setIsOpen] = useState(false);

  function remove(index: number) {
    const next = chosen[index + 1] ?? chosen[index - 1];
    onChange(chosen.filter((_, position) => position !== index));
    // The pressed button goes away, and people who use the keyboard must not lose their place.
    document.getElementById(next ? removeId(next) : OPEN_ID)?.focus();
  }

  return (
    <FieldSet
      disabled={disabled}
      aria-describedby="article-documents-help article-documents-error"
      className="min-w-0 gap-2"
    >
      <FieldLegend variant="label">Related documents (optional)</FieldLegend>
      <FieldDescription id="article-documents-help">
        Up to {MAX_DOCUMENTS} company documents that say more. Readers see only the ones that they
        may open.
      </FieldDescription>
      {chosen.length > 0 && (
        <ul aria-label="Chosen documents" className="divide-y rounded-lg border bg-card">
          {chosen.map((item, index) => (
            <li key={item.id} className="flex items-center gap-2 py-1.5 pr-1.5 pl-3 text-sm">
              <FileText aria-hidden className="size-4 shrink-0 text-muted-foreground" />
              <span className="min-w-0 flex-1 wrap-break-word">{item.title}</span>
              <Button
                id={removeId(item)}
                type="button"
                variant="ghost"
                size="sm"
                aria-label={`Remove ${item.title}`}
                onClick={() => remove(index)}
              >
                <X aria-hidden /> Remove
              </Button>
            </li>
          ))}
        </ul>
      )}
      <Button
        id={OPEN_ID}
        ref={ref}
        type="button"
        variant="outline"
        size="sm"
        className="w-fit"
        aria-expanded={isOpen}
        onClick={() => setIsOpen(!isOpen)}
      >
        Add documents
        <ChevronDown aria-hidden className={cn("transition-transform", isOpen && "rotate-180")} />
      </Button>
      {isOpen && <DocumentSearch chosen={chosen} onChange={onChange} />}
      <FieldError id="article-documents-error" errors={[fieldState.error]} />
    </FieldSet>
  );
}

type DocumentSearchProps = {
  chosen: RelatedDocument[];
  onChange: (chosen: RelatedDocument[]) => void;
};

function DocumentSearch({ chosen, onChange }: DocumentSearchProps) {
  const [typed, setTyped] = useState("");
  const search = useDeferredValue(typed.trim());
  const documents = useArticleDocuments(search);
  const found = documents.data?.pages.flatMap((page) => page.items) ?? [];
  const total = documents.data?.pages.at(-1)?.total ?? 0;
  const isFull = chosen.length >= MAX_DOCUMENTS;

  let status = `${total} ${total === 1 ? "document" : "documents"} found.`;
  if (documents.isPending) status = "Loading the documents…";
  else if (!documents.data) status = "";
  else if (total === 0) {
    status = search
      ? `No document matches “${search}”.`
      : "There are no documents that you may use yet.";
  } else if (isFull) {
    // There can be more, when the author and the owner do not see each other's documents.
    status = `An article can have up to ${MAX_DOCUMENTS} documents. Remove one to add another.`;
  }

  const toggle = (item: RelatedDocument, isChosen: boolean) =>
    onChange(isChosen ? chosen.filter(({ id }) => id !== item.id) : [...chosen, item]);

  return (
    <div className="space-y-2 rounded-lg border p-3">
      <Field>
        <FieldLabel htmlFor="article-documents-search">Search documents</FieldLabel>
        <Input
          id="article-documents-search"
          type="search"
          value={typed}
          maxLength={200}
          onChange={(event) => setTyped(event.target.value)}
          onKeyDown={(event) => {
            // The list follows what is typed, and Enter would save the whole article.
            if (event.key === "Enter") event.preventDefault();
          }}
        />
      </Field>
      <p role="status" className="text-sm wrap-break-word text-muted-foreground">
        {status}
      </p>
      {documents.isError && !documents.data && (
        <ErrorState error={documents.error} onRetry={() => documents.refetch()} />
      )}
      {found.length > 0 && (
        <ul aria-label="Documents found" className="max-h-72 overflow-y-auto">
          {found.map((item) => {
            const isChosen = chosen.some(({ id }) => id === item.id);
            return (
              <li key={item.id}>
                <label className="flex items-start gap-2 rounded px-1 py-1.5 text-sm hover:bg-muted">
                  <input
                    type="checkbox"
                    className="mt-0.5 size-4 shrink-0 accent-primary"
                    checked={isChosen}
                    disabled={isFull && !isChosen}
                    onChange={() => toggle(item, isChosen)}
                  />
                  <span className="min-w-0 wrap-break-word">{item.title}</span>
                </label>
              </li>
            );
          })}
        </ul>
      )}
      <LoadMore list={documents} label="Show more documents" />
    </div>
  );
}
