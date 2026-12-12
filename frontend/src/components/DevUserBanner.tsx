"use client";

import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

type DevUserBannerProps = {
  userId: string;
  onChange: (value: string) => void;
};

export function DevUserBanner({ userId, onChange }: DevUserBannerProps) {
  return (
    <div className="mb-6 rounded-lg border border-border bg-card p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Badge variant="warning">Temporary Dev Identity</Badge>
          <span className="text-xs text-muted-foreground">
            Sent as <code className="font-mono">X-User-Id</code> (authentication provider is
            pending SRS confirmation).
          </span>
        </div>
      </div>
      <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-center">
        <Label htmlFor="dev-user-id" className="shrink-0 text-xs text-muted-foreground">
          Learner User UUID:
        </Label>
        <Input
          id="dev-user-id"
          value={userId}
          onChange={(e) => onChange(e.target.value)}
          placeholder="Paste an existing users.id UUID from PostgreSQL (e.g. 00000000-...)"
          className="h-9 font-mono text-xs"
        />
      </div>
    </div>
  );
}
