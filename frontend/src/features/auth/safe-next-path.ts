/**
 * Only allow same-site relative redirects after login (prevents open redirects
 * such as ?next=https://evil.example, ?next=//evil.example, ?next=/\evil.example,
 * or ?next=/%09/evil.example, where URL parsing strips the tab and yields "//").
 */
export function safeNextPath(next: string | null | undefined, fallback = "/marketplace"): string {
  if (!next || !next.startsWith("/") || next.includes("\\") || /[\u0000-\u001f\u007f]/.test(next)) {
    return fallback;
  }
  try {
    const base = "http://same-origin.invalid";
    const url = new URL(next, base);
    if (url.origin !== base) return fallback;
    return url.pathname + url.search + url.hash;
  } catch {
    return fallback;
  }
}
