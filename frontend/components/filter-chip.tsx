import { cn } from "@/lib/utils";

type Props = { text: string; pressed: boolean; onClick: () => void };

/** One choice that filters a list. Choosing it again can clear it, which the caller decides. */
export function FilterChip({ text, pressed, onClick }: Props) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      onClick={onClick}
      className={cn(
        "shrink-0 rounded-full border px-2.5 py-0.5 text-xs outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
        pressed ? "border-primary bg-primary text-primary-foreground" : "bg-card hover:bg-muted",
      )}
    >
      {text}
    </button>
  );
}
