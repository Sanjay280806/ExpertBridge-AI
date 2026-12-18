"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Send } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type KeyboardEvent, useEffect, useMemo, useState } from "react";
import { type Control, useForm, useWatch } from "react-hook-form";
import { toast } from "sonner";

import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { FieldGroup } from "@/components/ui/field";
import { useCurrentUser } from "@/features/auth/session";
import { ApiError } from "@/lib/api";
import type { AccessScope, Article, Ticket } from "@/types/api";

import { fieldOf, schemaFor, toInput, type Values, valuesOf } from "./article-form";
import { CategoryField, Origin, OwnerField, ReadersField } from "./detail-fields";
import { useArticleFormOptions, useSaveArticle, useSubmitArticle } from "./queries";
import { RelatedDocumentsField } from "./related-documents";
import { SaveProblem, SubmitProblem } from "./save-problems";
import { PrivacyReminder } from "./shared";
import {
  ArticleTagsField,
  BodyField,
  type BodyTab,
  ChangeSummaryField,
  SummaryField,
  TitleField,
} from "./text-fields";

type Props = {
  start: Values;
  /** The article to change. Without it, the first save writes a new one. */
  article?: Article;
  /** The approved article that the first save writes a new version of. */
  versionOf?: Article;
  /** The ticket that a new article is written from, as it is now. */
  ticket?: Ticket;
  /** Where "Cancel" goes. */
  backHref: string;
};

/** Asks the browser to warn before the tab is closed or loaded again. */
function useWarnBeforeLeaving(hasChanges: boolean) {
  useEffect(() => {
    if (!hasChanges) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [hasChanges]);
}

/** Enter saves, as in every form. But on a tick box people expect a tick, not to leave the page. */
function ignoreEnterOnTick(event: KeyboardEvent<HTMLFormElement>) {
  const { target } = event;
  if (event.key === "Enter" && target instanceof HTMLInputElement && target.type === "checkbox") {
    event.preventDefault();
  }
}

export function ArticleEditor({ start, article, versionOf, ticket, backHref }: Props) {
  const router = useRouter();
  const user = useCurrentUser();
  const options = useArticleFormOptions();
  const save = useSaveArticle();
  const submit = useSubmitArticle();
  // Set by the first save. From then on the same article is changed, so trying again after a
  // failed submission never writes a second one.
  const [saved, setSaved] = useState(article);
  const [tab, setTab] = useState<BodyTab>("write");
  // What the form shows besides its own fields, such as a category that was closed.
  const known = saved ?? versionOf;
  const isNewVersion = Boolean(versionOf ?? article?.is_new_version);
  const schema = useMemo(() => schemaFor(known, isNewVersion), [known, isNewVersion]);
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: start });
  const { isDirty, isSubmitting } = form.formState;
  useWarnBeforeLeaving(isDirty);
  // From the first request until it failed or the page changed, also after `form.reset`. Nothing
  // that is typed in between would be saved.
  const [isOnItsWay, setIsOnItsWay] = useState(false);
  const isLocked = isSubmitting || isOnItsWay;

  const author = known?.author ?? user;
  const ownerId = useWatch({ control: form.control, name: "owner_user_id" });
  // The author always keeps the article, but an owner who chooses somebody else loses it.
  const isGivenAway = author.id !== user.id && ownerId !== user.id;

  async function send(values: Values, withSubmit: boolean) {
    setIsOnItsWay(true);
    save.reset();
    submit.reset();
    let current = saved;
    if (!current || isDirty) {
      try {
        current = await save.mutateAsync({
          input: toInput(values),
          saved: current,
          versionOf,
          ticketId: ticket?.id ?? null,
        });
      } catch (error) {
        // The message is shown below, and the text stays in the form.
        const problems = error instanceof ApiError ? error.details : [];
        for (const { field, message } of problems) {
          const name = fieldOf(field);
          if (name) form.setError(name, { message });
          if (name === "body_markdown") setTab("write");
        }
        setIsOnItsWay(false);
        return;
      }
      setSaved(current);
      // The form goes on from the saved copy, for example with the tags as the API writes them.
      form.reset(valuesOf(current));
      if (!withSubmit) toast.success("Draft saved");
    }
    if (withSubmit) {
      const sent = await submit.mutateAsync(current).catch(() => null); // Shown below.
      if (!sent) {
        setIsOnItsWay(false);
        return;
      }
    }
    router.push(isGivenAway ? "/articles" : `/articles/${current.id}`);
  }

  const onSubmit = (withSubmit: boolean) =>
    form.handleSubmit(
      (values) => send(values, withSubmit),
      (problems) => {
        // A problem in the text must be visible, also when the preview was open.
        if (problems.body_markdown) setTab("write");
      },
    );

  const text = { form, readOnly: isLocked };
  const choice = { control: form.control, disabled: isLocked };
  return (
    <form
      noValidate
      aria-label="Article"
      className="max-w-3xl"
      onSubmit={onSubmit(false)}
      onKeyDown={ignoreEnterOnTick}
    >
      <FieldGroup>
        <Reminder control={form.control} />
        {options.isLoadingError && (
          <div className="space-y-2 text-sm">
            <p>The lists of categories, teams and people could not be loaded.</p>
            <ErrorState error={options.error} onRetry={() => options.refetch()} />
          </div>
        )}
        <TitleField {...text} />
        <div className="grid gap-5 sm:grid-cols-2">
          <CategoryField
            {...choice}
            offered={options.data?.categories}
            current={(known ? known.category : ticket?.category) ?? null}
          />
          <ArticleTagsField {...text} />
        </div>
        <SummaryField {...text} />
        <BodyField {...text} tab={tab} onTab={setTab} />
        <RelatedDocumentsField {...choice} />
        <ReadersField
          {...choice}
          options={options.data}
          hasFailed={options.isLoadingError}
          people={known?.access.people ?? 0}
        />
        <OwnerField
          {...choice}
          offered={options.data?.owners}
          current={known?.owner ?? null}
          author={author}
          isGivenAway={isGivenAway}
        />
        <Origin author={author} ticket={known?.source_ticket ?? ticket ?? null} />
        {isNewVersion && <ChangeSummaryField {...text} />}

        {save.error ? (
          <SaveProblem error={save.error} saved={saved} versionOf={versionOf} ticket={ticket} />
        ) : null}
        {submit.error && saved ? <SubmitProblem error={submit.error} saved={saved} /> : null}

        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button asChild variant="ghost">
            <Link href={backHref}>Cancel</Link>
          </Button>
          <Button type="submit" variant="outline" disabled={isLocked}>
            {save.isPending ? "Saving…" : "Save draft"}
          </Button>
          {!isGivenAway && (
            <Button type="button" disabled={isLocked} onClick={onSubmit(true)}>
              <Send aria-hidden /> {submit.isPending ? "Sending…" : "Save and submit for review"}
            </Button>
          )}
        </div>
      </FieldGroup>
    </form>
  );
}

const READERS: Record<AccessScope, string> = {
  organisation: "Everyone in the company can read an approved article.",
  team: "The chosen teams can read an approved article. So can its author, its owner and reviewers.",
  restricted:
    "The chosen teams and roles can read an approved article. So can its author, its owner and reviewers.",
};

function Reminder({ control }: { control: Control<Values> }) {
  const { scope } = useWatch({ control, name: "access" });
  return (
    <PrivacyReminder>
      <strong>Remove names, customer data, passwords and other confidential details.</strong>{" "}
      {READERS[scope]}
    </PrivacyReminder>
  );
}
