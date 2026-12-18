import "@testing-library/jest-dom/vitest";

import { cleanup } from "@testing-library/react";
import { useMemo, useSyncExternalStore } from "react";
import { toast } from "sonner";
import { afterEach, vi } from "vitest";

afterEach(() => {
  cleanup();
  toast.dismiss(); // Otherwise the next test still shows the messages of this one.
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/"); // The next test starts without filters.
});

// jsdom has no layout, so it does not implement these.
Element.prototype.scrollIntoView = () => {};
Element.prototype.hasPointerCapture = () => false;

// Next.js makes `useSearchParams` follow the address, also when a page changes it by itself.
const addressListeners = new Set<() => void>();
const tellListeners = () => addressListeners.forEach((listener) => listener());
for (const method of ["pushState", "replaceState"] as const) {
  const change = window.history[method].bind(window.history);
  window.history[method] = (...args) => {
    change(...args);
    tellListeners();
  };
}
window.addEventListener("popstate", tellListeners);

function followAddress(listener: () => void) {
  addressListeners.add(listener);
  return () => addressListeners.delete(listener);
}

vi.mock("next/navigation", () => ({
  usePathname: () => "/",
  useRouter: () => ({ push: routerPush, replace: routerPush }),
  useSearchParams: () => {
    const search = useSyncExternalStore(followAddress, () => window.location.search);
    return useMemo(() => new URLSearchParams(search), [search]);
  },
}));

export const routerPush = vi.fn();
