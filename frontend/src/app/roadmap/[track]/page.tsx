"use client";

import Link from "next/link";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { useParams, useSearchParams } from "next/navigation";
import { DevUserBanner } from "@/components/DevUserBanner";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError, getTrackRoadmap, submitResourceRating, type TrackRoadmapResponse } from "@/lib/api";
import { getDevUserId, getSavedMachineId, setDevUserId } from "@/lib/session";

const UUID_REGEX = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function verdictBadgeVariant(verdict: string): "success" | "warning" | "destructive" | "secondary" {
  if (verdict === "Feasible") return "success";
  if (verdict === "Feasible with workaround") return "warning";
  if (verdict === "Not feasible locally") return "destructive";
  return "secondary";
}

function RoadmapContent() {
  const params = useParams<{ track: string }>();
  const searchParams = useSearchParams();

  const trackParam = decodeURIComponent(params.track ?? "");
  const queryMachineId = searchParams.get("machine_id")?.trim() || "";
  const queryResultId = searchParams.get("result_id")?.trim() || "";

  const [userId, setUserIdState] = useState("");
  const [data, setData] = useState<TrackRoadmapResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [ratingBusyId, setRatingBusyId] = useState<string | null>(null);
  const [ratingError, setRatingError] = useState("");
  const lastLoadKeyRef = useRef("");

  const loadRoadmap = useCallback(
    async (uid: string, track: string, machineId: string, resultId: string) => {
      if (!track || !UUID_REGEX.test(uid.trim())) return;
      setLoading(true);
      setError("");
      try {
        const res = await getTrackRoadmap(track, uid.trim(), {
          ...(machineId ? { machineId } : {}),
          ...(resultId ? { resultId } : {}),
        });
        setData(res);
      } catch (err) {
        setData(null);
        if (err instanceof ApiError) {
          setError(err.message);
        } else {
          setError(
            "Could not reach the FastAPI backend on http://127.0.0.1:8000. Check that the server is running.",
          );
        }
      } finally {
        setLoading(false);
      }
    },
    [],
  );

  useEffect(() => {
    setUserIdState(getDevUserId());
  }, []);

  useEffect(() => {
    const trimmed = userId.trim();
    if (!trimmed || !UUID_REGEX.test(trimmed)) {
      lastLoadKeyRef.current = "";
      if (!trimmed) {
        setData(null);
        setError("");
      }
      return;
    }
    const machineId = queryMachineId || getSavedMachineId();
    const key = `${trimmed}:${trackParam}:${machineId}:${queryResultId}`;
    if (key === lastLoadKeyRef.current) return;
    lastLoadKeyRef.current = key;
    void loadRoadmap(trimmed, trackParam, machineId, queryResultId);
  }, [userId, trackParam, queryMachineId, queryResultId, loadRoadmap]);

  function handleUserIdChange(value: string) {
    setUserIdState(value);
    setDevUserId(value);
  }

  async function handleRate(resourceId: string, score: number) {
    const trimmed = userId.trim();
    if (!UUID_REGEX.test(trimmed)) return;
    setRatingBusyId(resourceId);
    setRatingError("");
    try {
      await submitResourceRating(resourceId, score, trimmed);
      const machineId = queryMachineId || getSavedMachineId();
      await loadRoadmap(trimmed, trackParam, machineId, queryResultId);
    } catch (err) {
      if (err instanceof ApiError) {
        setRatingError(err.message);
      } else {
        setRatingError("Could not submit rating. Check that the backend is running.");
      }
    } finally {
      setRatingBusyId(null);
    }
  }

  return (
    <main className="mx-auto max-w-4xl px-4 py-10">
      <DevUserBanner userId={userId} onChange={handleUserIdChange} />

      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl font-bold">
            {data ? `Learning Roadmap: ${data.track_name}` : `Learning Roadmap: ${trackParam}`}
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Ordered learning steps and curated Free / Paid resources from PostgreSQL.
          </p>
        </div>
        {data?.verdict && (
          <Badge variant={verdictBadgeVariant(data.verdict)}>{data.verdict}</Badge>
        )}
      </div>

      {!UUID_REGEX.test(userId.trim()) ? (
        <Card>
          <CardHeader>
            <CardTitle>Enter a temporary Dev User UUID</CardTitle>
            <CardDescription>
              Provide a valid <code className="font-mono">users.id</code> UUID above to load the
              learning roadmap for this track.
            </CardDescription>
          </CardHeader>
        </Card>
      ) : loading ? (
        <Card>
          <CardContent className="p-6 text-sm text-muted-foreground">
            Loading roadmap steps and resources…
          </CardContent>
        </Card>
      ) : error ? (
        <div
          role="alert"
          className="rounded-md border border-destructive bg-destructive/15 p-4 text-sm text-foreground"
        >
          {error}
        </div>
      ) : !data || !data.content_available || data.steps.length === 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>Roadmap content unavailable</CardTitle>
            <CardDescription>
              No roadmap steps are currently stored for this technology track. SpecPath does not
              fabricate learning steps or resources.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Link href="/results" className={buttonVariants({ variant: "outline", size: "sm" })}>
              ← Back to results
            </Link>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          {data.workaround_steps.length > 0 && (
            <Card className="border-warning/60 bg-warning/10">
              <CardHeader>
                <div className="flex items-center justify-between gap-2">
                  <CardTitle className="text-base">Step 0 — Setup Workaround</CardTitle>
                  <Badge variant="warning">Required before starting</Badge>
                </div>
                <CardDescription className="text-foreground">
                  {data.workaround_steps.join(" ")}
                </CardDescription>
              </CardHeader>
            </Card>
          )}

          {ratingError && (
            <div
              role="alert"
              className="rounded-md border border-destructive bg-destructive/15 p-3 text-sm text-foreground"
            >
              {ratingError}
            </div>
          )}

          {data.steps.map((step) => (
            <Card key={step.id}>
              <CardHeader>
                <CardTitle className="text-lg">
                  Step {step.position} — {step.title}
                </CardTitle>
                {step.description && <CardDescription>{step.description}</CardDescription>}
              </CardHeader>
              <CardContent>
                {step.resources.length === 0 ? (
                  <p className="text-xs text-muted-foreground">
                    No active resources linked to this step yet.
                  </p>
                ) : (
                  <ul className="space-y-2">
                    {step.resources.map((res) => (
                      <li
                        key={res.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border bg-muted/20 px-3 py-2 text-sm"
                      >
                        <div className="flex flex-wrap items-center gap-2">
                          <a
                            href={res.url}
                            target="_blank"
                            rel="noreferrer"
                            className="font-medium text-primary hover:underline"
                          >
                            {res.title}
                          </a>
                          <Badge variant={res.is_free ? "success" : "secondary"}>
                            {res.is_free ? "Free" : "Paid"}
                          </Badge>
                        </div>
                        <div className="flex flex-wrap items-center gap-3">
                          <span className="font-mono text-xs text-muted-foreground">
                            ★ {res.score.toFixed(1)}
                            {res.rating_count > 0 ? ` (${res.rating_count})` : ""}
                          </span>
                          <div
                            className="flex items-center gap-0.5"
                            role="group"
                            aria-label={`Rate ${res.title}`}
                          >
                            {[1, 2, 3, 4, 5].map((star) => {
                              const active = (res.user_rating ?? 0) >= star;
                              const isBusy = ratingBusyId === res.id;
                              return (
                                <button
                                  key={star}
                                  type="button"
                                  disabled={isBusy}
                                  aria-label={`Rate ${res.title} ${star} out of 5`}
                                  onClick={() => void handleRate(res.id, star)}
                                  className={`px-0.5 text-base leading-none transition-colors disabled:opacity-50 ${
                                    active
                                      ? "text-primary"
                                      : "text-muted-foreground hover:text-foreground"
                                  }`}
                                >
                                  ★
                                </button>
                              );
                            })}
                          </div>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>
          ))}

          <div className="pt-2">
            <Link href="/results" className={buttonVariants({ variant: "outline", size: "sm" })}>
              ← Back to results
            </Link>
          </div>
        </div>
      )}
    </main>
  );
}

export default function RoadmapPage() {
  return (
    <Suspense
      fallback={
        <main className="mx-auto max-w-4xl px-4 py-10 text-sm text-muted-foreground">
          Loading roadmap…
        </main>
      }
    >
      <RoadmapContent />
    </Suspense>
  );
}
