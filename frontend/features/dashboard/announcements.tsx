import { Megaphone } from "lucide-react";

import { formatDateTime } from "@/lib/format";
import type { Announcement } from "@/types/api";

import { Section } from "./section";

/** Announcements for everyone (slice 6.5), at the top of every home page while they show. */
export function Announcements({ items }: { items: Announcement[] }) {
  return (
    <Section title="Announcements">
      <ul className="space-y-3">
        {items.map((item) => (
          <li key={item.id}>
            <article
              aria-label={item.title}
              className="flex gap-3 rounded-xl border border-primary/30 bg-primary/5 p-4"
            >
              <Megaphone aria-hidden className="mt-0.5 size-5 shrink-0 text-primary" />
              <div className="min-w-0">
                <h3 className="font-semibold">{item.title}</h3>
                <p className="mt-1 text-sm whitespace-pre-line">{item.body}</p>
                <p className="mt-2 text-xs text-muted-foreground">
                  {item.author ? `${item.author.name} · ` : ""}
                  {formatDateTime(item.starts_at)}
                  {item.ends_at ? ` · until ${formatDateTime(item.ends_at)}` : ""}
                </p>
              </div>
            </article>
          </li>
        ))}
      </ul>
    </Section>
  );
}
