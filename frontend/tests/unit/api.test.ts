import { afterEach, expect, test, vi } from "vitest";

import { api, ApiError, safeNextPath, streamEvents } from "@/lib/api";
import { shorten } from "@/lib/format";
import { announceUser, watchUser } from "@/lib/session-events";

import { mockApi, sse } from "./helpers";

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
  ["/.//evil.example/login", "/"],
  ["/x/..//evil.example", "/"],
  ["/%2e//evil.example", "/"],
  ["javascript:alert(1)", "/"],
  ["/login?next=/x", "/"],
])("after sign-in, %s leads to %s", (next, expected) => {
  expect(safeNextPath(next)).toBe(expected);
});

test("other tabs load again when another person signs in or the user signs out", () => {
  const reload = vi.fn();
  const stop = watchUser("arun", reload);
  const change = (newValue: string | null) =>
    window.dispatchEvent(new StorageEvent("storage", { key: "eb_user", newValue }));
  change("arun");
  expect(reload).not.toHaveBeenCalled();
  change("lena");
  change(null);
  expect(reload).toHaveBeenCalledTimes(2);
  window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true }));
  expect(reload).toHaveBeenCalledTimes(3);
  stop();
  change("lena");
  expect(reload).toHaveBeenCalledTimes(3);

  announceUser("lena");
  expect(window.localStorage.getItem("eb_user")).toBe("lena");
  announceUser(null);
  expect(window.localStorage.getItem("eb_user")).toBeNull();
});

test("long text is shortened at a word", () => {
  expect(shorten("short", 20)).toBe("short");
  expect(shorten("one two three four", 12)).toBe("one two…");
  expect(shorten("x".repeat(50), 10)).toHaveLength(10);
});

// --- Staying signed in (slice 2.10) --------------------------------------------------------------

const signedOut = () => ({
  status: 401,
  body: {
    error: { code: "NOT_AUTHENTICATED", message: "Please sign in to continue.", details: [] },
  },
});

test("an expired login is renewed once, and the request is repeated", async () => {
  document.cookie = "eb_csrf=token-1";
  let renewed = false;
  const calls = mockApi({
    "GET /tickets": () => (renewed ? { body: { items: [], total: 0 } } : signedOut()),
    "POST /tickets": () => (renewed ? { status: 201, body: { id: "t1" } } : signedOut()),
    "POST /auth/refresh": () => {
      renewed = true;
      return { body: {} };
    },
  });
  await expect(api("/tickets")).resolves.toEqual({ items: [], total: 0 });
  await expect(api("/tickets", { method: "POST", body: { title: "Help" } })).resolves.toEqual({
    id: "t1",
  });
  expect(calls.map((call) => `${call.method} ${call.path}`)).toEqual([
    "GET /tickets",
    "POST /auth/refresh",
    "GET /tickets",
    "POST /tickets",
  ]);
  expect(calls[1].headers.get("X-CSRF-Token")).toBe("token-1");
  expect(calls[3].body).toEqual({ title: "Help" });
});

test("requests that fail at the same moment share one renewal", async () => {
  let renewed = false;
  const calls = mockApi({
    "GET /a": () => (renewed ? { body: "a" } : signedOut()),
    "GET /b": () => (renewed ? { body: "b" } : signedOut()),
    "POST /auth/refresh": async () => {
      await new Promise((resolve) => setTimeout(resolve, 20));
      renewed = true;
      return { body: {} };
    },
  });
  await expect(Promise.all([api("/a"), api("/b")])).resolves.toEqual(["a", "b"]);
  expect(calls.filter((call) => call.path === "/auth/refresh")).toHaveLength(1);
});

test("when the session has really ended, the user is told to sign in", async () => {
  const calls = mockApi({
    "GET /tickets": signedOut,
    "POST /auth/refresh": signedOut,
  });
  await expect(api("/tickets")).rejects.toMatchObject({ code: "NOT_AUTHENTICATED" });
  expect(calls.filter((call) => call.path === "/tickets")).toHaveLength(1);
});

test("a streamed answer is also asked again after renewing the login", async () => {
  let renewed = false;
  mockApi({
    "POST /conversations/c1/messages/stream": () =>
      renewed ? { body: sse(["delta", { text: "Hi" }]) } : signedOut(),
    "POST /auth/refresh": () => {
      renewed = true;
      return { body: {} };
    },
  });
  const events: string[] = [];
  await streamEvents("/conversations/c1/messages/stream", { content: "Q" }, (name) =>
    events.push(name),
  );
  expect(events).toEqual(["delta"]);
});
