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

type Options = { method?: "GET" | "POST"; body?: unknown };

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
    response = await fetch(`/api/v1${path}`, { method, headers, body: body as BodyInit });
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
