import "server-only";

import { redirect } from "next/navigation";

import { getServerMe } from "@/lib/api/server";

import { AdminForbidden } from "./admin-forbidden";

/**
 * Server-side role gate for admin PAGES. `children` are only rendered (and only
 * sent to the browser) when FastAPI confirms role = admin. Use it inside each
 * page, not in a layout: layouts render in parallel with pages.
 */
export async function AdminOnly({ next, children }: { next: string; children: React.ReactNode }) {
  const me = await getServerMe();
  if (!me) redirect(`/login?next=${encodeURIComponent(next)}`);
  if (me.role !== "admin") return <AdminForbidden email={me.email} />;
  return <>{children}</>;
}
