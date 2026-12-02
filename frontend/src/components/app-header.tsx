"use client";

import { LogOut, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { Brand } from "@/components/brand";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useMe } from "@/features/auth/hooks/use-me";
import { NotificationBell } from "@/features/bidding/components/notification-bell";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";
import { cn } from "@/lib/utils";

export function AppHeader() {
  const pathname = usePathname();
  const router = useRouter();
  const { data: me, isPending } = useMe();
  const [signingOut, setSigningOut] = useState(false);

  const links = [
    { href: "/marketplace", label: "Marketplace" },
    ...(me?.role === "admin"
      ? [{ href: "/admin", label: "Admin" }, { href: "/admin/integrity", label: "Integrity" }]
      : []),
  ];

  async function signOut() {
    setSigningOut(true);
    const { error } = await getSupabaseBrowserClient().auth.signOut();
    if (error) {
      setSigningOut(false);
      toast.error("Could not sign out. Please try again.");
      return;
    }
    router.replace("/login");
    router.refresh();
  }

  return (
    <header className="sticky top-0 z-40 border-b bg-background/85 backdrop-blur supports-[backdrop-filter]:bg-background/70">
      <div className="mx-auto flex h-16 max-w-6xl items-center gap-6 px-4 sm:px-6">
        <Brand href="/marketplace" />

        <nav aria-label="Main" className="flex items-center gap-1">
          {links.map((l) => {
            const active = pathname === l.href || (l.href !== "/admin" && pathname.startsWith(`${l.href}/`)) || (l.href === "/admin" && pathname.startsWith("/admin/auctions"));
            return (
              <Link
                key={l.href}
                href={l.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "rounded-md px-3 py-1.5 text-sm text-muted-foreground transition-colors hover:text-foreground",
                  active && "bg-muted font-medium text-foreground",
                )}
              >
                {l.label}
              </Link>
            );
          })}
        </nav>

        <div className="ml-auto flex items-center gap-3">
          {isPending ? (
            <Skeleton className="h-5 w-28" />
          ) : me ? (
            <div className="hidden items-center gap-2 text-sm sm:flex">
              <span className="max-w-40 truncate font-medium">{me.full_name || me.email}</span>
              {me.role === "admin" && (
                <span className="inline-flex items-center gap-1 rounded-full bg-brass/15 px-2 py-0.5 text-xs font-medium text-brass-foreground dark:text-brass">
                  <ShieldCheck className="size-3" aria-hidden /> Admin
                </span>
              )}
            </div>
          ) : null}
          {me && <NotificationBell />}
          <Button variant="ghost" size="sm" onClick={signOut} disabled={signingOut}>
            <LogOut aria-hidden /> <span className="hidden sm:inline">Sign out</span>
          </Button>
        </div>
      </div>
    </header>
  );
}
