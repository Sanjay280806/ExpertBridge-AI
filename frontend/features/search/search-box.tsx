"use client";

import { Search } from "lucide-react";
import { useRouter } from "next/navigation";
import { useId, useState } from "react";

import { Input } from "@/components/ui/input";

/** The search box in the menu (slice 6.10). Opens the search page with the words. */
export function SearchBox({ onSearch }: { onSearch?: () => void }) {
  const router = useRouter();
  const [text, setText] = useState("");
  const id = useId();
  return (
    <form
      role="search"
      className="px-3 pb-3"
      onSubmit={(event) => {
        event.preventDefault();
        const q = text.trim();
        if (!q) return;
        router.push(`/search?q=${encodeURIComponent(q)}`);
        onSearch?.();
      }}
    >
      <label htmlFor={id} className="sr-only">
        Search everything
      </label>
      <div className="relative">
        <Search
          aria-hidden
          className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground"
        />
        <Input
          id={id}
          type="search"
          placeholder="Search everything"
          maxLength={200}
          className="pl-8"
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
      </div>
    </form>
  );
}
