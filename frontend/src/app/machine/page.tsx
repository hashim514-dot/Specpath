import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function MachinePage() {
  return (
    <main className="mx-auto max-w-4xl px-4 py-12">
      <Card>
        <CardHeader>
          <CardTitle className="font-display text-2xl">Machine Inventory (/machine)</CardTitle>
          <CardDescription>
            Phase 1 foundation placeholder — hardware capture and edit form will be wired to
            FastAPI in the next phase.
          </CardDescription>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">
          Planned fields (SDD 6.1): CPU model, RAM (GB), GPU model, GPU memory (GB), storage (GB),
          and operating system with detected/edited indicators.
        </CardContent>
      </Card>
    </main>
  );
}
