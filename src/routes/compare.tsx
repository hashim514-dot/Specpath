import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";
import { Nav } from "../components/Nav";
import { TRACKS, type Machine } from "../lib/specpath-data";
import { evaluateTrack, readinessScore } from "../lib/rule-engine";
import { useFacts } from "../lib/store";

export const Route = createFileRoute("/compare")({
  head: () => ({
    meta: [
      { title: "Compare laptops — SpecPath" },
      {
        name: "description",
        content: "Compare two computers side by side for every tech track before you buy.",
      },
      { property: "og:title", content: "Compare laptops — SpecPath" },
      { property: "og:description", content: "Compare two computers for every tech track." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: Compare,
});

const input = "mt-1 w-full rounded-md border border-input bg-background px-2 py-1";

function MachineForm({ title, m, set }: { title: string; m: Machine; set: (m: Machine) => void }) {
  const num = (k: keyof Machine) => (e: React.ChangeEvent<HTMLInputElement>) =>
    set({ ...m, [k]: Number(e.target.value) });
  return (
    <div className="rounded-lg border border-border bg-card p-4 text-sm">
      <h2 className="font-semibold">{title}</h2>
      <div className="mt-2 grid grid-cols-2 gap-2">
        <label>
          RAM (GB)
          <input type="number" className={input} value={m.ramGB} onChange={num("ramGB")} />
        </label>
        <label>
          Storage (GB)
          <input type="number" className={input} value={m.storageGB} onChange={num("storageGB")} />
        </label>
        <label>
          CPU cores
          <input type="number" className={input} value={m.cpuCores} onChange={num("cpuCores")} />
        </label>
        <label>
          GPU memory (GB, 0 = none)
          <input
            type="number"
            className={input}
            value={m.vramGB}
            onChange={(e) =>
              set({ ...m, vramGB: Number(e.target.value), hasGPU: Number(e.target.value) > 0 })
            }
          />
        </label>
      </div>
    </div>
  );
}

function Compare() {
  const [facts] = useFacts();
  const [a, setA] = useState<Machine>({
    ramGB: 8,
    storageGB: 256,
    cpuCores: 4,
    hasGPU: false,
    vramGB: 0,
    os: "Windows",
  });
  const [b, setB] = useState<Machine>({
    ramGB: 16,
    storageGB: 512,
    cpuCores: 8,
    hasGPU: true,
    vramGB: 6,
    os: "Windows",
  });

  const rows = TRACKS.map((t) => {
    const f = facts.find((x) => x.trackId === t.id)!;
    return {
      name: t.name,
      ra: evaluateTrack(a, t, f),
      rb: evaluateTrack(b, t, f),
      sa: readinessScore(a, f),
      sb: readinessScore(b, f),
    };
  });
  const totalA = rows.reduce((s, r) => s + r.sa, 0);
  const totalB = rows.reduce((s, r) => s + r.sb, 0);

  return (
    <div className="min-h-screen">
      <Nav />
      <main className="mx-auto max-w-6xl px-4 py-10">
        <h1 className="font-display text-3xl font-bold">Compare two laptops</h1>
        <p className="text-muted-foreground">
          Planning to buy a laptop? See which one opens more tech careers for you.
        </p>
        <div className="mt-6 grid gap-4 md:grid-cols-2">
          <MachineForm title="Laptop A" m={a} set={setA} />
          <MachineForm title="Laptop B" m={b} set={setB} />
        </div>
        <div className="mt-6 overflow-x-auto rounded-lg border border-border bg-card">
          <table className="w-full text-sm">
            <thead className="bg-muted text-left">
              <tr>
                <th className="p-3">Track</th>
                <th>Laptop A</th>
                <th>Laptop B</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.name} className="border-t border-border">
                  <td className="p-3">{r.name}</td>
                  <td className={r.sa >= r.sb ? "font-semibold text-primary" : ""}>
                    {r.ra.verdict} ({r.sa}%)
                  </td>
                  <td className={r.sb >= r.sa ? "font-semibold text-primary" : ""}>
                    {r.rb.verdict} ({r.sb}%)
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-6 text-lg">
          🏆 Winner:{" "}
          <b className="text-primary">
            {totalA === totalB ? "Both are equal" : totalA > totalB ? "Laptop A" : "Laptop B"}
          </b>
        </p>
      </main>
    </div>
  );
}
