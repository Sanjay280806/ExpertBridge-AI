import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { type ReactNode, useId } from "react";

import { T } from "@/lib/i18n";

/** One panel of the home page: a heading, where to see everything, and the content. */
export function Section({
  title,
  count,
  description,
  link,
  children,
}: {
  title: string;
  /** Shown beside the title. Zero is left out, because the empty state already says it. */
  count?: number | string;
  description?: string;
  link?: { href: string; label: string };
  children: ReactNode;
}) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="min-w-0">
      <div className="mb-3">
        <div className="flex flex-wrap items-baseline justify-between gap-x-4">
          <h2 id={id} className="text-lg font-semibold">
            <T>{title}</T>
            {!!count && (
              <span className="ml-2 text-base font-normal text-muted-foreground tabular-nums">
                {count}
              </span>
            )}
          </h2>
          {link && (
            <Link
              href={link.href}
              className="inline-flex items-center gap-1 text-sm font-medium text-primary underline-offset-4 hover:underline"
            >
              {link.label} <ArrowRight aria-hidden className="size-3.5" />
            </Link>
          )}
        </div>
        {description && (
          <p className="text-sm text-muted-foreground">
            <T>{description}</T>
          </p>
        )}
      </div>
      {children}
    </section>
  );
}

/** A number with its name, inside a `dl`. */
export function Figure({ name, value }: { name: string; value: number | string }) {
  return (
    <div className="flex min-w-0 flex-col-reverse justify-end">
      <dt className="text-xs text-muted-foreground">{name}</dt>
      <dd className="text-lg font-semibold tabular-nums">{value}</dd>
    </div>
  );
}

/** Two panels beside each other on a wide screen, below each other on a phone. */
export function Columns({ children }: { children: ReactNode }) {
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-10 lg:grid-cols-2 lg:gap-x-6">
      {children}
    </div>
  );
}
