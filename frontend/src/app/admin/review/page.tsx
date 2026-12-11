import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function AdminReviewPage() {
  return (
    <main className="mx-auto max-w-4xl px-4 py-12">
      <Card>
        <CardHeader>
          <CardTitle className="font-display text-2xl">
            Reviewer Proposal Queue (/admin/review)
          </CardTitle>
          <CardDescription>
            Phase 1 foundation placeholder — reviewer-only proposal approval and rejection workflow
            will be implemented in a later phase.
          </CardDescription>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">
          Planned controls (SDD 6.6 &amp; 8.2): validator status, Approve (versioned publication),
          and Reject with mandatory reason.
        </CardContent>
      </Card>
    </main>
  );
}
