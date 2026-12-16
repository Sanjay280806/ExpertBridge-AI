"use client";

import { useMemo } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import rehypeSanitize from "rehype-sanitize";
import remarkGfm from "remark-gfm";

import { cn } from "@/lib/utils";

type MarkdownNode = {
  type: string;
  value?: string;
  label?: string | null;
  url?: string;
  children?: MarkdownNode[];
};

function citationLink(number: string): MarkdownNode {
  return { type: "link", url: `#source-${number}`, children: [{ type: "text", value: number }] };
}

/** Turns [1] into a link to source 1. Code is never changed, because it has no text nodes. */
function linkCitations(node: MarkdownNode, known: Set<string>): void {
  node.children = node.children?.flatMap((child) => {
    if (child.type === "link") return child;
    if (child.type === "linkReference" && known.has(child.label ?? "")) {
      return citationLink(child.label!);
    }
    if (child.type !== "text") {
      linkCitations(child, known);
      return child;
    }
    return (child.value ?? "")
      .split(/\[(\d{1,2})\]/)
      .map((part, index): MarkdownNode => {
        const isNumber = index % 2 === 1;
        if (isNumber && known.has(part)) return citationLink(part);
        return { type: "text", value: isNumber ? `[${part}]` : part };
      })
      .filter((part) => part.type !== "text" || part.value);
  });
}

/**
 * Shows text from the AI, from documents and from colleagues. HTML inside the text is never used,
 * and images are left out because loading one could tell another website what was read.
 */
export function Markdown({
  children,
  citations = [],
  onCitation,
  keepLines = false,
}: {
  children: string;
  citations?: number[];
  onCitation?: (number: number) => void;
  /** For text typed by people, who expect every new line to stay. */
  keepLines?: boolean;
}) {
  const citationKey = citations.join(",");
  const remarkPlugins = useMemo(() => {
    const known = new Set(citationKey.split(","));
    return [remarkGfm, () => (tree: unknown) => linkCitations(tree as MarkdownNode, known)];
  }, [citationKey]);

  const components: Components = {
    a: ({ href, children: text }) => {
      const number = /^#source-(\d+)$/.exec(href ?? "")?.[1];
      if (number) {
        return (
          <button
            type="button"
            aria-label={`Show source ${number}`}
            onClick={() => onCitation?.(Number(number))}
            className="mx-0.5 inline-grid h-5 min-w-5 place-items-center rounded-md bg-ai/12 px-1 align-[0.1em] text-xs font-semibold text-ai tabular-nums outline-none hover:bg-ai hover:text-primary-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            {number}
          </button>
        );
      }
      return (
        <a href={href} target="_blank" rel="noopener noreferrer nofollow">
          {text}
        </a>
      );
    },
    pre: ({ children: code }) => (
      <pre
        tabIndex={0}
        className="overflow-x-auto rounded-lg bg-foreground/5 p-3 font-mono text-[0.82rem] leading-relaxed outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        {code}
      </pre>
    ),
  };

  return (
    <div className={cn("prose-text", keepLines && "[&_p]:whitespace-pre-line")}>
      <ReactMarkdown
        remarkPlugins={remarkPlugins}
        rehypePlugins={[rehypeSanitize]}
        disallowedElements={["img"]}
        components={components}
      >
        {children}
      </ReactMarkdown>
    </div>
  );
}
