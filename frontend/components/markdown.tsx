"use client";

import { useMemo } from "react";
import ReactMarkdown, { type Components, type Options } from "react-markdown";
import rehypeSanitize from "rehype-sanitize";
import remarkGfm from "remark-gfm";

import { cn } from "@/lib/utils";

type MarkdownNode = {
  type: string;
  position?: { start: { offset?: number } };
  value?: string;
  label?: string | null;
  url?: string;
  children?: MarkdownNode[];
};

/** Switched off everywhere, so that <branch-name> stays visible as text. */
const NO_HTML = ["htmlFlow", "htmlText"];

/**
 * Also switched off for text typed by people, who do not expect it: src/*.ts, \\server\share,
 * __init__.py and "# a comment" would change. Code, lists, quotes, links and tables still work.
 */
const AS_TYPED = [
  ...NO_HTML,
  "attention",
  "strikethrough",
  "characterEscape",
  "characterReference",
  "hardBreakEscape",
  "headingAtx",
  "setextUnderline",
  "thematicBreak",
  "definition",
  "gfmFootnoteDefinition",
];

/** Removes rules from the parser. The names are those of the micromark library. */
function withoutRules(this: { data: () => object }, names: string[]) {
  const data: { micromarkExtensions?: unknown[] } = this.data();
  (data.micromarkExtensions ??= []).push({ disable: { null: names } });
}

/** Very deep quotes or lists would freeze the page, so such text is shown without formatting. */
const TOO_DEEP = /^(?:[ \t]*(?:>|(?:[-+*]|\d{1,9}[.)])(?=[ \t]))){30}/m;

function citationLink(number: string): MarkdownNode {
  return { type: "link", url: `#source-${number}`, children: [{ type: "text", value: number }] };
}

/** Shows __init__ with its underscores. In these texts it is a name more often than bold text. */
function keepUnderscores(node: MarkdownNode, source: string): void {
  node.children = node.children?.flatMap((child) => {
    keepUnderscores(child, source);
    if (child.type !== "strong" || source[child.position?.start.offset ?? -1] !== "_") return child;
    const marks: MarkdownNode = { type: "text", value: "__" };
    return [marks, ...(child.children ?? []), marks];
  });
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
  /** For text typed by people, who expect every line and character to stay. */
  keepLines?: boolean;
}) {
  const citationKey = citations.join(",");
  const remarkPlugins = useMemo((): Options["remarkPlugins"] => {
    const known = new Set(citationKey.split(","));
    return [
      [remarkGfm, { singleTilde: false }],
      [withoutRules, keepLines ? AS_TYPED : NO_HTML],
      () => (tree: unknown, file: unknown) => {
        keepUnderscores(tree as MarkdownNode, String(file));
        linkCitations(tree as MarkdownNode, known);
      },
    ];
  }, [citationKey, keepLines]);
  const components = useMemo(
    () => createComponents(citationKey, onCitation),
    [citationKey, onCitation],
  );

  if (TOO_DEEP.test(children)) {
    return <p className="prose-text whitespace-pre-wrap">{children}</p>;
  }
  return (
    <div className={cn("prose-text", keepLines && "[&_br]:hidden [&_p]:whitespace-pre-wrap")}>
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

function createComponents(citationKey: string, onCitation?: (number: number) => void): Components {
  return {
    a: ({ href, children: text }) => {
      const number = /^#source-(\d+)$/.exec(href ?? "")?.[1];
      // A link such as [9](#source-9) in the text itself must not look like a real source.
      if (number && !citationKey.split(",").includes(number)) return text;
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
}
