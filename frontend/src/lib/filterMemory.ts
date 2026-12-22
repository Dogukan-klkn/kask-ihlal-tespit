// Remembers the last filter / page / order of a list page for the signed-in user (per tab).
// Kept in sessionStorage like the session token: gone when the tab closes. The key holds the
// user id, so a different user signing in on the same browser never sees someone else's filter.
// Storage can be unavailable (privacy mode, quota): every access is guarded and failure only
// means the filter is not remembered.

const PREFIX = 'kask.filters.';

function storage(): Storage | null {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

function key(page: string, userId: string): string {
  return `${PREFIX}${page}.${userId}`;
}

/** Saved query string (without "?") or null. */
export function loadFilters(page: string, userId: string): string | null {
  try {
    const v = storage()?.getItem(key(page, userId));
    return v ? v : null;
  } catch {
    return null;
  }
}

/** Saves the query string; an empty one removes the saved state. */
export function saveFilters(page: string, userId: string, query: string): void {
  try {
    const s = storage();
    if (!s) return;
    if (query) s.setItem(key(page, userId), query);
    else s.removeItem(key(page, userId));
  } catch {
    // not remembered; the page still works
  }
}

/** Removes every saved filter (all pages, all users): on sign-in, sign-out and expired session. */
export function clearAllFilters(): void {
  try {
    const s = storage();
    if (!s) return;
    const keys: string[] = [];
    for (let i = 0; i < s.length; i++) {
      const k = s.key(i);
      if (k?.startsWith(PREFIX)) keys.push(k);
    }
    keys.forEach((k) => s.removeItem(k));
  } catch {
    // nothing to clear
  }
}

/** Forgets the saved state of one page ("Filtreleri temizle"). */
export function clearFilterState(page: string, userId: string): void {
  saveFilters(page, userId, '');
}
