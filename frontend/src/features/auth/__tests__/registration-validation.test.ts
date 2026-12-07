import { describe, expect, it } from "vitest";

import { validate } from "../registration-validation";

describe("registration field validation (Figma 04 · 08)", () => {
  it("accepts a complete form", () => {
    expect(validate("Asha Rao", "asha@example.com", "long-enough")).toEqual({});
  });
  it("reports each invalid field with the approved message", () => {
    const e = validate(" ", "name@", "short");
    expect(e.fullName).toBe("Enter your full name.");
    expect(e.email).toBe("Enter a valid email address.");
    expect(e.password).toMatch(/at least 8 characters/);
  });
});
