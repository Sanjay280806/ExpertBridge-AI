import type { Page } from "@/types/api";

type FieldProblem = { field: string; message: string };

/** A failed request, with a message that is safe to show to the user. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly details: FieldProblem[] = [],
  ) {
    super(message);
  }
}

function csrfToken(): string {
  const prefix = "eb_csrf=";
  const cookie = document.cookie.split("; ").find((part) => part.startsWith(prefix));
  return cookie?.slice(prefix.length) ?? "";
}

type Options = { method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE"; body?: unknown };

let renewing: Promise<boolean> | null = null;

/**
 * Asks for a new login cookie with the refresh cookie, so that active users stay signed in.
 * Several requests that fail at the same moment share one renewal.
 */
export function renewSession(): Promise<boolean> {
  renewing ??= fetch("/api/v1/auth/refresh", {
    method: "POST",
    headers: { Accept: "application/json", "X-CSRF-Token": csrfToken() },
  })
    .then((response) => response.ok)
    .catch(() => false)
    .finally(() => {
      // Only requests that failed while it ran share it. A later failure renews again.
      renewing = null;
    });
  return renewing;
}

/** Sends a request. When the login cookie has run out, it is renewed and the request repeated. */
async function send(path: string, init: () => RequestInit): Promise<Response> {
  const response = await fetch(`/api/v1${path}`, init());
  if (response.status !== 401 || path.startsWith("/auth/")) return response;
  if (!(await renewSession())) return response;
  return fetch(`/api/v1${path}`, init());
}

/** Every call to the backend goes through here. */
export async function api<T>(path: string, { method = "GET", body }: Options = {}): Promise<T> {
  const headers = new Headers({ Accept: "application/json" });
  if (method !== "GET") headers.set("X-CSRF-Token", csrfToken());
  if (body !== undefined && !(body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(body);
  }

  let response: Response;
  try {
    response = await send(path, () => {
      // Read again, in case the cookie changed while renewing the session.
      if (method !== "GET") headers.set("X-CSRF-Token", csrfToken());
      return { method, headers, body: body as BodyInit };
    });
  } catch {
    throw new ApiError(
      0,
      "UNREACHABLE",
      "The server could not be reached. Check your connection and try again.",
    );
  }
  if (response.status === 204) return undefined as T;

  const data = await response.json().catch(() => null);
  if (response.ok && data !== null) return data as T;
  if (data?.error) {
    const { code, message, details } = data.error;
    throw new ApiError(response.status, code, message, details);
  }
  // Not an answer from the API, for example when the API itself is stopped.
  throw new ApiError(
    response.status,
    "UNREACHABLE",
    "The server is not available right now. Please try again in a moment.",
  );
}

/** Saves a file from the backend, such as a cited document. Errors are thrown as ApiError. */
export async function download(path: string): Promise<void> {
  let response: Response;
  try {
    response = await send(path, () => ({}));
  } catch {
    throw new ApiError(0, "UNREACHABLE", "The server could not be reached. Try again.");
  }
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    const { code = "UNREACHABLE", message = "The file could not be opened." } = data?.error ?? {};
    throw new ApiError(response.status, code, message);
  }
  const header = response.headers.get("Content-Disposition") ?? "";
  const encoded = /filename\*=UTF-8''([^;]+)/.exec(header)?.[1];
  const link = document.createElement("a");
  link.href = URL.createObjectURL(await response.blob());
  link.download = encoded ? decodeURIComponent(encoded) : "document";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
}

export function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong. Please try again.";
}

export function isSignedOut(error: unknown): boolean {
  return error instanceof ApiError && error.code === "NOT_AUTHENTICATED";
}

/** A damaged address (422) is the same to the reader as an address that does not exist. */
export function isNotFound(error: unknown): boolean {
  return error instanceof ApiError && (error.status === 404 || error.status === 422);
}

/** Only addresses inside this app are accepted, so a link cannot send people elsewhere. */
export function safeNextPath(next: string | null): string {
  if (!next) return "/";
  try {
    const url = new URL(next, "http://app.invalid");
    const inside =
      url.origin === "http://app.invalid" &&
      next.startsWith("/") &&
      // "/.//other.site" becomes "//other.site", which browsers read as another website.
      !url.pathname.startsWith("//");
    return inside && !url.pathname.startsWith("/login") ? url.pathname + url.search : "/";
  } catch {
    return "/";
  }
}

/**
 * Joins pages that start with the newest one, oldest item first. A new item moves the older ones
 * to the next page, where they are loaded again, so repeated items are removed.
 */
export function oldestFirst<T extends { id: string }>({ pages }: { pages: Page<T>[] }): T[] {
  const items = pages.toReversed().flatMap((page) => page.items);
  return [...new Map(items.map((item) => [item.id, item])).values()];
}

/** Where the next page of a list starts, or undefined when everything is loaded. */
export function nextOffset<T>(last: Page<T>, pages: Page<T>[]): number | undefined {
  const loaded = pages.reduce((count, page) => count + page.items.length, 0);
  return last.items.length > 0 && loaded < last.total ? loaded : undefined;
}

/**
 * Sends a request and reads the Server-Sent Events of its response one by one.
 * Errors before the stream starts are thrown as ApiError, just like `api`.
 */
export async function streamEvents(
  path: string,
  body: unknown,
  onEvent: (name: string, data: unknown) => void,
): Promise<void> {
  let response: Response;
  try {
    response = await send(path, () => ({
      method: "POST",
      headers: {
        Accept: "text/event-stream",
        "Content-Type": "application/json",
        "X-CSRF-Token": csrfToken(),
      },
      body: JSON.stringify(body),
    }));
  } catch {
    throw new ApiError(
      0,
      "UNREACHABLE",
      "The server could not be reached. Check your connection and try again.",
    );
  }
  if (!response.ok || !response.body) {
    const data = await response.json().catch(() => null);
    const { code = "UNREACHABLE", message = "The server is not available right now." } =
      data?.error ?? {};
    throw new ApiError(response.status, code, message, data?.error?.details ?? []);
  }

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += value.replace(/\r\n/g, "\n");
      let end: number;
      while ((end = buffer.indexOf("\n\n")) !== -1) {
        const block = buffer.slice(0, end);
        buffer = buffer.slice(end + 2);
        const event = parseEvent(block);
        if (event) onEvent(event.name, event.data);
      }
    }
  } catch (error) {
    if (error instanceof ApiError) throw error;
    throw new ApiError(0, "UNREACHABLE", "The connection was lost while the answer was written.");
  }
}

function parseEvent(block: string): { name: string; data: unknown } | null {
  let name = "message";
  const data: string[] = [];
  for (const line of block.split("\n")) {
    if (line.startsWith(":")) continue; // a comment that keeps the connection open
    if (line.startsWith("event:")) name = line.slice(6).trim();
    else if (line.startsWith("data:")) data.push(line.slice(5).replace(/^ /, ""));
  }
  if (data.length === 0) return null;
  try {
    return { name, data: JSON.parse(data.join("\n")) };
  } catch {
    return null;
  }
}
