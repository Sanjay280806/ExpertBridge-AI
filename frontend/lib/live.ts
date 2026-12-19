import { focusManager, type QueryClient, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";

/**
 * Live updates (slice 7.2). The server says only which kind of thing changed. The page then reads
 * it again from the normal endpoints, which check access.
 *
 * Asking at intervals goes on underneath, only less often, so nothing is missed when the
 * connection is not there: without it, everything works as it did before.
 */

type Topic = "notifications" | "tickets" | "sessions";

const READ_AGAIN: Record<Topic, string[][]> = {
  // The unread count. A new one makes the shell read what it is about (notifications/queries.ts).
  notifications: [["notifications"]],
  tickets: [["tickets"], ["dashboard"], ["escalation", "suggestions"]],
  sessions: [["sessions"]],
};

/** How often pages ask while live updates arrive. */
const CONNECTED_EVERY_MS = 60_000;
/** After an answer such as "not available", the browser does not try again by itself. */
const RETRY_MS = 60_000;

let connected = false;

/** The interval for something that live updates cover. */
export function unlessLive(interval: number | false): number | false {
  return interval !== false && connected ? Math.max(interval, CONNECTED_EVERY_MS) : interval;
}

function readAgain(client: QueryClient, topics: Topic[]) {
  for (const queryKey of topics.flatMap((topic) => READ_AGAIN[topic] ?? [])) {
    // Something that is loading already, such as older messages, is not started again.
    void client.invalidateQueries({ queryKey }, { cancelRefetch: false });
  }
}

/**
 * Used once, in the app shell. Open only while the page is in front and in use: a connection
 * counts as activity, so a forgotten page would otherwise stay signed in (see lib/polling.ts).
 */
export function useLiveUpdates() {
  const client = useQueryClient();
  useEffect(() => {
    // Not in every browser, and not in unit tests.
    if (typeof EventSource === "undefined") return;
    let source: EventSource | null = null;
    let retry: ReturnType<typeof setTimeout> | undefined;
    let wasConnected = false;

    function open() {
      clearTimeout(retry);
      if (source) return;
      const stream = new EventSource("/api/v1/events");
      source = stream;
      stream.addEventListener("ready", () => {
        connected = true;
        // Something may have changed while there was no connection.
        if (wasConnected) readAgain(client, ["notifications", "tickets", "sessions"]);
        wasConnected = true;
      });
      stream.addEventListener("change", (event) => {
        const { topics } = JSON.parse(event.data) as { topics: Topic[] };
        readAgain(client, topics);
      });
      stream.onerror = () => {
        connected = false;
        // The browser connects again by itself after a lost connection, not after an error answer.
        if (stream.readyState !== EventSource.CLOSED || source !== stream) return;
        source = null;
        retry = setTimeout(follow, RETRY_MS);
      };
    }
    function close() {
      clearTimeout(retry);
      source?.close();
      source = null;
      connected = false;
    }
    function follow() {
      if (focusManager.isFocused()) open();
      else close();
    }

    follow();
    const stop = focusManager.subscribe(follow);
    return () => {
      stop();
      close();
    };
  }, [client]);
}
