import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import { requiresSignIn } from "@/lib/route-access";

const source = (path: string) => readFileSync(fileURLToPath(new URL(path, import.meta.url)), "utf8");

describe("email pages", () => {
  it("keeps the unsubscribe page public and the preferences page protected", () => {
    expect(requiresSignIn("/email/unsubscribe")).toBe(false);
    expect(requiresSignIn("/account")).toBe(true);
  });

  it("only unsubscribes after an explicit click (link scanners must not unsubscribe anyone)", () => {
    const page = source("../unsubscribe-confirm.tsx");
    expect(page).toMatch(/useQuery\(\{[\s\S]*?\/email\/unsubscribe\?token=/);   // GET describes only
    const post = page.indexOf('method: "POST"');
    expect(post).toBeGreaterThan(-1);
    expect(page.slice(0, post)).toMatch(/useMutation\(\{\s*mutationFn/);         // POST lives in a mutation
    expect(page).toMatch(/onClick=\{\(\) => confirm\.mutate\(\)\}/);
  });

  it("never touches the Supabase Auth email flows", () => {
    for (const f of ["../../auth/components/register-form.tsx", "../../auth/components/forgot-password-form.tsx"]) {
      expect(source(f)).not.toMatch(/email-preferences|email\/unsubscribe/);
    }
  });
});
