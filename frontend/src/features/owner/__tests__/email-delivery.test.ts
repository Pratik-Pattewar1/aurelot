import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import { errorText, MODE_TEXT, templateLabel } from "../email-delivery-text";

const migration = readFileSync(
  fileURLToPath(new URL("../../../../../database/migrations/022_email_outbox.sql", import.meta.url)), "utf8");
const TEMPLATES = [...migration.matchAll(/^\s*\('([a-z_]+)',\s*'[a-z]+\.[a-z_]+',/gm)].map((m) => m[1]);

describe("email delivery text", () => {
  it("has a readable label for every mapped email template", () => {
    expect(TEMPLATES).toHaveLength(17);
    for (const t of TEMPLATES) expect(templateLabel(t)).not.toBe(t);
  });

  it("explains error codes without ever needing provider text", () => {
    expect(errorText(null)).toBe("—");
    expect(errorText("http_429")).toBe("Provider rate limit (429)");
    expect(errorText("http_503")).toBe("Provider unavailable (503)");
    expect(errorText("http_422")).toBe("Rejected by provider (422)");
    expect(errorText("network")).toMatch(/Network/);
    expect(errorText("recipient_suspended")).toBe("recipient_suspended");
  });

  it("states plainly that log mode never sends", () => {
    expect(MODE_TEXT.log).toMatch(/never sent/);
    expect(MODE_TEXT.sandbox).toMatch(/allow-listed/);
  });
});
