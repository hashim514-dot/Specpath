import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";
import { Nav } from "../components/Nav";
import { TRACKS, type TrackFact } from "../lib/specpath-data";
import { useFacts, useProposals } from "../lib/store";

export const Route = createFileRoute("/admin")({
  head: () => ({
    meta: [
      { title: "Knowledge base admin — SpecPath" },
      { name: "description", content: "Review, approve and publish track requirement facts." },
      { property: "og:title", content: "Knowledge base admin — SpecPath" },
      { property: "og:description", content: "Review and publish track requirement facts." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: Admin,
});

const input = "w-20 rounded border border-input bg-background px-2 py-1";

function Admin() {
  const [facts, setFacts] = useFacts();
  const [proposals, setProposals] = useProposals();
  const [trackId, setTrackId] = useState("web");
  const [draft, setDraft] = useState({ minRamGB: 8, minStorageGB: 50, note: "" });

  function propose() {
    const current = facts.find((f) => f.trackId === trackId)!;
    const fact: TrackFact = {
      ...current,
      minRamGB: draft.minRamGB,
      minStorageGB: draft.minStorageGB,
      version: current.version + 1,
    };
    setProposals([
      {
        id: String(Date.now()),
        fact,
        note: draft.note || "Updated requirement",
        status: "Pending",
      },
      ...proposals,
    ]);
  }

  function review(id: string, approve: boolean) {
    const p = proposals.find((x) => x.id === id)!;
    // Validation: values must be positive before publishing.
    if (approve && (p.fact.minRamGB <= 0 || p.fact.minStorageGB <= 0))
      return alert("Validation failed: values must be positive.");
    if (approve) setFacts(facts.map((f) => (f.trackId === p.fact.trackId ? p.fact : f)));
    setProposals(
      proposals.map((x) => (x.id === id ? { ...x, status: approve ? "Approved" : "Rejected" } : x)),
    );
  }

  const name = (id: string) => TRACKS.find((t) => t.id === id)?.name ?? id;

  return (
    <div className="min-h-screen">
      <Nav />
      <main className="mx-auto max-w-6xl px-4 py-10">
        <h1 className="font-display text-3xl font-bold">Knowledge base</h1>
        <p className="text-muted-foreground">Only approved facts are used by the rule engine.</p>

        <h2 className="mt-8 font-semibold">Published facts</h2>
        <div className="mt-2 overflow-x-auto rounded-lg border border-border bg-card">
          <table className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-3">Track</th>
                <th>RAM</th>
                <th>Storage</th>
                <th>Cores</th>
                <th>GPU</th>
                <th>OS</th>
                <th>Version</th>
              </tr>
            </thead>
            <tbody>
              {facts.map((f) => (
                <tr key={f.trackId} className="border-t border-border">
                  <td className="p-3">{name(f.trackId)}</td>
                  <td>{f.minRamGB} GB</td>
                  <td>{f.minStorageGB} GB</td>
                  <td>{f.minCores}</td>
                  <td>{f.needsGPU ? `Yes (${f.minVramGB} GB)` : "No"}</td>
                  <td>{f.allowedOS.join(", ")}</td>
                  <td className="font-mono">v{f.version}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <h2 className="mt-8 font-semibold">Propose a fact update</h2>
        <div className="mt-2 flex flex-wrap items-end gap-3 rounded-lg border border-border bg-card p-4 text-sm">
          <label>
            Track
            <br />
            <select
              className="rounded border border-input bg-background px-2 py-1"
              value={trackId}
              onChange={(e) => setTrackId(e.target.value)}
            >
              {TRACKS.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Min RAM
            <br />
            <input
              type="number"
              className={input}
              value={draft.minRamGB}
              onChange={(e) => setDraft({ ...draft, minRamGB: Number(e.target.value) })}
            />
          </label>
          <label>
            Min storage
            <br />
            <input
              type="number"
              className={input}
              value={draft.minStorageGB}
              onChange={(e) => setDraft({ ...draft, minStorageGB: Number(e.target.value) })}
            />
          </label>
          <label className="grow">
            Reason
            <br />
            <input
              className="w-full rounded border border-input bg-background px-2 py-1"
              value={draft.note}
              onChange={(e) => setDraft({ ...draft, note: e.target.value })}
            />
          </label>
          <button
            onClick={propose}
            className="rounded-md bg-primary px-4 py-2 font-semibold text-primary-foreground"
          >
            Submit proposal
          </button>
        </div>

        <h2 className="mt-8 font-semibold">Proposals</h2>
        {proposals.length === 0 && (
          <p className="text-sm text-muted-foreground">No proposals yet.</p>
        )}
        <ul className="mt-2 space-y-2">
          {proposals.map((p) => (
            <li
              key={p.id}
              className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-card p-4 text-sm"
            >
              <b>{name(p.fact.trackId)}</b>
              <span>
                RAM {p.fact.minRamGB} GB · Storage {p.fact.minStorageGB} GB · v{p.fact.version}
              </span>
              <span className="text-muted-foreground">“{p.note}”</span>
              <span className="ml-auto font-semibold">{p.status}</span>
              {p.status === "Pending" && (
                <>
                  <button
                    onClick={() => review(p.id, true)}
                    className="rounded bg-success px-3 py-1 text-success-foreground"
                  >
                    Approve
                  </button>
                  <button
                    onClick={() => review(p.id, false)}
                    className="rounded bg-destructive px-3 py-1 text-destructive-foreground"
                  >
                    Reject
                  </button>
                </>
              )}
            </li>
          ))}
        </ul>
      </main>
    </div>
  );
}
