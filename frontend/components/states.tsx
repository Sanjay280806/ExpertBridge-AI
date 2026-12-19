import type { LucideIcon } from "lucide-react";
import { CircleAlert, RotateCw } from "lucide-react";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { errorMessage } from "@/lib/api";
import { T } from "@/lib/i18n";
import { cn } from "@/lib/utils";

/** Plain words are translated (slice 7.6); anything else stays as it is. */
function translated(content: ReactNode): ReactNode {
  return typeof content === "string" ? <T>{content}</T> : content;
}

export function PageHeader({
  title,
  description,
  action,
}: {
  title: string;
  description?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <header className="mb-6 flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{translated(title)}</h1>
        {description && (
          <p className="mt-1 max-w-2xl text-muted-foreground">{translated(description)}</p>
        )}
      </div>
      {action}
    </header>
  );
}

export function EmptyState({
  icon: Icon,
  title,
  children,
  action,
}: {
  icon: LucideIcon;
  title: string;
  children: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center gap-1 rounded-lg border border-dashed px-6 py-10 text-center">
      <Icon aria-hidden className="mb-2 size-6 text-muted-foreground" />
      <p className="font-medium">{translated(title)}</p>
      <p className="max-w-sm text-sm text-muted-foreground">{translated(children)}</p>
      {action && <div className="mt-3">{action}</div>}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center gap-3 rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm"
    >
      <CircleAlert aria-hidden className="size-4 shrink-0 text-destructive" />
      <p className="min-w-0 flex-1">{errorMessage(error)}</p>
      {onRetry && (
        // A button without a type would send the form that it stands in.
        <Button type="button" variant="outline" size="sm" onClick={onRetry}>
          <RotateCw aria-hidden /> <T>Try again</T>
        </Button>
      )}
    </div>
  );
}

export function LoadingRows({ rows = 3, className }: { rows?: number; className?: string }) {
  return (
    <div role="status" className={cn("space-y-3", className)}>
      <span className="sr-only">
        <T>Loading</T>
      </span>
      {Array.from({ length: rows }, (_, index) => (
        <Skeleton key={index} className="h-12 w-full" />
      ))}
    </div>
  );
}

/** Loads the next part of a list that grows on the page. */
export function LoadMore({
  list,
  label,
  className,
}: {
  list: {
    hasNextPage: boolean;
    isFetchingNextPage: boolean;
    isFetchNextPageError: boolean;
    error: unknown;
    fetchNextPage: () => unknown;
  };
  label: string;
  className?: string;
}) {
  if (!list.hasNextPage) return null;
  return (
    <div className={cn("flex flex-col items-center gap-2", className)}>
      {list.isFetchNextPageError && <ErrorState error={list.error} />}
      <Button
        type="button"
        variant="ghost"
        size="sm"
        disabled={list.isFetchingNextPage}
        onClick={() => void list.fetchNextPage()}
      >
        {label}
      </Button>
    </div>
  );
}

/** Moves through a long list one page at a time. Hidden when everything fits on one page. */
export function Pager({
  offset,
  limit,
  total,
  onChange,
}: {
  offset: number;
  limit: number;
  total: number;
  onChange: (offset: number) => void;
}) {
  if (total <= limit && offset === 0) return null;
  return (
    <nav aria-label="Pages" className="mt-4 flex items-center justify-between gap-3 text-sm">
      <p className="text-muted-foreground tabular-nums">
        {Math.min(offset + 1, total)}–{Math.min(offset + limit, total)} of {total}
      </p>
      <div className="flex gap-2">
        <Button
          variant="outline"
          size="sm"
          disabled={offset === 0}
          onClick={() => onChange(Math.max(0, offset - limit))}
        >
          <T>Previous</T>
        </Button>
        <Button
          variant="outline"
          size="sm"
          disabled={offset + limit >= total}
          onClick={() => onChange(offset + limit)}
        >
          <T>Next</T>
        </Button>
      </div>
    </nav>
  );
}
