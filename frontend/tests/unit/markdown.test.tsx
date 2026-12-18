import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";

import { Markdown } from "@/components/markdown";

test("citation numbers become buttons, but only for real sources", async () => {
  const onCitation = vi.fn();
  render(
    <Markdown citations={[1, 2]} onCitation={onCitation}>
      {"First [S1], both [S2][S1], unknown [S7]."}
    </Markdown>,
  );
  expect(screen.getAllByRole("button", { name: "Show source 1" })).toHaveLength(2);
  expect(screen.queryByRole("button", { name: "Show source 7" })).not.toBeInTheDocument();
  expect(screen.getByText(/unknown \[S7\]/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Show source 2" }));
  expect(onCitation).toHaveBeenCalledWith(2);
});

test.each([
  ["a menu", "Choose [1] Repair, never [2] Remove [S1].", "Choose [1] Repair, never [2] Remove 1."],
  ["a link", "See [file [1]](https://a.example) [S1]", "See file [1] 1"],
  ["indented code", "Read [S1]:\n\n    folder = sys.argv[1]", "Read 1:\nfolder = sys.argv[1]\n"],
  ["cut code", "Read [S1]:\n```\necho ${servers[1]}", "Read 1:\necho ${servers[1]}\n"],
])("normal numbers in brackets are not a source: %s", (_, text, shown) => {
  const { container } = render(
    <Markdown citations={[1, 2]} onCitation={vi.fn()}>
      {text}
    </Markdown>,
  );
  expect(container.textContent).toBe(shown);
  expect(screen.getAllByRole("button", { name: /^Show source/ })).toHaveLength(1);
});

test("source marks in code stay as they are", () => {
  render(<Markdown citations={[1]}>{"Use `items[S1]`\n\n```\nitems[S1]\n```"}</Markdown>);
  expect(screen.getAllByText("items[S1]")).toHaveLength(2);
});

test("a document cannot turn a citation into a link to another website", () => {
  render(
    <Markdown citations={[1]} onCitation={vi.fn()}>
      {"See [S1]\n\n[S1]: https://evil.example"}
    </Markdown>,
  );
  expect(screen.getByRole("button", { name: "Show source 1" })).toBeInTheDocument();
  expect(screen.queryByRole("link")).not.toBeInTheDocument();
});

test.each([
  ["a script", "<script>window.hacked = true</script>"],
  ["an event handler", '<img src=x onerror="window.hacked = true">'],
  ["a remote image", "![tracker](https://evil.example/pixel.png)"],
  ["a script link", "[click](javascript:window.hacked=true)"],
  ["a frame", '<iframe src="https://evil.example"></iframe>'],
])("%s in the text has no effect", (_, text) => {
  const { container } = render(<Markdown>{text}</Markdown>);
  expect(container.querySelector("script, img, iframe, [onerror]")).toBeNull();
  for (const link of container.querySelectorAll("a")) {
    expect(link.getAttribute("href") ?? "").not.toContain("javascript");
  }
  expect(window).not.toHaveProperty("hacked");
});

test("links to other websites do not give them access to this page", () => {
  render(<Markdown>{"[docs](https://example.com)"}</Markdown>);
  const link = screen.getByRole("link", { name: "docs" });
  expect(link).toHaveAttribute("rel", expect.stringContaining("noopener"));
});

const COMMAND =
  "Run git reset --hard <commit> and then __init__.py, or List<String>, <user>@<host>";

test.each([true, false])("words in angle brackets stay visible (typed by people: %s)", (typed) => {
  const { container } = render(<Markdown keepLines={typed}>{COMMAND}</Markdown>);
  expect(container).toHaveTextContent(COMMAND);
});

test.each([
  String.raw`\\fileserver\builds and C:\[temp]\_out`,
  "copy src/*.ts and lib/*.ts, not **this**",
  "# a comment in a script",
  "[name]: https://example.com",
  "&amp; stays &amp;",
])("text typed by people is shown exactly: %s", (text) => {
  const { container } = render(<Markdown keepLines>{text}</Markdown>);
  expect(container.textContent).toBe(text);
  expect(container.querySelector("h1, em, strong")).toBeNull();
});

// The AI gets the text of an article as it was written, so its reviewer must see every word of it.
test.each([
  "[password]: Winter2026!",
  "[//]: # (Customer ACME, contact Jane Doe)",
  "[^1]: see the wiki",
  "[ERROR]: E1234",
  String.raw`\\files01\share\tools and C:\[temp]\_out`,
  "delete src/*.ts and test/*.ts",
  "copy src/**/*.ts and test/**/*.ts",
  "call __init__ and _private_ or 2*3*4",
  "&lt; stays &lt;",
  "Is it safe?\n===",
])("an article hides nothing: %s", (text) => {
  const { container } = render(<Markdown article>{text}</Markdown>);
  expect(container.textContent).toBe(text);
});

test("an article can use headings and bold text", () => {
  const { container } = render(
    <Markdown article>
      {"## Repair\n\n**Step 1:** stop it (**not** later).\n\n- **Wait**"}
    </Markdown>,
  );
  expect(screen.getByRole("heading", { name: "Repair" })).toBeInTheDocument();
  expect([...container.querySelectorAll("strong")].map((bold) => bold.textContent)).toEqual([
    "Step 1:",
    "not",
    "Wait",
  ]);
  expect(container.textContent).not.toContain("*");
});

test.each([true, false])("a table shows cells without a heading (article: %s)", (article) => {
  render(
    <Markdown article={article} keepLines={!article}>
      {"| Name | Use |\n|---|---|\n| cache | build | old password |"}
    </Markdown>,
  );
  expect(screen.getByRole("cell", { name: "old password" })).toBeInTheDocument();
});

test.each([
  ["- restarted\n- installed again\nNothing worked.", "installed again\nNothing worked."],
  ["1. Open the page\nIt shows a spinner", "Open the page\nIt shows a spinner"],
])("lines inside a list stay separate: %j", (text, item) => {
  render(<Markdown keepLines>{text}</Markdown>);
  // Only paragraphs show their line breaks, so the lines must be inside one.
  const lines = screen.getAllByRole("listitem").at(-1)!.querySelector("p");
  expect(lines?.textContent).toBe(item);
});

test.each([true, false])("an image is shown as a link (typed by people: %s)", (typed) => {
  const text =
    "![screenshot](https://a.example/error.png) ![](https://a.example/b.png) " +
    "[![build](https://a.example/badge.png)](https://a.example/run)";
  const { container } = render(<Markdown keepLines={typed}>{text}</Markdown>);
  const links = screen.getAllByRole("link").map((a) => [a.textContent, a.getAttribute("href")]);
  expect(links).toEqual([
    ["screenshot", "https://a.example/error.png"],
    ["https://a.example/b.png", "https://a.example/b.png"],
    ["build", "https://a.example/run"],
  ]);
  expect(container.querySelector("img")).toBeNull();
});

test("images with a separate address, or inside a link, are shown as one link", () => {
  const text = "![logo][r] [**![build](https://a.example/b.png)**][r]\n\n[r]: https://a.example/r";
  const { container } = render(<Markdown>{text}</Markdown>);
  const links = screen.getAllByRole("link").map((a) => [a.textContent, a.getAttribute("href")]);
  expect(links).toEqual([
    ["logo", "https://a.example/r"],
    ["build", "https://a.example/r"],
  ]);
  expect(container.querySelector("a a, img")).toBeNull();
});

test("people can still use code blocks, lists and links", () => {
  const { container } = render(
    <Markdown keepLines>
      {"- one\n- two\n\n```\na <b>\n```\n\n[docs](https://example.com)"}
    </Markdown>,
  );
  expect(screen.getAllByRole("listitem")).toHaveLength(2);
  expect(container.querySelector("pre code")).toHaveTextContent("a <b>");
  expect(screen.getByRole("link", { name: "docs" })).toBeInTheDocument();
});

test("text cannot imitate a source that was not supplied", () => {
  render(
    <Markdown citations={[1]} onCitation={vi.fn()}>
      {"Real [S1], invented [9](#source-9)"}
    </Markdown>,
  );
  expect(screen.getAllByRole("button")).toHaveLength(1);
  expect(screen.queryByRole("link")).not.toBeInTheDocument();
  expect(screen.getByText(/invented 9/)).toBeInTheDocument();
});

test.each([">", "- ", "1. "])("thousands of nested %j do not stop the page", (mark) => {
  const { container } = render(<Markdown keepLines>{`${mark.repeat(1600)} end`}</Markdown>);
  expect(container).toHaveTextContent(/end$/);
});

test("code with a language is highlighted, and other code is left plain", () => {
  const { container } = render(
    <Markdown>{"```python\ndef undo():\n    return 1\n```\n\n```\nplain text\n```"}</Markdown>,
  );
  const [python, plain] = container.querySelectorAll("pre code");
  expect(python.querySelector(".hljs-keyword")).toHaveTextContent("def");
  expect(python).toHaveTextContent("def undo(): return 1");
  expect(plain.querySelector("[class^='hljs-']")).toBeNull();
});

test("a code block can be copied", async () => {
  const writeText = vi.fn().mockResolvedValue(undefined);
  vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
  render(<Markdown>{"```bash\ngit reset --soft HEAD~1\n```"}</Markdown>);
  await userEvent.click(screen.getByRole("button", { name: "Copy code" }));
  expect(writeText).toHaveBeenCalledWith("git reset --soft HEAD~1\n");
  expect(await screen.findByRole("button", { name: "Code copied" })).toBeInTheDocument();
  vi.unstubAllGlobals();
});

test("HTML from the model is shown as text and never runs", () => {
  const { container } = render(
    <Markdown citations={[1]}>
      {'Hi <script>window.hacked = 1</script><img src=x onerror="window.hacked=1"> [S1]'}
    </Markdown>,
  );
  expect(container.querySelector("script, img, [onerror]")).toBeNull();
  expect((window as unknown as { hacked?: number }).hacked).toBeUndefined();
});
