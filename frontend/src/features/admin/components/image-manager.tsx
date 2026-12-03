"use client";

import { ImagePlus, Loader2, Star, Trash2 } from "lucide-react";
import Image from "next/image";
import { useRef, useState } from "react";
import { toast } from "sonner";

import { ImageCarousel } from "@/components/image-carousel";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { ApiError } from "@/lib/api/client";
import type { AuctionAdminDetail } from "@/lib/api/types";
import { cn } from "@/lib/utils";

import { useImageAction, useUploadImage } from "../api";

const MAX_IMAGES = 8;
const MAX_BYTES = 5 * 1024 * 1024;
const ACCEPT = ["image/jpeg", "image/png", "image/webp"];

export function ImageManager({ auction }: { auction: AuctionAdminDetail }) {
  const upload = useUploadImage(auction.id);
  const action = useImageAction(auction.id);
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [storageOff, setStorageOff] = useState(false);
  const editable = ["draft", "scheduled", "live"].includes(auction.status);
  const remaining = MAX_IMAGES - auction.images.length;

  async function handleFiles(files: FileList | File[]) {
    const list = Array.from(files).slice(0, remaining);
    if (files.length > remaining) toast.warning(`Only ${remaining} more image(s) can be added.`);
    for (const file of list) {
      // Fast client-side feedback only: the server re-validates the actual file content.
      if (!ACCEPT.includes(file.type)) { toast.error(`${file.name}: use JPEG, PNG or WebP.`); continue; }
      if (file.size > MAX_BYTES) { toast.error(`${file.name}: larger than 5 MB.`); continue; }
      try {
        await upload.mutateAsync({ file, altText: auction.title });
        toast.success(`${file.name} uploaded`);
      } catch (error) {
        if (error instanceof ApiError && error.code === "storage_not_configured") { setStorageOff(true); return; }
        toast.error(`${file.name}: ${error instanceof ApiError ? error.message : "upload failed"}`);
      }
    }
  }

  async function imageAction(imageId: string, kind: "primary" | "delete") {
    try {
      await action.mutateAsync({ imageId, action: kind });
      toast.success(kind === "primary" ? "Cover image updated" : "Image removed");
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "Something went wrong");
    }
  }

  return (
    <section className="grid gap-4 rounded-2xl bg-card p-6 ring-1 ring-foreground/10" aria-labelledby="images-title">
      <div className="flex items-baseline justify-between gap-3">
        <h2 id="images-title" className="font-heading text-2xl">Photos</h2>
        <span className="text-xs text-muted-foreground">{auction.images.length} / {MAX_IMAGES}</span>
      </div>

      {storageOff && (
        <Alert variant="destructive">
          <AlertTitle>Image storage is not configured</AlertTitle>
          <AlertDescription>The server administrator must set SUPABASE_SECRET_KEY in backend/.env.</AlertDescription>
        </Alert>
      )}

      {auction.images.length > 1 && (
        // Preview exactly as bidders will browse it (arrows, dots, swipe); management grid below is unchanged.
        <ImageCarousel
          images={auction.images.map((img, i) => ({ url: img.url, alt: img.alt_text || `${auction.title}, photo ${i + 1}` }))}
          label={`${auction.title} photos`}
          sizes="(min-width: 1024px) 360px, 90vw"
          imageClassName="object-contain"
          className="aspect-[4/3] rounded-xl bg-muted ring-1 ring-foreground/10"
        />
      )}

      {auction.images.length > 0 && (
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          {auction.images.map((img) => (
            <li key={img.id} className="group relative aspect-square overflow-hidden rounded-xl bg-muted ring-1 ring-foreground/10">
              <Image src={img.url} alt={img.alt_text || auction.title} fill sizes="(min-width: 640px) 200px, 45vw" className="object-cover" />
              {img.is_primary && (
                <span className="absolute left-2 top-2 inline-flex items-center gap-1 rounded-full bg-brass px-2 py-0.5 text-[11px] font-medium text-brass-foreground">
                  <Star className="size-3 fill-current" aria-hidden /> Cover
                </span>
              )}
              {editable && (
                <div className="absolute inset-x-2 bottom-2 flex justify-end gap-1.5 opacity-100 transition-opacity sm:opacity-0 sm:group-hover:opacity-100 sm:group-focus-within:opacity-100">
                  {!img.is_primary && (
                    <Button size="icon-sm" variant="secondary" aria-label="Make cover image"
                            disabled={action.isPending} onClick={() => imageAction(img.id, "primary")}>
                      <Star aria-hidden />
                    </Button>
                  )}
                  <Button size="icon-sm" variant="destructive" aria-label="Remove image" className="bg-background/90"
                          disabled={action.isPending} onClick={() => imageAction(img.id, "delete")}>
                    <Trash2 aria-hidden />
                  </Button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}

      {editable && remaining > 0 && (
        <div
          onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => { e.preventDefault(); setDragging(false); void handleFiles(e.dataTransfer.files); }}
          className={cn(
            "grid justify-items-center gap-2 rounded-xl border border-dashed p-6 text-center transition-colors",
            dragging && "border-brass bg-brass/5",
          )}
        >
          {upload.isPending ? <Loader2 className="size-6 animate-spin text-muted-foreground" aria-hidden />
                            : <ImagePlus className="size-6 text-muted-foreground" aria-hidden />}
          <p className="text-sm">{upload.isPending ? "Uploading…" : "Drag photos here, or"}</p>
          <Button type="button" variant="outline" size="sm" disabled={upload.isPending} onClick={() => inputRef.current?.click()}>
            Choose files
          </Button>
          <p className="text-xs text-muted-foreground">JPEG, PNG or WebP · up to 5 MB each · location data is removed</p>
          <input ref={inputRef} type="file" accept={ACCEPT.join(",")} multiple className="sr-only" tabIndex={-1}
                 onChange={(e) => { if (e.target.files) void handleFiles(e.target.files); e.target.value = ""; }} />
        </div>
      )}
      {!editable && auction.images.length === 0 && <p className="text-sm text-muted-foreground">No photos.</p>}
    </section>
  );
}
