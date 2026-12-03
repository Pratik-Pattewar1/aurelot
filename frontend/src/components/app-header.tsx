"use client";

import { useQueryClient } from "@tanstack/react-query";
import { LogOut, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { Brand } from "@/components/brand";
import { Button, buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useMe } from "@/features/auth/hooks/use-me";
import { ApiError } from "@/lib/api/client";
import { isAdminRole } from "@/lib/api/types";
import { NotificationBell } from "@/features/bidding/components/notification-bell";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";
import { cn } from "@/lib/utils";

export function AppHeader() {
  const pathname = usePathname();
  const router = useRouter();
  const { data: me, isPending, error: meError } = useMe();
  const [signingOut, setSigningOut] = useState(false);
  const queryClient = useQueryClient();

  // An account suspended while signed in: every API call is refused by FastAPI, so end the session here too.
  useEffect(() => {
    if (meError instanceof ApiError && meError.code === "account_suspended") {
      void getSupabaseBrowserClient().auth.signOut().then(() => router.replace("/login?error=suspended"));
    }
  }, [meError, router]);

  const links = [
    { href: "/marketplace", label: "Marketplace" },
    ...(me ? [{ href: "/account", label: "Account" }] : []),
    ...(isAdminRole(me?.role)
      ? [{ href: "/admin", label: "Admin" }, { href: "/admin/analytics", label: "Analytics" }, { href: "/admin/integrity", label: "Integrity" }]
      : []),
    ...(me?.role === "owner" ? [{ href: "/owner", label: "Owner" }] : []),
  ];

  async function signOut() {
    setSigningOut(true);
    const { error } = await getSupabaseBrowserClient().auth.signOut();
    if (error) {
      setSigningOut(false);
      toast.error("Could not sign out. Please try again.");
      return;
    }
    // Every role (User, Admin, Owner) leaves to the public landing page. Clear cached private
    // data, then do a FULL navigation so no authenticated React state survives. (A client-side
    // replace to /login could reach the proxy before the cookie was cleared, which then
    // redirected the "still signed-in" visitor to /marketplace.)
    queryClient.clear();
    window.location.replace("/");
  }

  return (
    <header className="sticky top-0 z-40 border-b bg-background/85 backdrop-blur supports-[backdrop-filter]:bg-background/70">
      <div className="mx-auto flex h-16 max-w-6xl items-center gap-3 px-4 sm:gap-6 sm:px-6">
        <Brand href="/marketplace" className="shrink-0" />

        <nav aria-label="Main" className="flex min-w-0 flex-1 items-center gap-1 overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
          {links.map((l) => {
            const active = pathname === l.href || (l.href !== "/admin" && pathname.startsWith(`${l.href}/`)) || (l.href === "/admin" && pathname.startsWith("/admin/auctions"));
            return (
              <Link
                key={l.href}
                href={l.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "shrink-0 whitespace-nowrap rounded-md px-2.5 py-1.5 text-sm text-muted-foreground transition-colors hover:text-foreground sm:px-3",
                  active && "bg-muted font-medium text-foreground",
                )}
              >
                {l.label}
              </Link>
            );
          })}
        </nav>

        <div className="ml-auto flex shrink-0 items-center gap-2 sm:gap-3">
          {isPending ? (
            <Skeleton className="h-5 w-28" />
          ) : me ? (
            <div className="hidden items-center gap-2 text-sm sm:flex">
              <span className="max-w-40 truncate font-medium">{me.full_name || me.email}</span>
              {isAdminRole(me.role) && (
                <span className="inline-flex items-center gap-1 rounded-full bg-brass/15 px-2 py-0.5 text-xs font-medium text-brass-foreground dark:text-brass">
                  <ShieldCheck className="size-3" aria-hidden /> {me.role === "owner" ? "Owner" : "Admin"}
                </span>
              )}
            </div>
          ) : null}
          {me && <NotificationBell />}
          {me ? (
            <Button variant="ghost" size="sm" onClick={signOut} disabled={signingOut}>
              <LogOut aria-hidden /> <span className="hidden sm:inline">Sign out</span>
            </Button>
          ) : !isPending ? (
            <>
              <Link href={`/login?next=${encodeURIComponent(pathname)}`} className={buttonVariants({ variant: "ghost", size: "sm" })}>Sign in</Link>
              <Link href={`/register?next=${encodeURIComponent(pathname)}`} className={buttonVariants({ size: "sm", className: "hidden sm:inline-flex" })}>Create account</Link>
            </>
          ) : null}
        </div>
      </div>
    </header>
  );
}
