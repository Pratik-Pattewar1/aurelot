/**
 * Branded, printable PDF receipt for a sealed bid (generated in the browser).
 *
 * The server never decrypts a live bid, so the amount and nonce exist only on the
 * bidder's own device: this receipt can only be produced by, and for, that bidder.
 * It contains everything needed to verify the commitment independently.
 */
import type { jsPDF as JsPDF } from "jspdf";

import { LOGO_AUREL, LOGO_SEAL, LOGO_SYMBOL, LOGO_T, LOGO_VIEWBOX } from "@/lib/brand-paths";

import { commitmentMessage } from "./crypto";
import type { LocalReceipt } from "./receipt-store";

export interface ReceiptMeta {
  auctionTitle: string;
  bidderName: string;
  bidderEmail: string | null;
  currency: string;
}

// AURELOT palette (Figma 06 "Sealed Bid Receipt").
const CARBON: [number, number, number] = [22, 22, 26];
const STONE: [number, number, number] = [232, 230, 225];
const PLINTH: [number, number, number] = [217, 214, 207];
const OXBLOOD: [number, number, number] = [110, 30, 43];
const EMBER: [number, number, number] = [218, 76, 37];
const MUTED: [number, number, number] = [91, 89, 83];

type Op = [cmd: string, ...args: number[]];

/** Minimal absolute SVG path parser (M, L, H, V, C, Z): enough for the outlined logo vectors. */
export function parseSvgPath(d: string): Op[] {
  const tokens = d.match(/[MLHVCZ]|-?\d*\.?\d+(?:e-?\d+)?/gi) ?? [];
  const ops: Op[] = [];
  let i = 0, cmd = "", x = 0, y = 0;
  const num = () => Number(tokens[i++]);
  while (i < tokens.length) {
    if (/[MLHVCZ]/i.test(tokens[i])) cmd = tokens[i++].toUpperCase();
    if (cmd === "M") { x = num(); y = num(); ops.push(["M", x, y]); cmd = "L"; }
    else if (cmd === "L") { x = num(); y = num(); ops.push(["L", x, y]); }
    else if (cmd === "H") { x = num(); ops.push(["L", x, y]); }
    else if (cmd === "V") { y = num(); ops.push(["L", x, y]); }
    else if (cmd === "C") { const c = [num(), num(), num(), num(), num(), num()]; x = c[4]; y = c[5]; ops.push(["C", ...c]); }
    else if (cmd === "Z") { ops.push(["Z"]); }
    else i++; // unknown token: skip safely
  }
  return ops;
}

/** Draw the approved logo lockup as vectors (symbol in Ember, wordmark in Carbon). */
function drawLogo(doc: JsPDF, left: number, top: number, width: number) {
  const k = width / LOGO_VIEWBOX.width;
  const draw = (d: string, color: [number, number, number]) => {
    doc.setFillColor(...color);
    for (const [c, ...v] of parseSvgPath(d)) {
      if (c === "M") doc.moveTo(left + v[0] * k, top + v[1] * k);
      else if (c === "L") doc.lineTo(left + v[0] * k, top + v[1] * k);
      else if (c === "C") doc.curveTo(left + v[0] * k, top + v[1] * k, left + v[2] * k, top + v[3] * k, left + v[4] * k, top + v[5] * k);
      else doc.close();
    }
    doc.fill();
  };
  draw(LOGO_SYMBOL, EMBER);
  for (const d of [LOGO_AUREL, LOGO_SEAL, LOGO_T]) draw(d, CARBON);
}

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
  const W = 210, M = 14, inner = W - 2 * M, COL2 = 107;
  const ref = receiptReference(r);

  // Header: logo lockup, private-record marker, Oxblood rule.
  drawLogo(doc, M, 8, 44);
  doc.setFont("courier", "normal").setFontSize(8.5).setTextColor(...OXBLOOD).text("PRIVATE RECORD  /  01", W - M, 17, { align: "right" });
  doc.setDrawColor(...OXBLOOD).setLineWidth(0.5).line(M, 25, W - M, 25).setLineWidth(0.2);

  doc.setFont("times", "normal").setFontSize(30).setTextColor(...CARBON).text("Sealed Bid Receipt", M, 40);
  doc.setFont("helvetica", "normal").setFontSize(9).setTextColor(...MUTED).text(`Receipt reference ${ref} · Revision ${r.revision}`, M, 47);

  // Confidentiality block.
  doc.setFillColor(...STONE).rect(M, 53, inner, 18, "F");
  doc.setFont("courier", "normal").setFontSize(8.5).setTextColor(...OXBLOOD).text("CONFIDENTIAL · KEEP PRIVATE UNTIL THE AUCTION CLOSES", M + 4, 60);
  doc.setFont("helvetica", "normal").setFontSize(9.5).setTextColor(...CARBON)
    .text(doc.splitTextToSize("This document contains your own bid and private verification data. Do not share the nonce or exact message.", inner - 8) as string[], M + 4, 66);

  let y = 84;
  const section = (no: string, title: string) => {
    doc.setFont("helvetica", "normal").setFontSize(15).setTextColor(...CARBON).text(`${no}   ${title}`, M, y);
    doc.setDrawColor(...PLINTH).line(M, y + 3.5, W - M, y + 3.5);
    y += 11;
  };
  /** Label above value; returns the height used. */
  const field = (x: number, top: number, w: number, label: string, value: string, font: "body" | "mono" | "display" = "body") => {
    doc.setFont("helvetica", "normal").setFontSize(8.5).setTextColor(...MUTED).text(label, x, top);
    if (font === "display") doc.setFont("times", "normal").setFontSize(24);
    else if (font === "mono") doc.setFont("courier", "normal").setFontSize(8.5);
    else doc.setFont("helvetica", "normal").setFontSize(10);
    doc.setTextColor(...CARBON);
    const lines = doc.splitTextToSize(value, w) as string[];
    const lh = font === "display" ? 9 : 4.6;
    doc.text(lines, x, top + (font === "display" ? 9 : 5.5));
    return (font === "display" ? 12 : 7) + lines.length * lh;
  };

  section("01", "Auction and bid");
  const submitted = `${new Date(r.submittedAt).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "medium" })} IST`;
  let left = y, right = y;
  left += field(M, left, COL2 - M - 6, "Auction", meta.auctionTitle);
  left += field(M, left, COL2 - M - 6, "Auction reference", r.auctionId, "mono");
  left += field(M, left, COL2 - M - 6, "Bidder account reference", r.bidderId, "mono");
  left += field(M, left, COL2 - M - 6, "Revision", `${r.revision} (only your latest revision counts)`);
  right += field(COL2, right, W - M - COL2, "Sealed bid amount", formatAmount(r.amount, meta.currency), "display");
  right += field(COL2, right, W - M - COL2, "Bidder", meta.bidderEmail ? `${meta.bidderName} (${meta.bidderEmail})` : meta.bidderName);
  right += field(COL2, right, W - M - COL2, "Submitted", submitted);
  right += field(COL2, right, W - M - COL2, "Status at submission", "Accepted · sealed");
  y = Math.max(left, right) + 2;

  section("02", "Cryptographic commitment");
  doc.setFont("helvetica", "normal").setFontSize(9).setTextColor(...MUTED)
    .text("SHA-256 commitment · Bid stored server-side with AES-256-GCM.", M, y - 2);
  // Printed on deliberate line breaks (after "|") so it can be re-typed exactly: join the lines with no spaces.
  const message = commitmentMessage(r.auctionId, r.bidderId, r.amount, r.nonce);
  const [p1, p2, p3, p4, p5] = message.split("|");
  const panel: [string, string[]][] = [
    ["SHA-256 commitment", [r.commitment.slice(0, 32), r.commitment.slice(32)]],
    ["Committed message · confidential", [`${p1}|${p2}|`, `${p3}|${p4}|`, p5]],
    ["Nonce / secret · confidential", [r.nonce.slice(0, 32), r.nonce.slice(32)]],
  ];
  const panelTop = y + 2;
  const panelH = panel.reduce((h, [, lines]) => h + 7 + lines.length * 4.4, 4);
  doc.setFillColor(...STONE).rect(M, panelTop, inner, panelH, "F");
  let py = panelTop + 6;
  for (const [label, lines] of panel) {
    doc.setFont("helvetica", "normal").setFontSize(8.5).setTextColor(...MUTED).text(label, M + 4, py);
    doc.setFont("courier", "normal").setFontSize(9).setTextColor(...CARBON).text(lines, M + 4, py + 5);
    py += 7 + lines.length * 4.4;
  }
  y = panelTop + panelH + 10;

  section("03", "Verify independently");
  doc.setFont("helvetica", "normal").setFontSize(9).setTextColor(...CARBON);
  const steps = [
    "1. Copy the exact committed message. Join its three printed lines with no spaces or line breaks and do not change separators:",
    "   sbn-bid-v1|<auction reference>|<bidder account ref.>|<amount in paise>|<nonce>  (1 rupee = 100 paise)",
    "2. Compute its SHA-256 digest, e.g.  printf '%s' \"<message>\" | sha256sum  and compare the lowercase hexadecimal result with the commitment above.",
    "3. After the auction closes, compare the commitment and revealed amount with the auction result. Only the latest valid revision counts.",
    "Keep the nonce private until the auction closes.",
  ];
  for (const step of steps) {
    const lines = doc.splitTextToSize(step, inner) as string[];
    doc.text(lines, M, y);
    y += lines.length * 4.4 + 1.2;
  }

  // Footer
  doc.setDrawColor(...PLINTH).line(M, 282, W - M, 282);
  doc.setFont("helvetica", "normal").setFontSize(7.5).setTextColor(...MUTED)
    .text(`Generated ${new Date().toISOString()} on the bidder's device. AURELOT never decrypts a bid before closing.`, M, 287);
  doc.setFont("courier", "normal").setFontSize(7.5).setTextColor(...OXBLOOD).text("AURELOT  /  CONFIDENTIAL", W - M, 287, { align: "right" });
  return doc;
}

export async function downloadReceiptPdf(r: LocalReceipt, meta: ReceiptMeta): Promise<void> {
  const doc = await buildReceiptPdf(r, meta);
  doc.save(receiptFilename(r));
}
