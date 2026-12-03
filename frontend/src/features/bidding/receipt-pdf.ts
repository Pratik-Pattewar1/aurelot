/**
 * Branded, printable PDF receipt for a sealed bid (generated in the browser).
 *
 * The server never decrypts a live bid, so the amount and nonce exist only on the
 * bidder's own device: this receipt can only be produced by, and for, that bidder.
 * It contains everything needed to verify the commitment independently.
 */
import type { jsPDF as JsPDF } from "jspdf";

import { commitmentMessage } from "./crypto";
import type { LocalReceipt } from "./receipt-store";

export interface ReceiptMeta {
  auctionTitle: string;
  bidderName: string;
  bidderEmail: string | null;
  currency: string;
}

const NAVY: [number, number, number] = [31, 42, 68];
const BRASS: [number, number, number] = [196, 152, 72];
const RED: [number, number, number] = [176, 40, 40];
const MUTED: [number, number, number] = [100, 104, 115];

export function receiptReference(r: LocalReceipt): string {
  return `SBN-${r.commitment.slice(0, 4).toUpperCase()}-${r.commitment.slice(4, 8).toUpperCase()}-${r.commitment.slice(8, 12).toUpperCase()}-R${r.revision}`;
}

export function formatAmount(paise: number, currency: string): string {
  const major = Math.floor(paise / 100).toLocaleString("en-IN");
  return `${currency} ${major}.${String(paise % 100).padStart(2, "0")}`;
}

export function receiptFilename(r: LocalReceipt): string {
  return `sealed-bid-receipt-${r.auctionId}.pdf`;
}

export async function buildReceiptPdf(r: LocalReceipt, meta: ReceiptMeta): Promise<JsPDF> {
  const { jsPDF } = await import("jspdf");
  const doc = new jsPDF({ unit: "mm", format: "a4", compress: false });
  const W = 210, M = 18, inner = W - 2 * M;
  let y = 0;

  // Header band
  doc.setFillColor(...NAVY).rect(0, 0, W, 30, "F");
  doc.setFillColor(...BRASS).circle(M + 5, 15, 5, "F");
  doc.setTextColor(255, 255, 255).setFont("times", "bold").setFontSize(20).text("Silent Bid Network", M + 14, 14);
  doc.setFont("helvetica", "normal").setFontSize(10).text("Sealed-bid receipt", M + 14, 21);
  doc.setFontSize(9).text(receiptReference(r), W - M, 14, { align: "right" });
  doc.text(`Revision ${r.revision}`, W - M, 20, { align: "right" });
  y = 38;

  // Confidentiality banner
  doc.setDrawColor(...RED).setFillColor(253, 240, 240).roundedRect(M, y, inner, 12, 2, 2, "FD");
  doc.setTextColor(...RED).setFont("helvetica", "bold").setFontSize(10)
    .text("CONFIDENTIAL - KEEP THIS RECEIPT PRIVATE UNTIL THE AUCTION CLOSES.", W / 2, y + 7.5, { align: "center" });
  y += 20;

  const section = (title: string) => {
    doc.setTextColor(...BRASS).setFont("helvetica", "bold").setFontSize(9).text(title.toUpperCase(), M, y);
    doc.setDrawColor(225, 222, 214).line(M, y + 2, W - M, y + 2);
    y += 8;
  };
  const row = (label: string, value: string, mono = false) => {
    doc.setTextColor(...MUTED).setFont("helvetica", "normal").setFontSize(9).text(label, M, y);
    doc.setTextColor(20, 24, 33).setFont(mono ? "courier" : "helvetica", mono ? "normal" : "bold").setFontSize(mono ? 9 : 10);
    const lines = doc.splitTextToSize(value, inner - 48) as string[];
    doc.text(lines, M + 48, y);
    y += Math.max(6, lines.length * 4.6 + 1.5);
  };

  section("Bid");
  row("Auction", meta.auctionTitle);
  row("Auction reference", r.auctionId, true);
  row("Bidder", meta.bidderEmail ? `${meta.bidderName} (${meta.bidderEmail})` : meta.bidderName);
  row("Bidder account ref.", r.bidderId, true);
  row("Submitted", `${new Date(r.submittedAt).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "medium" })} IST`);
  row("Revision", `${r.revision} (only your latest revision counts)`);
  doc.setFontSize(14);
  row("Sealed bid amount", formatAmount(r.amount, meta.currency));
  y += 2;

  section("Cryptographic commitment");
  row("Algorithm", "SHA-256 commitment; bid stored server-side with AES-256-GCM");
  row("Commitment (SHA-256)", `${r.commitment.slice(0, 32)}\n${r.commitment.slice(32)}`, true);
  row("Nonce (secret)", `${r.nonce.slice(0, 32)}\n${r.nonce.slice(32)}`, true);
  // Printed on deliberate line breaks (after "|") so it can be re-typed exactly: join the lines with no spaces.
  const message = commitmentMessage(r.auctionId, r.bidderId, r.amount, r.nonce);
  const [p1, p2, p3, p4, p5] = message.split("|");
  row("Committed message", `${p1}|${p2}|\n${p3}|${p4}|\n${p5}`, true);
  y += 2;

  section("How to verify independently");
  doc.setTextColor(20, 24, 33).setFont("helvetica", "normal").setFontSize(9);
  const steps = [
    "1. Join the three lines of the committed message above with no spaces or line breaks:",
    "   sbn-bid-v1|<auction reference>|<bidder account ref.>|<amount in paise>|<nonce>",
    "2. Compute its SHA-256 hash, e.g.  printf '%s' \"<message>\" | sha256sum",
    "3. The lowercase hex result must equal the commitment above.",
    "4. After the auction closes, open its results page: your commitment is listed with the",
    "   revealed amount. If both match this receipt, your bid was counted exactly as sealed.",
    "Keep the nonce private until the auction closes. Amounts are in paise in the message (1 rupee = 100 paise).",
  ];
  for (const s of steps) {
    const lines = doc.splitTextToSize(s, inner) as string[];
    doc.text(lines, M, y);
    y += lines.length * 4.6;
  }

  // Footer
  doc.setDrawColor(225, 222, 214).line(M, 280, W - M, 280);
  doc.setTextColor(...MUTED).setFontSize(8)
    .text(`Generated ${new Date().toISOString()} on the bidder's device. Silent Bid Network never decrypts a bid before closing.`, M, 285);
  return doc;
}

export async function downloadReceiptPdf(r: LocalReceipt, meta: ReceiptMeta): Promise<void> {
  const doc = await buildReceiptPdf(r, meta);
  doc.save(receiptFilename(r));
}
