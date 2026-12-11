import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function ResultsPage() {
  return (
    <main className="mx-auto max-w-4xl px-4 py-12">
      <Card>
        <CardHeader>
          <CardTitle className="font-display text-2xl">Track Verdicts (/results)</CardTitle>
          <CardDescription>
            Phase 1 foundation placeholder — verdicts will be fetched from the FastAPI rule engine
            (never computed on the frontend).
          </CardDescription>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">
          Planned output (SDD 6.8): Feasible, Feasible with workaround, or Not feasible locally
          alongside explanation panel and roadmap links.
        </CardContent>
      </Card>
    </main>
  );
}
