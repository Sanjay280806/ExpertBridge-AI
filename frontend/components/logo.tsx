/** Two points joined by a bridge: the AI in blue, a person in amber. */
export function Logo() {
  return (
    <span className="flex items-center gap-2 font-semibold tracking-tight">
      <svg viewBox="0 0 28 28" className="size-7" aria-hidden>
        <path
          d="M6 20a8 8 0 0 1 16 0"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.5"
          strokeLinecap="round"
        />
        <circle cx="6" cy="20" r="3.5" className="fill-ai" />
        <circle cx="22" cy="20" r="3.5" className="fill-person" />
      </svg>
      ExpertBridge AI
    </span>
  );
}
