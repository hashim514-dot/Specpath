// Deterministic rule engine: "rules determine, AI explains, user decides".
import type { Machine, Track, TrackFact, Resource, Profile } from "./specpath-data";

export type Verdict = "Feasible" | "Feasible with workaround" | "Not feasible locally";

export type Result = {
  trackId: string;
  trackName: string;
  verdict: Verdict;
  reasons: string[];
  workaround?: string;
  alternatives: string[];
  factVersion: number;
};

export function evaluateTrack(m: Machine, track: Track, fact: TrackFact): Result {
  const reasons: string[] = [];
  let hardFail = false; // OS problem cannot be fixed with a workaround

  if (!fact.allowedOS.includes(m.os)) {
    reasons.push(`${m.os} is not supported (needs ${fact.allowedOS.join(" / ")}).`);
    hardFail = true;
  }
  if (m.ramGB < fact.minRamGB) reasons.push(`RAM is ${m.ramGB} GB, needs ${fact.minRamGB} GB.`);
  if (m.storageGB < fact.minStorageGB)
    reasons.push(`Free storage is ${m.storageGB} GB, needs ${fact.minStorageGB} GB.`);
  if (m.cpuCores < fact.minCores)
    reasons.push(`CPU has ${m.cpuCores} cores, needs ${fact.minCores}.`);
  if (fact.needsGPU && !m.hasGPU) reasons.push("A dedicated GPU is required.");
  else if (fact.needsGPU && m.vramGB < fact.minVramGB)
    reasons.push(`GPU memory is ${m.vramGB} GB, needs ${fact.minVramGB} GB.`);

  let verdict: Verdict = "Feasible";
  if (reasons.length > 0)
    verdict = hardFail || reasons.length >= 3 ? "Not feasible locally" : "Feasible with workaround";

  const result: Result = {
    trackId: track.id,
    trackName: track.name,
    verdict,
    reasons: reasons.length ? reasons : ["Your machine meets all requirements."],
    alternatives: verdict === "Feasible" ? [] : track.alternatives,
    factVersion: fact.version,
  };
  if (verdict === "Feasible with workaround") result.workaround = track.workaround;
  return result;
}

// Template explanation (fallback for the AI explanation). It only repeats the stored verdict.
export function explain(r: Result): string {
  if (r.verdict === "Feasible")
    return `Good news! Your computer can run ${r.trackName} locally. You can start the roadmap right away.`;
  if (r.verdict === "Feasible with workaround")
    return `You can learn ${r.trackName}, but your computer has some limits: ${r.reasons.join(" ")} Workaround: ${r.workaround}`;
  return `${r.trackName} is not feasible on this computer: ${r.reasons.join(" ")} Try: ${r.alternatives.join(", ")}.`;
}

// Resource ranking: average of default rating and learner ratings; budget filter.
export function rankResources(
  list: Resource[],
  ratings: Record<string, number>,
  profile: Profile,
): Resource[] {
  const filtered = profile.budget === "Free only" ? list.filter((r) => r.type === "Free") : list;
  const score = (r: Resource) =>
    ratings[r.id] !== undefined ? (r.defaultRating + (ratings[r.id] ?? 0)) / 2 : r.defaultRating;
  return [...filtered].sort((a, b) => score(b) - score(a));
}

// Readiness score 0-100: how close the machine is to the track requirements.
export function readinessScore(m: Machine, f: TrackFact): number {
  const part = (have: number, need: number) => (need <= 0 ? 1 : Math.min(have / need, 1));
  const parts = [
    part(m.ramGB, f.minRamGB),
    part(m.storageGB, f.minStorageGB),
    part(m.cpuCores, f.minCores),
  ];
  if (f.needsGPU) parts.push(m.hasGPU ? part(m.vramGB, f.minVramGB) : 0);
  if (!f.allowedOS.includes(m.os)) parts.push(0);
  return Math.round((parts.reduce((a, b) => a + b, 0) / parts.length) * 100);
}

// Upgrade advisor: what to buy/change to make the track fully feasible.
export function upgradeAdvice(m: Machine, f: TrackFact): string[] {
  const tips: string[] = [];
  if (m.ramGB < f.minRamGB)
    tips.push(`Add ${f.minRamGB - m.ramGB} GB RAM (total ${f.minRamGB} GB).`);
  if (m.storageGB < f.minStorageGB)
    tips.push(`Free up or add ${f.minStorageGB - m.storageGB} GB storage.`);
  if (m.cpuCores < f.minCores) tips.push(`Use a CPU with at least ${f.minCores} cores.`);
  if (f.needsGPU && (!m.hasGPU || m.vramGB < f.minVramGB))
    tips.push(`Get a GPU with ${f.minVramGB} GB+ memory.`);
  if (!f.allowedOS.includes(m.os)) tips.push(`Switch to ${f.allowedOS.join(" or ")}.`);
  return tips;
}

// Auto-detect hardware from the browser (approximate values).
export function detectMachine(): Partial<Machine> {
  const nav = navigator as Navigator & { deviceMemory?: number };
  const ua = navigator.userAgent;
  const os: Machine["os"] = ua.includes("Mac")
    ? "macOS"
    : ua.includes("Linux")
      ? "Linux"
      : "Windows";
  const d: Partial<Machine> = { os, cpuCores: nav.hardwareConcurrency || 4 };
  if (nav.deviceMemory) d.ramGB = nav.deviceMemory; // browsers cap this at 8
  return d;
}

// Consistency check: AI text must mention the stored verdict and use only numbers from the reasons.
export function isConsistent(aiText: string, r: Result): boolean {
  if (!aiText.toLowerCase().includes(r.verdict.toLowerCase())) return false;
  const allowed = new Set(r.reasons.join(" ").match(/\d+/g) ?? []);
  const used = aiText.match(/\d+\s*GB/gi) ?? [];
  return used.every((u) => allowed.has(u.replace(/\D/g, "")));
}
