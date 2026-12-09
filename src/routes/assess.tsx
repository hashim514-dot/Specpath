import { createFileRoute, Link } from "@tanstack/react-router";
import { useState } from "react";
import { useServerFn } from "@tanstack/react-start";
import { aiExplain } from "../lib/ai-explain.functions";
import { Nav } from "../components/Nav";
import { INTERESTS, TRACKS, type Machine, type Profile } from "../lib/specpath-data";
import {
  evaluateTrack,
  explain,
  rankResources,
  readinessScore,
  upgradeAdvice,
  detectMachine,
  isConsistent,
  type Result,
} from "../lib/rule-engine";
import { useFacts, useHistory, useRatings } from "../lib/store";
import { useAuth } from "../lib/auth";
import { saveAssessment } from "../lib/history.functions";

export const Route = createFileRoute("/assess")({
  head: () => ({
    meta: [
      { title: "Assess your machine — SpecPath" },
      {
        name: "description",
        content: "Enter your hardware and profile to get feasibility verdicts and a roadmap.",
      },
      { property: "og:title", content: "Assess your machine — SpecPath" },
      { property: "og:description", content: "Get feasibility verdicts and a learning roadmap." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: Assess,
});

const input = "mt-1 w-full rounded-md border border-input bg-background px-3 py-2";
const badge: Record<string, string> = {
  Feasible: "bg-success text-success-foreground",
  "Feasible with workaround": "bg-warning text-warning-foreground",
  "Not feasible locally": "bg-destructive text-destructive-foreground",
};

function Assess() {
  const [facts] = useFacts();
  const [ratings, setRatings] = useRatings();
  const [history, setHistory] = useHistory();
  const [machine, setMachine] = useState<Machine>({
    ramGB: 8,
    storageGB: 100,
    cpuCores: 4,
    hasGPU: false,
    vramGB: 0,
    os: "Windows",
  });
  const [profile, setProfile] = useState<Profile>({
    interests: ["Web", "AI/ML"],
    skillLevel: "Beginner",
    budget: "Any",
    hoursPerWeek: 10,
  });
  const [results, setResults] = useState<Result[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [ai, setAi] = useState<Record<string, { text: string; source: string }>>({});
  const [aiLoading, setAiLoading] = useState<string | null>(null);
  const explainFn = useServerFn(aiExplain);
  const saveFn = useServerFn(saveAssessment);
  const { user } = useAuth();
  const [saveStatus, setSaveStatus] = useState("");

  async function askAI(r: Result) {
    setAiLoading(r.trackId);
    // The AI only supplies explanation text; the verdict always stays the rule-engine result `r`.
    let entry = {
      text: explain(r),
      source: "Template (AI unavailable — showing standard explanation)",
    };
    try {
      const payload = {
        trackName: r.trackName,
        verdict: r.verdict,
        reasons: r.reasons,
        skillLevel: profile.skillLevel,
        hoursPerWeek: profile.hoursPerWeek,
        ...(r.workaround ? { workaround: r.workaround } : {}),
      };
      const res = await explainFn({ data: payload });
      // If AI fails or contradicts the rule engine, keep the safe template text.
      if (res.ok && isConsistent(res.text, r))
        entry = { text: res.text, source: "AI mentor ✓ verified" };
      else entry = { text: explain(r), source: "Template (AI check failed)" };
    } catch (e) {
      console.error("AI mentor request failed", e);
    } finally {
      setAi((prev) => ({ ...prev, [r.trackId]: entry }));
      setAiLoading(null);
    }
  }

  async function runAssessment() {
    // Mirrors the server Zod schemas in history.functions.ts (positive / non-negative numbers).
    const valid = (n: number) => Number.isFinite(n);
    if (!valid(machine.ramGB) || machine.ramGB <= 0)
      return setError("RAM must be greater than 0 GB.");
    if (!valid(machine.storageGB) || machine.storageGB <= 0)
      return setError("Free storage must be greater than 0 GB.");
    if (!valid(machine.cpuCores) || machine.cpuCores <= 0)
      return setError("CPU cores must be greater than 0.");
    if (!valid(machine.vramGB) || machine.vramGB < 0)
      return setError("GPU memory cannot be negative.");
    if (!valid(profile.hoursPerWeek) || profile.hoursPerWeek <= 0)
      return setError("Hours per week must be greater than 0.");
    if (profile.interests.length === 0) return setError("Select at least one interest.");
    setError("");
    setSaveStatus("");
    const tracks = TRACKS.filter((t) => profile.interests.includes(t.interest));
    const res = tracks.map((t) =>
      evaluateTrack(
        machine,
        t,
        facts.find((f) => f.trackId === t.id)!,
      ),
    );
    setResults(res);
    setSelected(null);
    setHistory([{ date: new Date().toISOString(), results: res }, ...history].slice(0, 5));
    if (user) {
      setSaveStatus("Saving to your account…");
      try {
        await saveFn({ data: { machine, profile, results: res } });
        setSaveStatus("✓ Saved to your account — open History on any device.");
      } catch {
        setSaveStatus("Cloud save failed. A local copy is still available on this device.");
      }
    }
  }

  const num = (k: keyof Machine) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setMachine({ ...machine, [k]: Number(e.target.value) });
  const toggleInterest = (i: string) =>
    setProfile({
      ...profile,
      interests: profile.interests.includes(i)
        ? profile.interests.filter((x) => x !== i)
        : [...profile.interests, i],
    });

  const factOf = (id: string) => facts.find((f) => f.trackId === id)!;
  const score = (r: Result) => readinessScore(machine, factOf(r.trackId));
  const track = TRACKS.find((t) => t.id === selected);
  const result = results.find((r) => r.trackId === selected);

  return (
    <div className="min-h-screen">
      <Nav />
      <main className="mx-auto max-w-6xl px-4 py-10">
        <h1 className="font-display text-3xl font-bold">Assess your machine</h1>
        <div className="mt-6 grid gap-6 md:grid-cols-2">
          <section className="rounded-lg border border-border bg-card p-5">
            <h2 className="font-semibold">Hardware inventory</h2>
            <div className="mt-3 grid grid-cols-2 gap-3 text-sm">
              <label>
                RAM (GB)
                <input
                  type="number"
                  className={input}
                  value={machine.ramGB}
                  onChange={num("ramGB")}
                />
              </label>
              <label>
                Free storage (GB)
                <input
                  type="number"
                  className={input}
                  value={machine.storageGB}
                  onChange={num("storageGB")}
                />
              </label>
              <label>
                CPU cores
                <input
                  type="number"
                  className={input}
                  value={machine.cpuCores}
                  onChange={num("cpuCores")}
                />
              </label>
              <label>
                Operating system
                <select
                  className={input}
                  value={machine.os}
                  onChange={(e) => setMachine({ ...machine, os: e.target.value as Machine["os"] })}
                >
                  <option>Windows</option>
                  <option>Linux</option>
                  <option>macOS</option>
                </select>
              </label>
              <label className="flex items-center gap-2 pt-6">
                <input
                  type="checkbox"
                  checked={machine.hasGPU}
                  onChange={(e) => setMachine({ ...machine, hasGPU: e.target.checked })}
                />
                Dedicated GPU
              </label>
              <label>
                GPU memory (GB)
                <input
                  type="number"
                  className={input}
                  value={machine.vramGB}
                  disabled={!machine.hasGPU}
                  onChange={num("vramGB")}
                />
              </label>
            </div>
          </section>
          <section className="rounded-lg border border-border bg-card p-5">
            <h2 className="font-semibold">Learner profile</h2>
            <p className="mt-3 text-sm">Interests</p>
            <div className="mt-1 flex flex-wrap gap-2">
              {INTERESTS.map((i) => (
                <button
                  key={i}
                  onClick={() => toggleInterest(i)}
                  className={`rounded-full border px-3 py-1 text-sm ${profile.interests.includes(i) ? "border-primary bg-primary text-primary-foreground" : "border-border"}`}
                >
                  {i}
                </button>
              ))}
            </div>
            <div className="mt-3 grid grid-cols-3 gap-3 text-sm">
              <label>
                Skill level
                <select
                  className={input}
                  value={profile.skillLevel}
                  onChange={(e) =>
                    setProfile({ ...profile, skillLevel: e.target.value as Profile["skillLevel"] })
                  }
                >
                  <option>Beginner</option>
                  <option>Intermediate</option>
                  <option>Advanced</option>
                </select>
              </label>
              <label>
                Budget
                <select
                  className={input}
                  value={profile.budget}
                  onChange={(e) =>
                    setProfile({ ...profile, budget: e.target.value as Profile["budget"] })
                  }
                >
                  <option>Free only</option>
                  <option>Low</option>
                  <option>Any</option>
                </select>
              </label>
              <label>
                Hours / week
                <input
                  type="number"
                  className={input}
                  value={profile.hoursPerWeek}
                  onChange={(e) => setProfile({ ...profile, hoursPerWeek: Number(e.target.value) })}
                />
              </label>
            </div>
          </section>
        </div>
        <button
          onClick={() => setMachine({ ...machine, ...detectMachine() })}
          className="mt-4 rounded-md border border-primary px-4 py-2 text-sm font-semibold text-primary hover:bg-muted"
        >
          ⚡ Auto-detect my PC
        </button>
        {error && <p className="mt-4 text-destructive">{error}</p>}
        <button
          onClick={runAssessment}
          className="ml-3 mt-6 rounded-md bg-primary px-6 py-3 font-semibold text-primary-foreground hover:opacity-90"
        >
          Check feasibility
        </button>
        {saveStatus && (
          <p className="mt-3 text-sm text-primary" role="status">
            {saveStatus}
          </p>
        )}
        {!user && results.length > 0 && (
          <p className="mt-3 text-sm text-muted-foreground">
            This copy is saved only in this browser.{" "}
            <Link to="/auth" className="font-semibold text-primary hover:underline">
              Sign in to sync new assessments across devices →
            </Link>
          </p>
        )}

        {results.length > 0 && (
          <section className="mt-10">
            <div className="flex items-center justify-between">
              <h2 className="font-display text-2xl font-bold">Results</h2>
              <button
                onClick={() => window.print()}
                className="rounded-md border border-border px-4 py-2 text-sm hover:bg-muted"
              >
                🖨 Download / print report
              </button>
            </div>
            <p className="mt-1 text-sm text-muted-foreground">
              Best match for you:{" "}
              <b className="text-primary">
                {[...results].sort((a, b) => score(b) - score(a))[0]?.trackName}
              </b>
            </p>
            <div className="mt-4 grid gap-4 md:grid-cols-2">
              {results.map((r) => (
                <div key={r.trackId} className="rounded-lg border border-border bg-card p-5">
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="text-lg font-semibold">{r.trackName}</h3>
                    <span
                      className={`shrink-0 rounded-full px-3 py-1 text-xs font-semibold ${badge[r.verdict]}`}
                    >
                      {r.verdict}
                    </span>
                  </div>
                  <div className="mt-3">
                    <div className="flex justify-between text-xs">
                      <span>Readiness</span>
                      <span>{score(r)}%</span>
                    </div>
                    <div className="mt-1 h-2 rounded-full bg-muted">
                      <div
                        className="h-2 rounded-full bg-primary"
                        style={{ width: `${score(r)}%` }}
                      />
                    </div>
                  </div>
                  <p className="mt-3 text-sm text-muted-foreground">{explain(r)}</p>
                  {upgradeAdvice(machine, factOf(r.trackId)).length > 0 && (
                    <div className="mt-3 rounded-md bg-muted p-3 text-sm">
                      <b>💡 Upgrade advisor</b>
                      <ul className="mt-1 list-disc pl-5">
                        {upgradeAdvice(machine, factOf(r.trackId)).map((t) => (
                          <li key={t}>{t}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {ai[r.trackId] ? (
                    <div className="mt-3 rounded-md border border-primary p-3 text-sm">
                      <div className="font-mono text-xs text-primary">
                        🤖 {ai[r.trackId]!.source}
                      </div>
                      <p className="mt-1">{ai[r.trackId]!.text}</p>
                    </div>
                  ) : (
                    <button
                      onClick={() => askAI(r)}
                      disabled={aiLoading === r.trackId}
                      className="mt-3 rounded-md border border-primary px-3 py-1 text-sm text-primary hover:bg-muted disabled:opacity-50"
                    >
                      {aiLoading === r.trackId ? "AI is thinking..." : "🤖 Ask AI mentor"}
                    </button>
                  )}
                  <p className="mt-2 font-mono text-xs text-muted-foreground">
                    fact version v{r.factVersion}
                  </p>
                  <button
                    onClick={() => setSelected(r.trackId)}
                    className="mt-3 text-sm font-semibold text-primary hover:underline"
                  >
                    View roadmap →
                  </button>
                </div>
              ))}
            </div>
          </section>
        )}

        {track && result && (
          <section className="mt-10 rounded-lg border border-border bg-card p-6">
            <h2 className="font-display text-2xl font-bold">Roadmap: {track.name}</h2>
            <p className="text-sm text-muted-foreground">
              About {track.roadmap.length * Math.ceil(40 / Math.max(profile.hoursPerWeek, 1))} weeks
              at {profile.hoursPerWeek} hrs/week
            </p>
            <ol className="mt-4 space-y-4">
              {result.workaround && (
                <li className="rounded-md border border-warning p-4">
                  <b>Step 0 — Setup workaround:</b> {result.workaround}
                </li>
              )}
              {track.roadmap.map((s, i) => (
                <li key={s.step} className="rounded-md border border-border p-4">
                  <b>
                    Step {i + 1} — {s.step}
                  </b>
                  <ul className="mt-2 space-y-2">
                    {rankResources(s.resources, ratings, profile).map((res) => (
                      <li key={res.id} className="flex flex-wrap items-center gap-2 text-sm">
                        <a
                          href={res.url}
                          target="_blank"
                          rel="noreferrer"
                          className="text-primary hover:underline"
                        >
                          {res.title}
                        </a>
                        <span className="rounded bg-muted px-2 text-xs">{res.type}</span>
                        <span className="text-xs text-muted-foreground">★ {res.defaultRating}</span>
                        <span className="ml-auto flex gap-1">
                          {[1, 2, 3, 4, 5].map((n) => (
                            <button
                              key={n}
                              aria-label={`Rate ${n}`}
                              onClick={() => setRatings({ ...ratings, [res.id]: n })}
                              className={
                                (ratings[res.id] ?? 0) >= n
                                  ? "text-primary"
                                  : "text-muted-foreground"
                              }
                            >
                              ★
                            </button>
                          ))}
                        </span>
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ol>
          </section>
        )}
      </main>
    </div>
  );
}
