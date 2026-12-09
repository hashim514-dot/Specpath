import { describe, it, expect } from "vitest";
import { evaluateTrack } from "../lib/rule-engine";
import { TRACKS, INITIAL_FACTS, type Machine } from "../lib/specpath-data";

const strong: Machine = {
  ramGB: 32,
  storageGB: 500,
  cpuCores: 8,
  hasGPU: true,
  vramGB: 8,
  os: "Windows",
};
const ml = TRACKS.find((t) => t.id === "ml")!;
const mlFact = INITIAL_FACTS.find((f) => f.trackId === "ml")!;

describe("rule engine", () => {
  it("strong machine is Feasible", () => {
    expect(evaluateTrack(strong, ml, mlFact).verdict).toBe("Feasible");
  });
  it("one or two missing requirements gives a workaround", () => {
    const r = evaluateTrack({ ...strong, hasGPU: false, vramGB: 0 }, ml, mlFact);
    expect(r.verdict).toBe("Feasible with workaround");
    expect(r.workaround).toBeDefined();
  });
  it("three or more missing requirements is Not feasible locally", () => {
    const weak: Machine = {
      ramGB: 4,
      storageGB: 10,
      cpuCores: 2,
      hasGPU: false,
      vramGB: 0,
      os: "Windows",
    };
    expect(evaluateTrack(weak, ml, mlFact).verdict).toBe("Not feasible locally");
  });
  it("stores the fact version used", () => {
    expect(evaluateTrack(strong, ml, { ...mlFact, version: 3 }).factVersion).toBe(3);
  });
});

import { readinessScore, upgradeAdvice } from "../lib/rule-engine";
describe("readiness and upgrades", () => {
  it("strong machine scores 100 and needs no upgrades", () => {
    expect(readinessScore(strong, mlFact)).toBe(100);
    expect(upgradeAdvice(strong, mlFact)).toEqual([]);
  });
  it("half the RAM lowers the score and suggests RAM", () => {
    const m = { ...strong, ramGB: 8 };
    expect(readinessScore(m, mlFact)).toBeLessThan(100);
    expect(upgradeAdvice(m, mlFact)[0]).toContain("8 GB RAM");
  });
});

import { isConsistent, evaluateTrack as ev } from "../lib/rule-engine";
describe("AI consistency check", () => {
  const r = ev({ ...strong, ramGB: 8 }, ml, mlFact); // reasons mention 8 and 16 GB
  it("accepts text with the same verdict and numbers", () => {
    expect(isConsistent(`${r.verdict}: you have 8 GB but need 16 GB.`, r)).toBe(true);
  });
  it("rejects text with a different verdict", () => {
    expect(isConsistent("Feasible! Great machine.", r)).toBe(false);
  });
  it("rejects invented hardware numbers", () => {
    expect(isConsistent(`${r.verdict}: you need 64 GB RAM.`, r)).toBe(false);
  });
});
