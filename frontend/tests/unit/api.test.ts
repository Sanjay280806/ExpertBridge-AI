import { afterEach, expect, test, vi } from "vitest";

import { api, ApiError, safeNextPath } from "@/lib/api";
import { shorten } from "@/lib/format";

import { mockApi } from "./helpers";

afterEach(() => {
  document.cookie = "eb_csrf=; max-age=0";
});

test("changes carry the CSRF token, reading does not need it", async () => {
  document.cookie = "eb_csrf=token-1";
  const calls = mockApi({ "GET /tickets": {}, "POST /tickets": {} });
  await api("/tickets");
  await api("/tickets", { method: "POST", body: { title: "Help" } });
  expect(calls[0].headers.get("X-CSRF-Token")).toBeNull();
  expect(calls[1].headers.get("X-CSRF-Token")).toBe("token-1");
  expect(calls[1].body).toEqual({ title: "Help" });
});

test("an API error keeps its code and message", async () => {
  mockApi({
    "GET /x": () => ({
      status: 409,
      body: { error: { code: "TAKEN", message: "Already claimed.", details: [] } },
    }),
  });
  await expect(api("/x")).rejects.toMatchObject({
    status: 409,
    code: "TAKEN",
    message: "Already claimed.",
  });
});

test.each([
  ["a page from the proxy", () => Promise.resolve(new Response("<html>", { status: 500 }))],
  ["no connection", () => Promise.reject(new TypeError("Failed to fetch"))],
])("%s becomes a clear message", async (_, reply) => {
  vi.stubGlobal("fetch", reply);
  const error = await api("/x").catch((reason: unknown) => reason);
  expect(error).toBeInstanceOf(ApiError);
  expect((error as ApiError).code).toBe("UNREACHABLE");
});

test.each([
  ["/tickets/1?x=2", "/tickets/1?x=2"],
  [null, "/"],
  ["https://evil.example", "/"],
  ["//evil.example", "/"],
  ["/\\evil.example", "/"],
  ["/\t/evil.example", "/"],
  ["javascript:alert(1)", "/"],
  ["/login?next=/x", "/"],
])("after sign-in, %s leads to %s", (next, expected) => {
  expect(safeNextPath(next)).toBe(expected);
});

test("long text is shortened at a word", () => {
  expect(shorten("short", 20)).toBe("short");
  expect(shorten("one two three four", 12)).toBe("one two…");
  expect(shorten("x".repeat(50), 10)).toHaveLength(10);
});
