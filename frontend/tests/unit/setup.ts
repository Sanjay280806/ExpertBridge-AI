import "@testing-library/jest-dom/vitest";

import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

// jsdom has no layout, so it does not implement these.
Element.prototype.scrollIntoView = () => {};
Element.prototype.hasPointerCapture = () => false;

vi.mock("next/navigation", () => ({
  usePathname: () => "/",
  useRouter: () => ({ push: routerPush, replace: routerPush }),
  useSearchParams: () => new URLSearchParams(),
}));

export const routerPush = vi.fn();
