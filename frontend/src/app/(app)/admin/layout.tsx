import { ShieldAlert } from "lucide-react";
import Link from "next/link";
import { redirect } from "next/navigation";

import { buttonVariants } from "@/components/ui/button";
import { getServerMe } from "@/lib/api/server";

/**
 * Server-side role gate for the admin area (presentation tier).
 * FastAPI independently enforces `role = admin` on every /admin endpoint,
 * so bypassing this page check still yields 403 from the API.
 */
export default async function AdminLayout({ children }: LayoutProps<"/admin">) {
  const me = await getServerMe();
  if (!me) redirect("/login?next=/admin");

  if (me.role !== "admin") {
    return (
      <div className="mx-auto grid max-w-md justify-items-center gap-4 py-16 text-center" role="alert">
        <ShieldAlert className="size-10 text-destructive" aria-hidden />
        <h1 className="font-heading text-3xl">Administrators only</h1>
        <p className="text-muted-foreground">
          Your account ({me.email}) has the <strong>bidder</strong> role. Ask an administrator if you need access.
        </p>
        <Link href="/marketplace" className={buttonVariants({ variant: "outline" })}>
          Back to marketplace
        </Link>
      </div>
    );
  }

  return children;
}
