"use client";

import { Check, Copy } from "lucide-react";
import { type ReactNode, useMemo, useRef, useState } from "react";
import ReactMarkdown, { type Components, type Options } from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import rehypeSanitize from "rehype-sanitize";
import remarkGfm from "remark-gfm";

import { cn } from "@/lib/utils";

type MarkdownNode = {
  type: string;
  position?: { start: { offset?: number }; end: { offset?: number } };
  value?: string;
  label?: string | null;
  url?: string;
  alt?: string | null;
  spread?: boolean;
  align?: unknown[] | null;
  children?: MarkdownNode[];
};

/** Switched off everywhere, so that <branch-name> stays visible as text. */
const NO_HTML = ["htmlFlow", "htmlText"];

/**
 * Also switched off for articles, because these rules hide or change text: "[password]: 1234" on
 * its own line would disappear, and \\server\share would lose a character. The AI gets the text as
 * it was written, so a reviewer must see the same.
 */
const NOTHING_HIDDEN = [
  ...NO_HTML,
  "characterEscape",
  "characterReference",
  "hardBreakEscape",
  "setextUnderline",
  "definition",
  "gfmFootnoteDefinition",
];

/**
 * Also switched off for text typed by people, who do not expect it: src/*.ts, __init__.py and
 * "# a comment" would change. Code, lists, quotes, links and tables still work.
 */
const AS_TYPED = [...NOTHING_HIDDEN, "attention", "strikethrough", "headingAtx", "thematicBreak"];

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

// "**Bold** text" in an article, and not the stars of a path such as src/**/*.ts.
const CLEARLY_BOLD = /^(?:^|[\s(|"“])\*\*[^\s*/][^]*(?<![\s*/])\*\*(?:$|[\s.,;:!?)|"”])$/;

/** The marks around a word that were probably meant as text, such as in __init__ or src/*.ts. */
function marksToKeep(node: MarkdownNode, source: string, article: boolean): string {
  const start = node.position?.start.offset ?? 0;
  const end = node.position?.end.offset ?? 0;
  if (node.type === "strong") {
    if (source[start] === "_") return "__";
    const isBold = CLEARLY_BOLD.test(source.slice(Math.max(0, start - 1), end + 1));
    return article && !isBold ? "**" : "";
  }
  return node.type === "emphasis" && article ? source[start] : "";
}

type KeepOptions = { article: boolean; insideLink?: boolean };

/** Changes the parts that would otherwise lose something the author wrote. */
function keepContent(node: MarkdownNode, source: string, options: KeepOptions): void {
  const { article, insideLink = false } = options;
  // Cells beyond the last column of the first row would not be shown.
  if (node.type === "table" && node.align) {
    const columns = Math.max(...(node.children ?? []).map((row) => row.children?.length ?? 0));
    while (node.align.length < columns) node.align.push(null);
  }
  node.children = node.children?.flatMap((child) => {
    keepContent(child, source, {
      article,
      insideLink: insideLink || child.type.startsWith("link"),
    });
    const kept = marksToKeep(child, source, article);
    if (kept) {
      const marks: MarkdownNode = { type: "text", value: kept };
      return [marks, ...(child.children ?? []), marks];
    }
    // An image becomes a link, because loading it could tell another website what was read.
    if (child.type === "image" || child.type === "imageReference") {
      const text: MarkdownNode = { type: "text", value: child.alt || child.url || "image" };
      const type = child.type === "image" ? "link" : "linkReference";
      return insideLink ? text : { ...child, type, children: [text] };
    }
    return child;
  });
}

/** Puts list items into paragraphs, where the styles below keep their lines. */
function keepLinesInLists(node: MarkdownNode): void {
  if (node.type === "list") node.spread = true;
  node.children?.forEach(keepLinesInLists);
}

/** Turns [S1] into a link to source 1. Code is never changed, because it has no text nodes. */
function linkCitations(node: MarkdownNode, known: Set<string>): void {
  node.children = node.children?.flatMap((child) => {
    if (child.type === "link") return child;
    if (child.type === "linkReference" && known.has(child.label ?? "")) {
      return citationLink(child.label!.slice(1));
    }
    if (child.type !== "text") {
      linkCitations(child, known);
      return child;
    }
    return (child.value ?? "")
      .split(/\[(S\d{1,2})\]/)
      .map((part, index): MarkdownNode => {
        const isMark = index % 2 === 1;
        if (isMark && known.has(part)) return citationLink(part.slice(1));
        return { type: "text", value: isMark ? `[${part}]` : part };
      })
      .filter((part) => part.type !== "text" || part.value);
  });
}

/** Shows text from the AI and from colleagues. HTML inside the text is never used. */
export function Markdown({
  children,
  citations = [],
  onCitation,
  keepLines = false,
  article = false,
}: {
  children: string;
  /** Numbers of the sources. [S1] in the text belongs to source 1. */
  citations?: number[];
  onCitation?: (number: number) => void;
  /** For text typed by people, who expect every line and character to stay. */
  keepLines?: boolean;
  /** For articles: headings and **bold** text work too, and still nothing is hidden. */
  article?: boolean;
}) {
  const linesStay = keepLines || article;
  const citationKey = citations.join(",");
  const remarkPlugins = useMemo((): Options["remarkPlugins"] => {
    const known = new Set(citationKey.split(",").map((number) => `S${number}`));
    return [
      [remarkGfm, { singleTilde: false }],
      [withoutRules, keepLines ? AS_TYPED : article ? NOTHING_HIDDEN : NO_HTML],
      () => (tree: unknown, file: unknown) => {
        keepContent(tree as MarkdownNode, String(file), { article });
        if (linesStay) keepLinesInLists(tree as MarkdownNode);
        linkCitations(tree as MarkdownNode, known);
      },
    ];
  }, [article, citationKey, keepLines, linesStay]);
  const components = useMemo(
    () => createComponents(citationKey, onCitation),
    [citationKey, onCitation],
  );

  if (TOO_DEEP.test(children)) {
    return <p className="prose-text whitespace-pre-wrap">{children}</p>;
  }
  return (
    <div className={cn("prose-text", linesStay && "[&_br]:hidden [&_p]:whitespace-pre-wrap")}>
      <ReactMarkdown
        remarkPlugins={remarkPlugins}
        // Highlighting runs after sanitising: it only adds coloured spans to code that is safe.
        rehypePlugins={REHYPE_PLUGINS}
        disallowedElements={["img"]}
        components={components}
      >
        {children}
      </ReactMarkdown>
    </div>
  );
}

const REHYPE_PLUGINS: Options["rehypePlugins"] = [
  rehypeSanitize,
  // Only code blocks that name their language, such as ```bash, are coloured.
  [rehypeHighlight, { detect: false }],
];

/** A code block with a button that copies exactly the code. */
function CodeBlock({ children }: { children: ReactNode }) {
  const code = useRef<HTMLPreElement>(null);
  const [copied, setCopied] = useState(false);
  return (
    <div className="group relative">
      <pre
        ref={code}
        tabIndex={0}
        className="overflow-x-auto rounded-lg bg-foreground/5 p-3 pr-12 font-mono text-[0.82rem] leading-relaxed outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        {children}
      </pre>
      <button
        type="button"
        aria-label={copied ? "Code copied" : "Copy code"}
        onClick={() => {
          void navigator.clipboard?.writeText(code.current?.textContent ?? "").then(() => {
            setCopied(true);
            setTimeout(() => setCopied(false), 2000);
          });
        }}
        className="absolute top-1.5 right-1.5 grid size-7 place-items-center rounded-md border bg-card text-muted-foreground outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        {copied ? (
          <Check aria-hidden className="size-3.5" />
        ) : (
          <Copy aria-hidden className="size-3.5" />
        )}
      </button>
    </div>
  );
}

const MARK_STYLE =
  "mx-0.5 inline-grid h-5 min-w-5 place-items-center rounded-md bg-ai/12 px-1 align-[0.1em] text-xs font-semibold text-ai tabular-nums";

function createComponents(citationKey: string, onCitation?: (number: number) => void): Components {
  return {
    a: ({ href, children: text }) => {
      const number = /^#source-(\d+)$/.exec(href ?? "")?.[1];
      // A link such as [9](#source-9) in the text itself must not look like a real source.
      if (number && !citationKey.split(",").includes(number)) return text;
      if (number && !onCitation) return <span className={MARK_STYLE}>{number}</span>;
      if (number) {
        return (
          <button
            type="button"
            aria-label={`Show source ${number}`}
            onClick={() => onCitation?.(Number(number))}
            className={cn(
              MARK_STYLE,
              "outline-none hover:bg-ai hover:text-primary-foreground focus-visible:ring-3 focus-visible:ring-ring/50",
            )}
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
    pre: ({ children: code }) => <CodeBlock>{code}</CodeBlock>,
  };
}
