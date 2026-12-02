/**
 * Local copy of the bidder's own sealed bid (amount + nonce + commitment).
 * The server never decrypts a bid before closure, so the only place the
 * bidder's current amount can be shown during a live auction is this device.
 * Storage can be unavailable (private mode, blocked storage): every access is guarded.
 */

export interface LocalReceipt {
  auctionId: string;
  bidderId: string;
  amount: number;
  nonce: string;
  commitment: string;
  revision: number;
  submittedAt: string;
}

const key = (auctionId: string, bidderId: string) => `sbn.receipt.v1.${auctionId}.${bidderId}`;

export function loadReceipt(auctionId: string, bidderId: string): LocalReceipt | null {
  try {
    const raw = window.localStorage.getItem(key(auctionId, bidderId));
    if (!raw) return null;
    const parsed = JSON.parse(raw) as LocalReceipt;
    return parsed.auctionId === auctionId && parsed.bidderId === bidderId ? parsed : null;
  } catch {
    return null;
  }
}

export function saveReceipt(receipt: LocalReceipt): void {
  try {
    window.localStorage.setItem(key(receipt.auctionId, receipt.bidderId), JSON.stringify(receipt));
  } catch {
    // Storage unavailable: the bidder can still download the receipt file.
  }
}

export function downloadReceipt(receipt: LocalReceipt, title: string): void {
  const body = JSON.stringify(
    {
      about: "Silent Bid Network sealed-bid receipt. Keep it private until the auction closes.",
      auction: title,
      ...receipt,
      formula: "SHA-256('sbn-bid-v1|' + auctionId + '|' + bidderId + '|' + amount + '|' + nonce)",
    },
    null,
    2,
  );
  const url = URL.createObjectURL(new Blob([body], { type: "application/json" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = `sealed-bid-${receipt.auctionId.slice(0, 8)}-r${receipt.revision}.json`;
  a.click();
  URL.revokeObjectURL(url);
}
