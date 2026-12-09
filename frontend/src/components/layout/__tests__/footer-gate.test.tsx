import { readdirSync, statSync } from "node:fs";
import { join, relative, sep } from "node:path";
import { fileURLToPath } from "node:url";

import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

// Mocked session states: the real hook (useMe) is replaced, so no Supabase or API is involved.
type MeState = { isSuccess: boolean; isPending: boolean; isError: boolean; data: unknown };
const state = vi.hoisted(() => ({ pathname: "/", me: null as unknown as MeState }));
vi.mock("next/navigation", () => ({ usePathname: () => state.pathname }));
vi.mock("@/features/auth/hooks/use-me", () => ({ useMe: () => state.me }));

import { FooterGate } from "../footer-gate";

const profile = (role: string) => ({ id: `u-${role}`, email: `${role}@example.test`, role });
const SESSIONS: Record<string, MeState> = {
  "no session": { isSuccess: true, isPending: false, isError: false, data: null },
  "session loading": { isSuccess: false, isPending: true, isError: false, data: undefined },
  "authenticated user": { isSuccess: true, isPending: false, isError: false, data: profile("bidder") },
  "authenticated admin": { isSuccess: true, isPending: false, isError: false, data: profile("admin") },
  "authenticated owner": { isSuccess: true, isPending: false, isError: false, data: profile("owner") },
  "session, profile request failed": { isSuccess: false, isPending: false, isError: true, data: undefined },
};

function rendersFooter(pathname: string, session: string): boolean {
  state.pathname = pathname;
  state.me = SESSIONS[session];
  return renderToStaticMarkup(<FooterGate><footer>site footer</footer></FooterGate>).includes("<footer>");
}

// Every page under src/app/(app), as a URL (dynamic segments filled in).
const APP_DIR = fileURLToPath(new URL("../../../app/(app)", import.meta.url));
function appRoutes(dir = APP_DIR): string[] {
  return readdirSync(dir).flatMap((name) => {
    const full = join(dir, name);
    if (statSync(full).isDirectory()) return appRoutes(full);
    if (name !== "page.tsx") return [];
    const segs = relative(APP_DIR, dir).split(sep).filter(Boolean)
      .map((s) => (s.startsWith("[") ? "0b5f0a9e-1111-4222-8333-444455556666" : s));
    return ["/" + segs.join("/")];
  });
}

describe("site footer visibility (FooterGate)", () => {
  beforeEach(() => { state.pathname = "/"; });

  it("shows on /marketplace for a signed-out visitor", () => {
    expect(rendersFooter("/marketplace", "no session")).toBe(true);
  });

  it.each(["authenticated user", "authenticated admin", "authenticated owner"])("hides on /marketplace for an %s", (s) => {
    expect(rendersFooter("/marketplace", s)).toBe(false);
  });

  it("stays hidden while the session is still loading (no flash for signed-in users)", () => {
    expect(rendersFooter("/marketplace", "session loading")).toBe(false);
  });

  it("stays hidden when a session exists but the profile request failed", () => {
    expect(rendersFooter("/marketplace", "session, profile request failed")).toBe(false);
  });

  it("finds the app pages to check", () => {
    const routes = appRoutes();
    for (const r of ["/marketplace", "/account", "/my-bids", "/admin", "/owner", "/notifications"]) expect(routes).toContain(r);
    expect(routes.length).toBeGreaterThan(8);
  });

  it("hides on every other app page (account, My Bids, admin, owner, auction detail...) in every session state", () => {
    const shown = appRoutes().filter((r) => r !== "/marketplace")
      .flatMap((r) => Object.keys(SESSIONS).filter((s) => rendersFooter(r, s)).map((s) => `${r} (${s})`));
    expect(shown).toEqual([]);
  });
});
