import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";

import { describe, expect, it } from "vitest";

/**
 * Guards against a class of bug that shipped twice (the unread badge and the photo "Cover" badge):
 * a className that paints text in the SAME brand colour as its own background, making it invisible.
 * Only unprefixed utilities are compared (hover:/dark:/data-* variants apply in other states).
 */
const TOKENS = ["oxblood", "carbon", "stone", "paper", "plinth", "live", "ember", "white"];
const SRC = join(__dirname, "..", "..");

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (name === "node_modules" || name === "__tests__") return [];
    return statSync(path).isDirectory() ? files(path) : /\.tsx?$/.test(name) ? [path] : [];
  });
}

function sameColourPairs(source: string): string[] {
  const found: string[] = [];
  for (const [literal] of source.matchAll(/"[^"\n]*"|`[^`]*`/g)) {
    const classes = new Set(literal.replace(/["`]/g, "").split(/\s+/));
    for (const token of TOKENS) {
      if (classes.has(`bg-${token}`) && classes.has(`text-${token}`)) found.push(`${token}: ${literal.slice(0, 90)}`);
    }
  }
  return found;
}

describe("contrast guard", () => {
  it("detects a same-colour text/background pair", () => {
    expect(sameColourPairs('<span className="bg-oxblood px-1 text-oxblood">3</span>')).toHaveLength(1);
    expect(sameColourPairs('<span className="bg-oxblood px-1 text-white hover:text-oxblood">3</span>')).toHaveLength(0);
  });

  it("no component paints text in the same colour as its own background", () => {
    const problems = files(SRC).flatMap((f) => sameColourPairs(readFileSync(f, "utf8")).map((p) => `${relative(SRC, f)} → ${p}`));
    expect(problems).toEqual([]);
  });
});
