import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { useServerFn } from "@tanstack/react-start";
import { Nav } from "../components/Nav";
import { useHistory } from "../lib/store";
import { useAuth } from "../lib/auth";
import { clearAssessments, getAssessments, type SavedAssessment } from "../lib/history.functions";
import type { Machine, Profile } from "../lib/specpath-data";
import type { Result } from "../lib/rule-engine";

export const Route = createFileRoute("/history")({
  head: () => ({
    meta: [
      { title: "My saved assessments — SpecPath" },
      {
        name: "description",
        content: "Sign in to revisit your saved hardware assessments and verdicts on any device.",
      },
      { property: "og:title", content: "My saved assessments — SpecPath" },
      {
        property: "og:description",
        content: "Your assessment results, machine details and verdict history in one place.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: History,
});

const VERDICTS = [
  { name: "Feasible", color: "bg-success" },
  { name: "Feasible with workaround", color: "bg-warning" },
  { name: "Not feasible locally", color: "bg-destructive" },
];

// Safe date display: ISO and other parseable dates are formatted; legacy/unparseable strings are shown as stored.
function formatDate(value: string): string {
  const isIso = /^\d{4}-\d{2}-\d{2}T/.test(value);
  const t = Date.parse(value);
  if (isIso && !Number.isNaN(t)) return new Date(t).toLocaleString();
  return value || "Unknown date";
}

type Entry = { id: string; date: string; results: Result[]; machine?: Machine; profile?: Profile };

function History() {
  const { user, loading: authLoading, displayName } = useAuth();
  const [localHistory, setLocalHistory] = useHistory();
  const [saved, setSaved] = useState<SavedAssessment[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const fetchHistory = useServerFn(getAssessments);
  const clearCloudHistory = useServerFn(clearAssessments);

  useEffect(() => {
    if (!user) {
      setSaved([]);
      return;
    }
    let active = true;
    setLoading(true);
    setError("");
    fetchHistory()
      .then((rows) => {
        if (active) setSaved(rows);
      })
      .catch(() => {
        if (active) setError("History could not load. Please refresh and try again.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [user, fetchHistory]);

  // Signed-in students use cloud history; guests still see this browser's old local history.
  const entries: Entry[] = user
    ? saved
    : localHistory.map((h) => ({ id: h.date, date: h.date, results: h.results }));
  const all = entries.flatMap((h) => h.results);
  const count = (v: string) => all.filter((r) => r.verdict === v).length;
  const current = entries.find((e) => e.id === selected);

  async function clearAll() {
    if (!window.confirm("Delete all assessment history for this account?")) return;
    if (user) {
      try {
        await clearCloudHistory();
        setSaved([]);
        setSelected(null);
      } catch {
        setError("History could not be cleared. Please try again.");
      }
    } else {
      setLocalHistory([]);
      setSelected(null);
    }
  }

  return (
    <div className="min-h-screen">
      <Nav />
      <main className="mx-auto max-w-6xl px-4 py-10">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="font-mono text-sm text-primary">
              {user ? `☁ Cloud history · ${displayName}` : "📱 This device only"}
            </p>
            <h1 className="mt-1 font-display text-3xl font-bold">Assessment history</h1>
          </div>
          {entries.length > 0 && (
            <button onClick={clearAll} className="text-sm text-destructive hover:underline">
              Clear history
            </button>
          )}
        </div>

        {!authLoading && !user && (
          <div className="mt-5 rounded-lg border border-primary bg-card p-4 text-sm">
            <b>Want these results on another laptop or phone?</b> New assessments can sync to your
            account.{" "}
            <Link to="/auth" className="font-semibold text-primary hover:underline">
              Sign in or create an account →
            </Link>
          </div>
        )}
        {error && (
          <p className="mt-5 rounded-md bg-destructive p-3 text-sm text-destructive-foreground">
            {error}
          </p>
        )}
        {(loading || authLoading) && (
          <p className="mt-8 text-muted-foreground">Loading your saved assessments…</p>
        )}

        {!loading && !authLoading && (
          <>
            <section className="mt-6 grid gap-4 md:grid-cols-4">
              <div className="rounded-lg border border-border bg-card p-5">
                <div className="text-sm text-muted-foreground">Assessments</div>
                <div className="font-mono text-3xl font-bold">{entries.length}</div>
              </div>
              {VERDICTS.map((v) => (
                <div key={v.name} className="rounded-lg border border-border bg-card p-5">
                  <div className="text-sm text-muted-foreground">{v.name}</div>
                  <div className="font-mono text-3xl font-bold">{count(v.name)}</div>
                  <div className="mt-2 h-2 rounded-full bg-muted">
                    <div
                      className={`h-2 rounded-full ${v.color}`}
                      style={{ width: `${all.length ? (count(v.name) / all.length) * 100 : 0}%` }}
                    />
                  </div>
                </div>
              ))}
            </section>

            {entries.length === 0 && (
              <p className="mt-8 text-muted-foreground">
                No assessments yet. Run one from the Assess page.
              </p>
            )}
            <ul className="mt-8 space-y-3">
              {entries.map((h) => (
                <li key={h.id} className="rounded-lg border border-border bg-card p-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="font-mono text-xs text-muted-foreground">
                      {formatDate(h.date)}
                    </div>
                    <button
                      onClick={() => setSelected(selected === h.id ? null : h.id)}
                      className="rounded-md border border-primary px-3 py-1 text-sm font-semibold text-primary hover:bg-muted"
                    >
                      {selected === h.id ? "Hide results" : "View full results →"}
                    </button>
                  </div>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {h.results.map((r) => (
                      <span key={r.trackId} className="rounded-full bg-muted px-3 py-1 text-sm">
                        {r.trackName}: <b>{r.verdict}</b> (v{r.factVersion})
                      </span>
                    ))}
                  </div>
                  {selected === h.id && current && (
                    <div className="mt-5 border-t border-border pt-5">
                      {h.machine && h.profile ? (
                        <div className="grid gap-3 text-sm md:grid-cols-2">
                          <div className="rounded-md bg-muted p-3">
                            <b>Computer used</b>
                            <p className="mt-1">
                              {h.machine.ramGB} GB RAM · {h.machine.storageGB} GB free ·{" "}
                              {h.machine.cpuCores} CPU cores
                            </p>
                            <p>
                              {h.machine.os} ·{" "}
                              {h.machine.hasGPU
                                ? `${h.machine.vramGB} GB GPU memory`
                                : "No dedicated GPU"}
                            </p>
                          </div>
                          <div className="rounded-md bg-muted p-3">
                            <b>Learner profile</b>
                            <p className="mt-1">
                              {h.profile.interests.join(", ")} · {h.profile.skillLevel}
                            </p>
                            <p>
                              {h.profile.hoursPerWeek} hrs/week · Budget: {h.profile.budget}
                            </p>
                          </div>
                        </div>
                      ) : (
                        <p className="text-sm text-muted-foreground">
                          This older local entry contains verdicts only. New assessments also save
                          computer and profile details.
                        </p>
                      )}
                      <div className="mt-4 grid gap-3 md:grid-cols-2">
                        {h.results.map((r) => (
                          <article
                            key={r.trackId}
                            className="rounded-md border border-border p-4 text-sm"
                          >
                            <h2 className="font-semibold">{r.trackName}</h2>
                            <p className="mt-1 text-primary">{r.verdict}</p>
                            <ul className="mt-2 list-disc pl-5 text-muted-foreground">
                              {r.reasons.map((reason) => (
                                <li key={reason}>{reason}</li>
                              ))}
                            </ul>
                            {r.workaround && (
                              <p className="mt-2">
                                <b>Workaround:</b> {r.workaround}
                              </p>
                            )}
                          </article>
                        ))}
                      </div>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          </>
        )}
      </main>
    </div>
  );
}
