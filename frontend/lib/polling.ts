import { focusManager } from "@tanstack/react-query";
import { useEffect, useRef } from "react";

import { ApiError, isSignedOut } from "@/lib/api";

/**
 * An interval for `refetchInterval` that stops when asking again is in vain: the session has ended,
 * or the item is not there for this user. Coming back to the tab asks once more, so it goes on
 * after signing in again. TanStack Query itself pauses while the tab is in the background.
 */
export function pollEvery<T>(interval: (data: T | undefined) => number | false) {
  return ({ state }: { state: { data: T | undefined; error: unknown } }): number | false => {
    const { data, error } = state;
    const stopped = isSignedOut(error) || (error instanceof ApiError && error.status === 404);
    return stopped ? false : interval(data);
  };
}

/** Long enough to wait for a reply without touching anything, and far below the idle sign-out. */
const IDLE_AFTER_MS = 30 * 60_000;
const INPUT = ["pointermove", "pointerdown", "wheel", "touchstart", "keydown"];

/**
 * Treats a page that nobody uses like a tab in the background, so it stops asking for news. Every
 * request keeps the session alive, so a forgotten page would otherwise stay signed in for days,
 * although a session has to end after some hours without activity. The next input asks at once.
 */
export function pausePollingWhenIdle() {
  focusManager.setEventListener((update) => {
    let lastInput = Date.now();
    let isIdle = false;
    let timer = setTimeout(check, IDLE_AFTER_MS);

    function check() {
      const left = lastInput + IDLE_AFTER_MS - Date.now();
      if (left > 0) {
        timer = setTimeout(check, left);
        return;
      }
      isIdle = true;
      focusManager.setFocused(false);
    }
    function onInput() {
      lastInput = Date.now();
      if (!isIdle) return;
      isIdle = false;
      timer = setTimeout(check, IDLE_AFTER_MS);
      focusManager.setFocused(undefined);
    }
    function onVisibility() {
      // Opening the tab again is something that the user does.
      if (document.visibilityState === "visible") onInput();
      update();
    }

    for (const name of INPUT) window.addEventListener(name, onInput, { passive: true });
    window.addEventListener("visibilitychange", onVisibility);
    return () => {
      clearTimeout(timer);
      for (const name of INPUT) window.removeEventListener(name, onInput);
      window.removeEventListener("visibilitychange", onVisibility);
    };
  });
}

/**
 * Calls `onChange` when a known value becomes another one. Every query has its own timer, which
 * stops when a ticket ends. The query that brings the end can be first, so the others are then read
 * once more. Otherwise the last reply, the reason or the resolution could be missing.
 */
export function useOnChange(value: string | undefined, onChange: () => void) {
  const before = useRef(value);
  useEffect(() => {
    const hasChanged = before.current !== undefined && before.current !== value;
    before.current = value;
    if (hasChanged) onChange();
  });
}
