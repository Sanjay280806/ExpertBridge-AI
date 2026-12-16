/**
 * Tabs of one browser share the sign-in. When someone else signs in, or the user signs out, the
 * other tabs load again, so that nobody works under another person's name.
 */
const KEY = "eb_user";

export function announceUser(id: string | null) {
  try {
    if (id) window.localStorage.setItem(KEY, id);
    else window.localStorage.removeItem(KEY);
  } catch {
    // Storage can be switched off. The backend still checks every request.
  }
}

/** Browsers report a change only to the other tabs, and only when the value is different. */
export function watchUser(currentId: string, reload = () => window.location.reload()) {
  const onStorage = (event: StorageEvent) => {
    if (event.key === KEY && event.newValue !== currentId) reload();
  };
  // A page restored by the Back button can still show the person who signed out.
  const onPageShow = (event: PageTransitionEvent) => {
    if (event.persisted) reload();
  };
  window.addEventListener("storage", onStorage);
  window.addEventListener("pageshow", onPageShow);
  return () => {
    window.removeEventListener("storage", onStorage);
    window.removeEventListener("pageshow", onPageShow);
  };
}
