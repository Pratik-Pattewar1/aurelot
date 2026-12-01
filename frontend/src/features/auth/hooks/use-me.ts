"use client";

import { useQuery } from "@tanstack/react-query";

import { authedApi } from "@/lib/api/browser";
import type { UserProfile } from "@/lib/api/types";

export const meQueryKey = ["me"] as const;

/** The signed-in user's profile and role, as verified by FastAPI. */
export function useMe() {
  return useQuery({
    queryKey: meQueryKey,
    queryFn: () => authedApi<UserProfile>("/me"),
    staleTime: 5 * 60_000,
  });
}
