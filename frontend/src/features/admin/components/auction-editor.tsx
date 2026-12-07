"use client";

import { ArrowLeft, ExternalLink } from "lucide-react";
import Link from "next/link";
import { toast } from "sonner";

import { ErrorState } from "@/components/query-state";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/client";
import type { AuctionInput } from "@/lib/api/types";

import { useAdminAuction, useUpdateAuction } from "../api";
import { AdminResults } from "./admin-results";
import { AuctionForm } from "./auction-form";
import { ImageManager } from "./image-manager";
import { LifecyclePanel } from "./lifecycle-panel";

export function AuctionEditor({ id }: { id: string }) {
  const { data: auction, error, isPending, refetch } = useAdminAuction(id);
  const update = useUpdateAuction(id);

  const back = (
    <Link href="/admin" className="inline-flex w-fit items-center gap-1.5 text-[15px] text-oxblood hover:underline">
      <ArrowLeft className="size-4" aria-hidden /> Auction control room
    </Link>
  );

  if (isPending) {
    return (
      <div className="grid gap-6" aria-busy="true">
        {back}
        <Skeleton className="h-10 w-1/2" />
        <div className="grid gap-6 lg:grid-cols-[1fr_360px]">
          <Skeleton className="h-[640px] rounded-sm" />
          <Skeleton className="h-96 rounded-sm" />
        </div>
      </div>
    );
  }
  if (error) return <div className="grid gap-6">{back}<ErrorState error={error} onRetry={() => refetch()} /></div>;

  function save(changes: Partial<AuctionInput>) {
    update.mutate(
      { ...changes, version: auction!.version },
      {
        onSuccess: () => toast.success("Changes saved"),
        onError: (e) => {
          if (e instanceof ApiError && e.code === "version_conflict") {
            toast.error("Someone else changed this auction. Showing the latest version.");
            void refetch();
          }
        },
      },
    );
  }

  const publicStatus = ["scheduled", "live", "closing", "closed"].includes(auction.status);

  return (
    <div className="grid gap-6">
      {back}
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="grid min-w-0 gap-3">
          <p className="eyebrow text-oxblood">Admin / Manage auction</p>
          <h1 className="font-heading text-4xl leading-[1.05] tracking-tight break-words sm:text-5xl lg:text-6xl">{auction.title}</h1>
        </div>
        {publicStatus && (
          <Link href={`/auctions/${auction.id}`} className="inline-flex items-center gap-1.5 text-[15px] text-oxblood hover:underline">
            View as bidder <ExternalLink className="size-3.5" aria-hidden />
          </Link>
        )}
      </header>

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_370px]">
        <div className="min-w-0">
          {/* Remount after each save so the form starts from the server's latest values. */}
          <AuctionForm
            key={auction.version}
            auction={auction}
            submitLabel="Save changes"
            pending={update.isPending}
            error={update.error}
            onSubmit={save}
          />
        </div>
        <div className="grid min-w-0 gap-5">
          <LifecyclePanel auction={auction} />
          <AdminResults auction={auction} />
          <ImageManager auction={auction} />
        </div>
      </div>
    </div>
  );
}
