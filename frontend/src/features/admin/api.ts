"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { authedApi } from "@/lib/api/browser";
import type { AuctionAdmin, AuctionAdminDetail, AuctionInput, AuctionStatus, Page } from "@/lib/api/types";

export const adminKeys = {
  all: ["admin", "auctions"] as const,
  list: (filters: { status?: AuctionStatus; q?: string; page?: number }) => ["admin", "auctions", "list", filters] as const,
  detail: (id: string) => ["admin", "auctions", "detail", id] as const,
};

const base = (id: string) => `/admin/auctions/${encodeURIComponent(id)}`;

/** Control-room page size. The API caps a page at 100; paging keeps every auction reachable. */
export const ADMIN_PAGE_SIZE = 20;

export function useAdminAuctions(filters: { status?: AuctionStatus; q?: string; page?: number }) {
  const page = Math.max(1, filters.page ?? 1);
  return useQuery({
    queryKey: adminKeys.list({ ...filters, page }),
    queryFn: () => {
      const params = new URLSearchParams({ limit: String(ADMIN_PAGE_SIZE), offset: String((page - 1) * ADMIN_PAGE_SIZE) });
      if (filters.status) params.set("status", filters.status);
      if (filters.q) params.set("q", filters.q);
      return authedApi<Page<AuctionAdmin>>(`/admin/auctions?${params}`);
    },
    placeholderData: (previous) => previous,
  });
}

export function useAdminAuction(id: string) {
  return useQuery({ queryKey: adminKeys.detail(id), queryFn: () => authedApi<AuctionAdminDetail>(base(id)) });
}

/** After any admin write: refresh the detail cache directly, invalidate lists and the marketplace. */
function useApplyDetail() {
  const qc = useQueryClient();
  return (detail: AuctionAdminDetail | null, id: string) => {
    if (detail) qc.setQueryData(adminKeys.detail(id), detail);
    else qc.removeQueries({ queryKey: adminKeys.detail(id) });
    void qc.invalidateQueries({ queryKey: ["admin", "auctions", "list"] });
    void qc.invalidateQueries({ queryKey: ["auctions"] });
  };
}

export function useCreateAuction() {
  const apply = useApplyDetail();
  return useMutation({
    mutationFn: (input: AuctionInput) =>
      authedApi<AuctionAdminDetail>("/admin/auctions", { method: "POST", body: JSON.stringify(input) }),
    onSuccess: (detail) => apply(detail, detail.id),
  });
}

export function useUpdateAuction(id: string) {
  const apply = useApplyDetail();
  return useMutation({
    mutationFn: (changes: Partial<AuctionInput> & { version: number }) =>
      authedApi<AuctionAdminDetail>(base(id), { method: "PATCH", body: JSON.stringify(changes) }),
    onSuccess: (detail) => apply(detail, id),
  });
}

type LifecycleAction =
  | { action: "publish" | "unpublish"; version: number }
  | { action: "cancel"; version: number; reason: string }
  | { action: "close"; version: number; confirm: true }
  | { action: "delete"; version: number };

export function useLifecycleAction(id: string) {
  const apply = useApplyDetail();
  return useMutation({
    mutationFn: async (input: LifecycleAction) => {
      if (input.action === "delete") {
        await authedApi<void>(`${base(id)}?version=${input.version}`, { method: "DELETE" });
        return null;
      }
      const { action, ...body } = input;
      return authedApi<AuctionAdminDetail>(`${base(id)}/${action}`, { method: "POST", body: JSON.stringify(body) });
    },
    onSuccess: (detail) => apply(detail, id),
  });
}

export function useUploadImage(id: string) {
  const apply = useApplyDetail();
  return useMutation({
    mutationFn: ({ file, altText }: { file: File; altText: string }) => {
      const form = new FormData();
      form.append("file", file);
      form.append("alt_text", altText);
      return authedApi<AuctionAdminDetail>(`${base(id)}/images`, { method: "POST", body: form });
    },
    onSuccess: (detail) => apply(detail, id),
  });
}

export function useImageAction(id: string) {
  const apply = useApplyDetail();
  return useMutation({
    mutationFn: ({ imageId, action }: { imageId: string; action: "primary" | "delete" }) =>
      action === "delete"
        ? authedApi<AuctionAdminDetail>(`${base(id)}/images/${imageId}`, { method: "DELETE" })
        : authedApi<AuctionAdminDetail>(`${base(id)}/images/${imageId}`, {
            method: "PATCH",
            body: JSON.stringify({ is_primary: true }),
          }),
    onSuccess: (detail) => apply(detail, id),
  });
}
