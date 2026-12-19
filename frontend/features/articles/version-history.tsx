"use client";

import { FilePen } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { ErrorState, LoadingRows } from "@/components/states";
import { formatDateTime } from "@/lib/format";
import type { Article, ArticleVersion } from "@/types/api";

import { useArticleVersions } from "./queries";
import { ArticleStatusBadge } from "./shared";

const LINK = "font-medium text-primary underline underline-offset-3";

/** On a new version: what it changes, and what stays in use until it is approved. */
export function NewVersionNote({ article }: { article: Article }) {
  if (!article.is_new_version) return null;
  return (
    <section
      aria-label="About this version"
      className="space-y-2 rounded-xl border border-ai/20 bg-ai-soft p-4 text-sm"
    >
      <p>
        <strong>This is a new version.</strong> Readers and the AI keep{" "}
        {article.revises ? (
          <Link href={`/articles/${article.revises.id}`} className={LINK}>
            the approved article
          </Link>
        ) : (
          "the approved article"
        )}{" "}
        until a reviewer approves this one.
        {article.revises?.status === "archived" &&
          " That article is archived now, so it has to be restored before this version can be used."}
      </p>
      {article.change_summary && (
        <p className="wrap-break-word whitespace-pre-wrap">
          <span className="font-medium">What is different:</span> {article.change_summary}
        </p>
      )}
    </section>
  );
}

/** On an approved article, for the people who write and review it. */
export function NextVersion({ article }: { article: Article }) {
  const next = article.next_version;
  if (!next) return null;
  return (
    <section
      aria-label="New version"
      className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl border bg-card p-4 text-sm"
    >
      <FilePen aria-hidden className="size-4 shrink-0" />
      <p className="min-w-0 flex-1 basis-48">
        There is a new version of this article.{" "}
        <Link href={`/articles/${next.id}`} className={LINK}>
          Open version {next.version}
        </Link>
      </p>
      <ArticleStatusBadge status={next.status} isSentBack={next.changes_requested} />
    </section>
  );
}

/** Every approved version. Only read when somebody opens it. */
export function VersionHistory({ article }: { article: Article }) {
  const [isOpen, setIsOpen] = useState(false);
  return (
    <details
      className="rounded-xl border bg-card px-4 py-3 text-sm"
      onToggle={(event) => setIsOpen(event.currentTarget.open)}
    >
      <summary className="cursor-pointer font-medium">Version history</summary>
      {isOpen && <Versions id={article.id} />}
    </details>
  );
}

function Versions({ id }: { id: string }) {
  const versions = useArticleVersions(id);
  if (versions.isPending) return <LoadingRows rows={2} />;
  if (!versions.data) {
    return <ErrorState error={versions.error} onRetry={() => versions.refetch()} />;
  }
  return (
    <ol aria-label="Versions" className="mt-3 divide-y border-t">
      {versions.data.map((version, index) => (
        <li key={version.version} className="py-3 last:pb-0">
          <VersionRow version={version} isCurrent={index === 0} />
        </li>
      ))}
    </ol>
  );
}

function VersionRow({ version, isCurrent }: { version: ArticleVersion; isCurrent: boolean }) {
  return (
    <>
      <p className="flex flex-wrap items-baseline gap-x-2">
        <span className="font-semibold">Version {version.version}</span>
        {isCurrent && <span className="text-success">The current one</span>}
        <time dateTime={version.approved_at} className="ml-auto text-xs text-muted-foreground">
          {formatDateTime(version.approved_at)}
        </time>
      </p>
      <p className="wrap-break-word whitespace-pre-wrap">
        {version.change_summary ??
          (version.version === 1
            ? "The first approved version"
            : "What changed is shown to the author, the owner and reviewers")}
      </p>
      <p className="text-xs text-muted-foreground">
        Changed by {version.changed_by.name}
        {version.approved_by && `, approved by ${version.approved_by.name}`}
      </p>
      {!isCurrent && version.body_markdown !== null && (
        <details className="mt-2">
          <summary className="cursor-pointer font-medium text-primary">
            Read version {version.version}
          </summary>
          <p className="mt-2 font-medium wrap-break-word">{version.title}</p>
          <p className="wrap-break-word whitespace-pre-wrap">{version.summary}</p>
          <pre className="mt-2 font-mono text-[0.82rem] leading-relaxed wrap-break-word whitespace-pre-wrap">
            {version.body_markdown}
          </pre>
        </details>
      )}
    </>
  );
}
