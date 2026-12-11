import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function ProfilePage() {
  return (
    <main className="mx-auto max-w-4xl px-4 py-12">
      <Card>
        <CardHeader>
          <CardTitle className="font-display text-2xl">Learner Profile (/profile)</CardTitle>
          <CardDescription>
            Phase 1 foundation placeholder — learner profile intake will connect to FastAPI in a
            later phase.
          </CardDescription>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">
          Planned fields (SDD 6.1): interests, current skills, budget (USD), hours per week, and
          free-first preference.
        </CardContent>
      </Card>
    </main>
  );
}
