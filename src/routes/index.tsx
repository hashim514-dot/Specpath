import { createFileRoute, Link } from "@tanstack/react-router";
import { Nav } from "../components/Nav";

export const Route = createFileRoute("/")({
  head: () => ({
    meta: [
      { title: "SpecPath — Hardware-aware learning paths" },
      {
        name: "description",
        content: "Find out which tech tracks your computer can handle and get a learning roadmap.",
      },
      { property: "og:title", content: "SpecPath" },
      {
        property: "og:description",
        content: "Find out which tech tracks your computer can handle.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: Index,
});

const steps = [
  ["1", "Enter your machine", "RAM, storage, CPU, GPU and OS."],
  ["2", "Tell us about you", "Interests, skill level, budget and time."],
  ["3", "Get verdicts", "Feasible, Feasible with workaround, or Not feasible locally."],
  ["4", "Follow a roadmap", "Step-by-step plan with ranked free & paid resources."],
];

function Index() {
  return (
    <div className="min-h-screen">
      <Nav />
      <section className="mx-auto max-w-6xl px-4 py-20">
        <p className="font-mono text-sm text-primary">
          rules determine · knowledge informs · AI explains · you decide
        </p>
        <h1 className="font-display mt-4 max-w-3xl text-5xl font-bold leading-tight md:text-6xl">
          Can your laptop handle the tech career you want?
        </h1>
        <p className="mt-6 max-w-2xl text-lg text-muted-foreground">
          SpecPath checks your computer against each technology track and tells you what you can
          learn today — with workarounds when your hardware falls short.
        </p>
        <Link
          to="/assess"
          className="mt-8 inline-block rounded-md bg-primary px-6 py-3 font-semibold text-primary-foreground hover:opacity-90"
        >
          Start assessment →
        </Link>
      </section>
      <section className="mx-auto grid max-w-6xl gap-4 px-4 pb-20 md:grid-cols-4">
        {steps.map(([n, t, d]) => (
          <div key={n} className="rounded-lg border border-border bg-card p-5">
            <div className="font-mono text-3xl font-bold text-primary">{n}</div>
            <h3 className="mt-2 font-semibold">{t}</h3>
            <p className="mt-1 text-sm text-muted-foreground">{d}</p>
          </div>
        ))}
      </section>
    </div>
  );
}
