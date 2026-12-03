"use client";

import { useQuery } from "@tanstack/react-query";

import { authedApi, hasSession } from "@/lib/api/browser";
import type { UserProfile } from "@/lib/api/types";

export const meQueryKey = ["me"] as const;

/** The signed-in user's profile and role (verified by FastAPI), or null for visitors. */
export function useMe() {
  return useQuery({
    queryKey: meQueryKey,
    queryFn: async () => ((await hasSession()) ? authedApi<UserProfile>("/me") : null),
    staleTime: 5 * 60_000,
  });
}
