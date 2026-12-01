"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { toast } from "sonner";

import type { AuctionInput } from "@/lib/api/types";

import { useCreateAuction } from "../api";
import { AuctionForm } from "./auction-form";

export function CreateAuction() {
  const router = useRouter();
  const create = useCreateAuction();

  function submit(values: Partial<AuctionInput>) {
    create.mutate(values as AuctionInput, {
      onSuccess: (auction) => {
        toast.success("Draft created. Add photos, then publish.");
        router.replace(`/admin/auctions/${auction.id}`);
      },
    });
  }

  return (
    <div className="mx-auto grid max-w-3xl gap-8">
      <Link href="/admin" className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground">
        <ArrowLeft className="size-4" aria-hidden /> Control room
      </Link>
      <header className="grid gap-2">
        <p className="text-sm font-medium uppercase tracking-[0.2em] text-brass">New auction</p>
        <h1 className="font-heading text-4xl tracking-tight">Create a listing</h1>
        <p className="text-muted-foreground">
          It is saved as a private draft. You can add photos and review everything before publishing.
        </p>
      </header>
      <div className="rounded-2xl bg-card p-6 ring-1 ring-foreground/10 sm:p-8">
        <AuctionForm submitLabel="Save draft" pending={create.isPending} error={create.error} onSubmit={submit} />
      </div>
    </div>
  );
}
