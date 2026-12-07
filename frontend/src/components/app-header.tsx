"use client";

import { useQueryClient } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { Brand } from "@/components/brand";
import { buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useMe } from "@/features/auth/hooks/use-me";
import { NotificationBell } from "@/features/bidding/components/notification-bell";
import { ApiError } from "@/lib/api/client";
import { isAdminRole } from "@/lib/api/types";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";
import { cn } from "@/lib/utils";

/*
 * Figma "Bidder / Authenticated header" and "Marketplace / Header".
 * Navigation is role-aware for convenience only; every API call is authorised by FastAPI.
 */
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

  const links = !me
    ? [{ href: "/marketplace", label: "Browse auctions" }]
    : [
        { href: "/marketplace", label: "Marketplace" },
        // Figma 06 (bidder): Marketplace / My Bids / Account. Figma 07 (admin): Marketplace / Account / Admin / Analytics / Integrity.
        ...(me.role === "bidder" ? [{ href: "/my-bids", label: "My Bids" }] : []),
        { href: "/account", label: "Account" },
        ...(isAdminRole(me.role)
          ? [{ href: "/admin", label: "Admin" }, { href: "/admin/analytics", label: "Analytics" }, { href: "/admin/integrity", label: "Integrity" }]
          : []),
        ...(me.role === "owner" ? [{ href: "/owner", label: "Owner" }] : []),
      ];

  const workspace = pathname.startsWith("/admin") || pathname.startsWith("/owner");

  const isActive = (href: string) =>
    pathname === href ||
    (href === "/marketplace" && pathname.startsWith("/auctions/")) ||
    (href === "/admin" && pathname.startsWith("/admin/auctions")) ||
    (href !== "/admin" && href !== "/marketplace" && pathname.startsWith(`${href}/`));

  async function signOut() {
    setSigningOut(true);
    const { error } = await getSupabaseBrowserClient().auth.signOut();
    if (error) {
      setSigningOut(false);
      toast.error("Could not sign out. Please try again.");
      return;
    }
    // Every role leaves to the public landing page. Clear cached private data, then do a FULL
    // navigation so no authenticated React state survives.
    queryClient.clear();
    window.location.replace("/");
  }

  const nav = (
    <nav aria-label="Main" className="flex min-w-0 items-center gap-1 overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
      {links.map((l) => {
        const active = isActive(l.href);
        return (
          <Link
            key={l.href}
            href={l.href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "shrink-0 whitespace-nowrap rounded-md px-3 py-2 text-[15px] font-medium text-carbon transition-colors hover:bg-plinth/60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-oxblood",
              active && "bg-plinth/80 text-oxblood",
              !me && active && "rounded-none bg-transparent shadow-[inset_0_-2px_0_var(--oxblood)] hover:bg-transparent",
            )}
          >
            {l.label}
          </Link>
        );
      })}
    </nav>
  );

  return (
    <header className={cn("sticky top-0 z-40 border-b border-plinth backdrop-blur",
      // Figma 07/08: the Admin workspace and Owner console use a Paper header over a Stone page.
      workspace ? "bg-paper/95 supports-[backdrop-filter]:bg-paper/85" : "bg-stone/95 supports-[backdrop-filter]:bg-stone/85")}>
      <div className="page-container flex h-16 items-center gap-4 lg:h-[76px] lg:gap-8">
        <Brand href={me ? "/marketplace" : "/"} className="[&_svg]:h-7 lg:[&_svg]:h-9" />
        <div className={cn("hidden min-w-0 flex-1 md:flex", !me && "justify-center")}>{nav}</div>

        <div className="ml-auto flex shrink-0 items-center gap-2 sm:gap-4">
          {isPending ? (
            <Skeleton className="h-5 w-28 bg-plinth" />
          ) : me ? (
            <>
              <span className="hidden max-w-44 truncate text-[15px] font-medium lg:inline" title={me.email ?? undefined}>
                {me.full_name || me.email}
                {isAdminRole(me.role) && (
                  <span className="eyebrow ml-2 rounded-sm bg-plinth px-1.5 py-0.5 text-[10px] text-oxblood">
                    {me.role === "owner" ? "Owner" : "Admin"}
                  </span>
                )}
              </span>
              <NotificationBell />
              <button
                type="button"
                onClick={signOut}
                disabled={signingOut}
                className="rounded-md px-2 py-1.5 text-[15px] font-medium text-oxblood transition-colors hover:bg-plinth/60 focus-visible:outline-2 focus-visible:outline-oxblood disabled:opacity-60"
              >
                {signingOut ? "Signing out…" : "Sign out"}
              </button>
            </>
          ) : (
            <>
              <Link
                href={`/login?next=${encodeURIComponent(pathname)}`}
                className="rounded-md px-2 py-1.5 text-[15px] font-medium hover:bg-plinth/60 focus-visible:outline-2 focus-visible:outline-oxblood"
              >
                Sign in
              </Link>
              <Link
                href={`/register?next=${encodeURIComponent(pathname)}`}
                className={buttonVariants({ className: "hidden h-10 rounded-sm px-4 sm:inline-flex" })}
              >
                Create account <ArrowRight aria-hidden />
              </Link>
            </>
          )}
        </div>
      </div>
      {/* Small screens: the navigation sits on its own scrollable row. */}
      <div className="page-container border-t border-plinth/70 py-1.5 md:hidden">{nav}</div>
    </header>
  );
}
