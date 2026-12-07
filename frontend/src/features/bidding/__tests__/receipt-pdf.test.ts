import { createHash } from "node:crypto";

import { describe, expect, it } from "vitest";

import { computeCommitment } from "../crypto";
import { buildReceiptPdf, receiptFilename, receiptReference } from "../receipt-pdf";
import type { LocalReceipt } from "../receipt-store";

const AUCTION = "11111111-2222-4333-8444-555555555555";
const BIDDER = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee";
const NONCE = "000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f";

async function receipt(): Promise<LocalReceipt> {
  return {
    auctionId: AUCTION, bidderId: BIDDER, amount: 350050, nonce: NONCE,
    commitment: await computeCommitment(AUCTION, BIDDER, 350050, NONCE),
    revision: 2, submittedAt: "2026-12-03T10:15:00.000Z",
  };
}

describe("PDF bid receipt", () => {
  it("is a genuine PDF containing every verification field", async () => {
    const r = await receipt();
    const doc = await buildReceiptPdf(r, { auctionTitle: "Vintage camera", bidderName: "Asha Rao", bidderEmail: "asha@example.com", currency: "INR" });
    const bytes = new Uint8Array(doc.output("arraybuffer"));
    const text = new TextDecoder("latin1").decode(bytes);
    expect(text.startsWith("%PDF-")).toBe(true);
    expect(text.trimEnd().endsWith("%%EOF")).toBe(true);
    for (const needle of [
      "AURELOT", "Sealed Bid Receipt", "CONFIDENTIAL", "Vintage camera", AUCTION, BIDDER, "Asha Rao", "INR 3,500.50",
      r.commitment.slice(0, 32), r.commitment.slice(32), NONCE.slice(0, 32), NONCE.slice(32), "SHA-256", "AES-256-GCM",
      receiptReference(r), "sha256sum",
    ]) expect(text, `missing: ${needle}`).toContain(needle);
  });

  it("prints a message that independently hashes to the commitment", async () => {
    const r = await receipt();
    const text = new TextDecoder("latin1").decode(new Uint8Array(
      (await buildReceiptPdf(r, { auctionTitle: "x", bidderName: "y", bidderEmail: null, currency: "INR" })).output("arraybuffer")));
    // Re-assemble the three printed lines the way a person would (join without spaces).
    const strings = [...text.matchAll(/\(((?:\\.|[^\\)])*)\)\s*Tj/g)].map((m) => m[1]);
    const start = strings.findIndex((t) => t.startsWith("sbn-bid-v1|"));
    expect(start).toBeGreaterThanOrEqual(0);
    const printed = strings.slice(start, start + 3).join("");
    expect(printed).toMatch(/^sbn-bid-v1\|[0-9a-f-]{36}\|[0-9a-f-]{36}\|\d+\|[0-9a-f]{64}$/);
    expect(createHash("sha256").update(printed).digest("hex")).toBe(r.commitment);
  });

  it("uses the requested file name and a stable reference", async () => {
    const r = await receipt();
    expect(receiptFilename(r)).toBe(`sealed-bid-receipt-${AUCTION}.pdf`);
    expect(receiptReference(r)).toMatch(/^SBN-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-R2$/);
  });
});

describe("logo path parser", () => {
  it("parses the absolute commands used by the outlined logo", async () => {
    const { parseSvgPath } = await import("../receipt-pdf");
    expect(parseSvgPath("M1 2H5V6L7 8C1 2 3 4 5 6Z")).toEqual([
      ["M", 1, 2], ["L", 5, 2], ["L", 5, 6], ["L", 7, 8], ["C", 1, 2, 3, 4, 5, 6], ["Z"],
    ]);
  });
  it("parses every approved logo path without leftovers", async () => {
    const { parseSvgPath } = await import("../receipt-pdf");
    const { LOGO_AUREL, LOGO_SEAL, LOGO_SYMBOL, LOGO_T } = await import("@/lib/brand-paths");
    for (const d of [LOGO_SYMBOL, LOGO_AUREL, LOGO_SEAL, LOGO_T]) {
      const ops = parseSvgPath(d);
      expect(ops.length).toBeGreaterThan(5);
      expect(ops.flat().every((v) => typeof v === "string" || Number.isFinite(v))).toBe(true);
    }
  });
});
