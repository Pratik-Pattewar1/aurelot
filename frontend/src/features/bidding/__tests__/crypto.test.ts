import { describe, expect, it } from "vitest";

import { commitmentMessage, computeCommitment, generateNonce, sealBid, verifyReveal } from "../crypto";

// Same vector as backend/tests/test_bid_crypto.py (computed independently with sha256sum).
const VECTOR = {
  auctionId: "11111111-2222-4333-8444-555555555555",
  bidderId: "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
  amount: 250050,
  nonce: "000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f",
  commitment: "29da797758008f2357fd08bb38595b7ece1ea7ad5c663bb49c1318d41736190e",
};

describe("sealed-bid commitment (cross-language vector)", () => {
  it("matches the backend's known answer", async () => {
    const c = await computeCommitment(VECTOR.auctionId, VECTOR.bidderId, VECTOR.amount, VECTOR.nonce);
    expect(c).toBe(VECTOR.commitment);
  });

  it("canonicalises uuid case like the backend", async () => {
    const c = await computeCommitment(VECTOR.auctionId.toUpperCase(), VECTOR.bidderId.toUpperCase(), VECTOR.amount, VECTOR.nonce);
    expect(c).toBe(VECTOR.commitment);
  });

  it.each([
    ["amount", 250051],
    ["nonce", "01".repeat(32)],
    ["auctionId", "11111111-2222-4333-8444-555555555556"],
  ])("changes when %s changes", async (field, value) => {
    const v = { ...VECTOR, [field]: value };
    expect(await computeCommitment(v.auctionId, v.bidderId, v.amount as number, v.nonce as string)).not.toBe(VECTOR.commitment);
  });

  it.each([
    [{ amount: -1 }], [{ amount: 1.5 }], [{ amount: Number.MAX_SAFE_INTEGER }],
    [{ nonce: "AB".repeat(32) }], [{ nonce: "ab".repeat(31) }], [{ auctionId: "not-a-uuid" }],
  ])("rejects invalid input %j", (override) => {
    const v = { ...VECTOR, ...override };
    expect(() => commitmentMessage(v.auctionId, v.bidderId, v.amount, v.nonce)).toThrow();
  });
});

describe("nonces", () => {
  it("are 64 lowercase hex chars and unique", () => {
    const seen = new Set(Array.from({ length: 200 }, generateNonce));
    expect(seen.size).toBe(200);
    for (const n of seen) expect(n).toMatch(/^[0-9a-f]{64}$/);
  });

  it("sealing the same amount twice yields different commitments", async () => {
    const a = await sealBid(VECTOR.auctionId, VECTOR.bidderId, 1000);
    const b = await sealBid(VECTOR.auctionId, VECTOR.bidderId, 1000);
    expect(a.commitment).not.toBe(b.commitment);
    expect(await verifyReveal(VECTOR.auctionId, VECTOR.bidderId, 1000, a.nonce, a.commitment)).toBe(true);
    expect(await verifyReveal(VECTOR.auctionId, VECTOR.bidderId, 1001, a.nonce, a.commitment)).toBe(false);
  });
});
