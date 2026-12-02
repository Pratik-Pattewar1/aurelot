"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { authedApi } from "@/lib/api/browser";
import type { AuctionAdminDetail, AuctionInput } from "@/lib/api/types";

import { useCreateAuction } from "../api";
import { AuctionForm, type ListingPrefill } from "./auction-form";
import { ListingStudio } from "./listing-studio";

export function CreateAuction() {
  const router = useRouter();
  const create = useCreateAuction();
  const [prefill, setPrefill] = useState<ListingPrefill | undefined>();
  const [formKey, setFormKey] = useState(0);
  const [photo, setPhoto] = useState<File | null>(null);

  function submit(values: Partial<AuctionInput>) {
    create.mutate(values as AuctionInput, {
      onSuccess: async (auction) => {
        if (photo) {
          // Same secure upload endpoint as the editor (content check, EXIF strip, WebP).
          try {
            const form = new FormData();
            form.append("file", photo);
            form.append("alt_text", auction.title);
            await authedApi<AuctionAdminDetail>(`/admin/auctions/${auction.id}/images`, { method: "POST", body: form });
          } catch {
            toast.warning("Draft saved, but the photo could not be attached. Add it in the editor.");
          }
        }
        toast.success("Draft saved. Review it, then publish when ready.");
        router.replace(`/admin/auctions/${auction.id}`);
      },
    });
  }

  return (
    <div className="mx-auto grid max-w-3xl gap-8">
      <Link href="/admin" className="inline-flex w-fit items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground">
        <ArrowLeft className="size-4" aria-hidden /> Control room
      </Link>
      <header className="grid gap-2">
        <p className="text-sm font-medium uppercase tracking-[0.2em] text-brass">New auction</p>
        <h1 className="font-heading text-4xl tracking-tight">Create a listing</h1>
        <p className="text-muted-foreground">
          It is saved as a private draft. You can add photos and review everything before publishing.
        </p>
      </header>

      <ListingStudio
        onPhoto={setPhoto}
        onApply={(p) => {
          setPrefill(p);
          setFormKey((k) => k + 1); // remount the form with the suggested values
          toast.success("Suggestions applied. Review and edit before saving.");
        }}
      />

      <div className="rounded-2xl bg-card p-6 ring-1 ring-foreground/10 sm:p-8">
        <AuctionForm key={formKey} prefill={prefill} submitLabel="Save draft" pending={create.isPending}
                     error={create.error} onSubmit={submit} />
      </div>
    </div>
  );
}
