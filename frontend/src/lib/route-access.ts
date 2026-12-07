/**
 * Optimistic route rules for the proxy (NOT authorization: FastAPI authorises every API call,
 * and Admin/Owner pages re-check the role on the server).
 *
 * PUBLIC: landing, marketplace, auction detail (/auctions/[id]): browsing needs no account.
 *   Bidding, results, receipts and My Bids are separate signed-in API calls.
 * SIGNED-IN ONLY: My Bids, Notifications, Account, the Admin workspace and the Owner console.
 */
export const PROTECTED_PREFIXES = ["/my-bids", "/notifications", "/account", "/admin", "/owner"] as const;
export const GUEST_ONLY_PREFIXES = ["/login", "/register"] as const;

const matches = (path: string, prefixes: readonly string[]) =>
  prefixes.some((p) => path === p || path.startsWith(`${p}/`));

export const requiresSignIn = (path: string) => matches(path, PROTECTED_PREFIXES);
export const isGuestOnly = (path: string) => matches(path, GUEST_ONLY_PREFIXES);
