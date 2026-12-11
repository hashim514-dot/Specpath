import Link from "next/link";
import { BackendHealthBadge } from "@/components/BackendHealthBadge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const STEPS = [
  {
    number: "1",
    title: "Machine",
    description: "Hardware inventory, fully editable with clear field validation.",
  },
  {
    number: "2",
    title: "Profile",
    description: "Interests, current skills, budget, and weekly study hours.",
  },
  {
    number: "3",
    title: "Verdict",
    description: "Feasible, Feasible with workaround, or Not feasible locally.",
  },
];

export default function HomePage() {
  return (
    <main className="mx-auto max-w-6xl px-4 py-16">
      <section className="space-y-6">
        <p className="font-mono text-sm text-primary">
          rules determine · knowledge informs · machine learning ranks · AI explains · user decides
        </p>
        <h1 className="font-display max-w-3xl text-4xl font-bold leading-tight md:text-5xl">
          Find the tech path your computer can actually support
        </h1>
        <p className="max-w-2xl text-base text-muted-foreground md:text-lg">
          Enter your machine specifications and learning goals. Deterministic backend rules decide
          feasibility while AI only explains the stored result.
        </p>
        <div className="flex flex-wrap items-center gap-4 pt-2">
          <Link href="/machine" className={buttonVariants({ size: "lg" })}>
            Scan my machine
          </Link>
          <BackendHealthBadge />
        </div>
      </section>

      <section className="mt-14 grid gap-4 md:grid-cols-3">
        {STEPS.map((step) => (
          <Card key={step.number}>
            <CardHeader>
              <div className="font-mono text-2xl font-bold text-primary">{step.number}</div>
              <CardTitle>{step.title}</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-sm text-muted-foreground">{step.description}</p>
            </CardContent>
          </Card>
        ))}
      </section>
    </main>
  );
}
