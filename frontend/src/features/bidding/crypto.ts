/**
 * Browser side of the sealed-bid commitment (must match backend/app/core/bid_crypto.py).
 *
 *   C = SHA-256("sbn-bid-v1|<auction_id>|<bidder_id>|<amount_paise>|<nonce_hex>")
 *
 * The nonce is 32 bytes from the browser's CSPRNG, fresh for EVERY submission
 * (the server rejects re-used commitments). The commitment is computed here, so
 * the receipt the bidder keeps is something they derived themselves.
 */

const DOMAIN = "sbn-bid-v1";
const HEX64 = /^[0-9a-f]{64}$/;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
export const MAX_AMOUNT = 1_000_000_000_000;

function toHex(bytes: Uint8Array): string {
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

export function generateNonce(): string {
  const bytes = new Uint8Array(32);
  crypto.getRandomValues(bytes);
  return toHex(bytes);
}

export function commitmentMessage(auctionId: string, bidderId: string, amount: number, nonce: string): string {
  const a = auctionId.toLowerCase();
  const b = bidderId.toLowerCase();
  if (!UUID.test(a) || !UUID.test(b)) throw new Error("Invalid auction or bidder id");
  if (!Number.isSafeInteger(amount) || amount < 0 || amount > MAX_AMOUNT) throw new Error("Invalid amount");
  if (!HEX64.test(nonce)) throw new Error("Invalid nonce");
  return `${DOMAIN}|${a}|${b}|${amount}|${nonce}`;
}

export async function computeCommitment(auctionId: string, bidderId: string, amount: number, nonce: string): Promise<string> {
  const message = new TextEncoder().encode(commitmentMessage(auctionId, bidderId, amount, nonce));
  return toHex(new Uint8Array(await crypto.subtle.digest("SHA-256", message)));
}

export async function sealBid(auctionId: string, bidderId: string, amount: number) {
  const nonce = generateNonce();
  return { amount, nonce, commitment: await computeCommitment(auctionId, bidderId, amount, nonce) };
}

/** Anyone can re-check a revealed bid once results are published. */
export async function verifyReveal(
  auctionId: string, bidderId: string, amount: number, nonce: string, commitment: string,
): Promise<boolean> {
  try {
    return (await computeCommitment(auctionId, bidderId, amount, nonce)) === commitment;
  } catch {
    return false;
  }
}
