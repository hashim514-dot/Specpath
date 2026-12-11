"use client";

import { useCallback, useEffect, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { API_BASE_URL, fetchBackendHealth } from "@/lib/api";

type HealthState =
  | { kind: "checking" }
  | { kind: "ok"; service: string }
  | { kind: "offline"; message: string };

export function BackendHealthBadge() {
  const [state, setState] = useState<HealthState>({ kind: "checking" });

  const check = useCallback(async () => {
    setState({ kind: "checking" });
    try {
      const data = await fetchBackendHealth();
      setState({ kind: "ok", service: data.service ?? "specpath-api" });
    } catch (err) {
      setState({
        kind: "offline",
        message: err instanceof Error ? err.message : "Unable to reach backend",
      });
    }
  }, []);

  useEffect(() => {
    void check();
  }, [check]);

  return (
    <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
      <span>Backend ({API_BASE_URL}):</span>
      {state.kind === "checking" && <Badge variant="secondary">Checking /health…</Badge>}
      {state.kind === "ok" && (
        <Badge variant="success">Connected · {state.service}</Badge>
      )}
      {state.kind === "offline" && (
        <>
          <Badge variant="warning">Offline</Badge>
          <Button variant="outline" size="sm" onClick={() => void check()}>
            Retry
          </Button>
        </>
      )}
    </div>
  );
}
