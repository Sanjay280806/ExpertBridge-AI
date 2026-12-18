import { cn } from "@/lib/utils";
import type { Me } from "@/types/api";

/** The person's picture, or their initials. Decorative: the name is always written beside it. */
export function Avatar({
  user,
  className,
}: {
  user: Pick<Me, "name" | "avatar_url">;
  className?: string;
}) {
  const initials = user.name
    .split(/\s+/)
    .filter(Boolean)
    .map((part) => part[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();
  return (
    <span
      aria-hidden
      className={cn(
        "inline-flex size-9 shrink-0 items-center justify-center overflow-hidden rounded-full bg-muted text-sm font-medium text-muted-foreground",
        className,
      )}
    >
      {user.avatar_url ? (
        // A private file from the API, so Next's image optimisation cannot fetch it.
        // eslint-disable-next-line @next/next/no-img-element
        <img src={user.avatar_url} alt="" className="size-full object-cover" />
      ) : (
        initials
      )}
    </span>
  );
}
