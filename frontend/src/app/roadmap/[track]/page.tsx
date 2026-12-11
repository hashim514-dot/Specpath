import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default async function RoadmapPage({
  params,
}: {
  params: Promise<{ track: string }>;
}) {
  const { track } = await params;

  return (
    <main className="mx-auto max-w-4xl px-4 py-12">
      <Card>
        <CardHeader>
          <CardTitle className="font-display text-2xl">Learning Roadmap: {track}</CardTitle>
          <CardDescription>
            Phase 1 foundation placeholder — ordered steps, ranked free/paid resources, and rating
            controls will load from FastAPI.
          </CardDescription>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">
          Route parameter resolved: <code className="font-mono text-primary">/roadmap/{track}</code>
        </CardContent>
      </Card>
    </main>
  );
}
