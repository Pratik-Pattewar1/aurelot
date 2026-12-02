/**
 * What to do with cached (private) query data when Supabase reports an auth event.
 *
 * Supabase emits SIGNED_IN not only on a real sign-in but also when it restores an
 * existing session on page load. Clearing the cache then orphans in-flight queries
 * and leaves the UI stuck on loading states, so only identity CHANGES matter.
 */
export type CacheAction = "none" | "clear" | "reset";

export function cacheActionForAuthEvent(
  event: string,
  previousUserId: string | null | undefined, // undefined = first event since load
  nextUserId: string | null,
): CacheAction {
  if (event === "SIGNED_OUT") return "clear";
  if (previousUserId !== undefined && nextUserId !== previousUserId) return "reset";
  return "none";
}
