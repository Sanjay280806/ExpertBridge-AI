import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";

import { Markdown } from "@/components/markdown";

test("citation numbers become buttons, but only for real sources", async () => {
  const onCitation = vi.fn();
  render(
    <Markdown citations={[1, 2]} onCitation={onCitation}>
      {"First [1], both [2][1], unknown [7]."}
    </Markdown>,
  );
  expect(screen.getAllByRole("button", { name: "Show source 1" })).toHaveLength(2);
  expect(screen.queryByRole("button", { name: "Show source 7" })).not.toBeInTheDocument();
  expect(screen.getByText(/unknown \[7\]/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Show source 2" }));
  expect(onCitation).toHaveBeenCalledWith(2);
});

test("numbers in code stay as they are", () => {
  render(<Markdown citations={[1]}>{"Use `items[1]`\n\n```\nitems[1]\n```"}</Markdown>);
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
});

test("a document cannot turn a citation into a link to another website", () => {
  render(<Markdown citations={[1]}>{"See [1]\n\n[1]: https://evil.example"}</Markdown>);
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
  render(<Markdown citations={[1]}>{"Real [1], invented [9](#source-9)"}</Markdown>);
  expect(screen.getAllByRole("button")).toHaveLength(1);
  expect(screen.queryByRole("link")).not.toBeInTheDocument();
  expect(screen.getByText(/invented 9/)).toBeInTheDocument();
});

test.each([">", "- ", "1. "])("thousands of nested %j do not stop the page", (mark) => {
  const { container } = render(<Markdown keepLines>{`${mark.repeat(1600)} end`}</Markdown>);
  expect(container).toHaveTextContent(/end$/);
});
