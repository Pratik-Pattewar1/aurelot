"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { PageViewTracker } from "@/components/page-view-tracker";
import { ThemeProvider } from "next-themes";
import { useEffect, useState } from "react";

import { Toaster } from "@/components/ui/sonner";
import { ApiError } from "@/lib/api/client";
import { cacheActionForAuthEvent } from "@/lib/auth-cache";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";

function makeQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        refetchOnWindowFocus: true,
        // Retry transient failures only; 4xx responses are final.
        retry: (failureCount, error) => {
          if (error instanceof ApiError && error.status >= 400 && error.status < 500) return false;
          return failureCount < 2;
        },
      },
    },
  });
}

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(makeQueryClient);

  // Drop cached private data when the user signs out or a DIFFERENT user signs in.
  // Supabase also emits SIGNED_IN when it merely restores the existing session on
  // page load; clearing then would orphan the page's in-flight queries and leave
  // the UI stuck on loading skeletons. So we react to identity changes only.
  useEffect(() => {
    const supabase = getSupabaseBrowserClient();
    let currentUserId: string | null | undefined; // undefined = not known yet
    const { data } = supabase.auth.onAuthStateChange((event, session) => {
      const userId = session?.user?.id ?? null;
      const action = cacheActionForAuthEvent(event, currentUserId, userId);
      if (action === "clear") queryClient.clear(); // sign-out: the app navigates to /login
      if (action === "reset") void queryClient.resetQueries(); // account switch: refetch, keep observers
      currentUserId = userId;
    });
    return () => data.subscription.unsubscribe();
  }, [queryClient]);

  return (
    <ThemeProvider attribute="class" defaultTheme="light" enableSystem={false} disableTransitionOnChange>
      <QueryClientProvider client={queryClient}>
        {children}
        <PageViewTracker />
        <Toaster richColors position="top-right" />
      </QueryClientProvider>
    </ThemeProvider>
  );
}
