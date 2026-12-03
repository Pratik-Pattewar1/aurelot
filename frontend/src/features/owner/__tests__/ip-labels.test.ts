import { describe, expect, it, vi } from "vitest";

vi.mock("@/lib/env", () => ({ env: { apiUrl: "http://api.test", supabaseUrl: "http://sb.test", supabasePublishableKey: "pk" } }));
const { ipText, location, NOT_RECORDED } = await import("../accounts");

const acc = (o: Partial<Parameters<typeof location>[0] & { ip_address: string | null }>) =>
  ({ city: null, region: null, country: null, geo_status: null, ip_address: null, ...o });

describe("Owner directory IP and location labels never invent data", () => {
  it("accounts created before capture: not recorded (distinct from a failed lookup)", () => {
    expect(ipText(acc({}))).toBe(NOT_RECORDED);
    expect(location(acc({}))).toBe(NOT_RECORDED);
  });
  it("local development: shows the real loopback/private address, labelled", () => {
    const a = acc({ ip_address: "127.0.0.1", geo_status: "private_ip" });
    expect(ipText(a)).toBe("127.0.0.1 (local/private network)");
    expect(location(a)).toMatch(/Local\/private network/);
  });
  it("failed lookup keeps the IP and says the lookup failed", () => {
    const a = acc({ ip_address: "8.8.8.8", geo_status: "lookup_failed" });
    expect(ipText(a)).toBe("8.8.8.8");
    expect(location(a)).toBe("Unavailable (lookup failed)");
  });
  it("successful lookup shows city, region, country", () => {
    expect(location(acc({ city: "Mountain View", region: "California", country: "United States", geo_status: "ok" })))
      .toBe("Mountain View, California, United States");
  });
});
