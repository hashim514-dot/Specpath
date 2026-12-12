"use client";

import Link from "next/link";
import { Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  Compass,
  Cpu,
  HelpCircle,
  MonitorOff,
  Sparkles,
  Wrench,
  XCircle,
} from "lucide-react";
import { DevUserBanner } from "@/components/DevUserBanner";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  ApiError,
  explainAssessmentResult,
  getAssessment,
  type AssessmentResponse,
  type TrackAssessmentResultResponse,
} from "@/lib/api";
import { getDevUserId, getSavedAssessmentId, setDevUserId } from "@/lib/session";

type TrackGuideEntry = {
  whatItIs: string;
  whatYouBuild: string;
};

const TRACK_GUIDE: Record<string, TrackGuideEntry> = {
  web: {
    whatItIs: "Designing and building websites and web applications that run in a browser.",
    whatYouBuild:
      "Personal portfolios, interactive dashboards, e-commerce sites, and full-stack web apps.",
  },
  mobile: {
    whatItIs: "Creating smartphone and tablet applications for Android devices.",
    whatYouBuild:
      "Utility apps, campus tools, location-aware mobile apps, and offline-capable Android software.",
  },
  ml: {
    whatItIs: "Teaching computers to recognize patterns, predict outcomes, and work with AI models.",
    whatYouBuild:
      "Image classifiers, recommendation tools, text/chat assistants, and predictive data models.",
  },
  data: {
    whatItIs: "Cleaning, exploring, and visualizing data to answer real-world questions.",
    whatYouBuild:
      "Interactive charts, business reports, trend analyses, and cleaned datasets.",
  },
  games: {
    whatItIs: "Building interactive 2D and 3D games and real-time simulations.",
    whatYouBuild:
      "2D platformers, 3D worlds, physics prototypes, and playable desktop or mobile games.",
  },
  cyber: {
    whatItIs: "Protecting computers, networks, and applications from security threats.",
    whatYouBuild:
      "Security audits, safe lab environments, network traffic checks, and vulnerability reports.",
  },
};

const HARDWARE_GLOSSARY = [
  {
    term: "RAM (Memory)",
    meaning:
      "Short-term working space your computer uses while apps are open. More RAM lets heavier tools run smoothly at the same time.",
  },
  {
    term: "CPU Cores",
    meaning:
      "Individual processing units inside your main processor. More cores help your computer compile code and multitask faster.",
  },
  {
    term: "Free Storage",
    meaning:
      "Available space on your drive for installing coding editors, SDKs, libraries, and your project files.",
  },
  {
    term: "GPU (Graphics Card)",
    meaning:
      "A dedicated chip for rendering 3D graphics and accelerating heavy math such as AI model training.",
  },
  {
    term: "VRAM (Video Memory)",
    meaning:
      "Fast memory built into a dedicated GPU, used to hold 3D textures or machine learning models.",
  },
  {
    term: "Operating System (OS)",
    meaning:
      "Your main system software (Windows, Linux, or macOS), which determines which developer tools run natively.",
  },
];

const ALL_HARDWARE_CRITERIA: { key: string; label: string }[] = [
  { key: "os", label: "Operating System" },
  { key: "ram", label: "RAM (Memory)" },
  { key: "storage", label: "Free Storage" },
  { key: "cpu_cores", label: "CPU Cores" },
  { key: "gpu", label: "Dedicated GPU" },
  { key: "vram", label: "GPU Video Memory (VRAM)" },
];

const FIELD_LABELS: Record<string, string> = {
  ram_gb: "RAM (GB)",
  storage_gb: "Free storage (GB)",
  cpu_cores: "CPU cores",
  has_gpu: "Dedicated GPU (Yes/No)",
  gpu_vram_gb: "GPU VRAM (GB)",
  os: "Operating System",
};

function formatFieldLabel(field: string): string {
  return FIELD_LABELS[field] ?? field;
}

function verdictBadgeVariant(verdict: string): "success" | "warning" | "destructive" | "secondary" {
  if (verdict === "Feasible") return "success";
  if (verdict === "Feasible with workaround") return "warning";
  if (verdict === "Not feasible locally") return "destructive";
  return "secondary";
}

function verdictPlainSummary(verdict: string): string {
  if (verdict === "Feasible") {
    return "Your computer meets all published requirements. You can install the tools and learn locally.";
  }
  if (verdict === "Feasible with workaround") {
    return "Your computer misses at least one requirement, but an approved workaround lets you continue.";
  }
  if (verdict === "Not feasible locally") {
    return "Your computer does not meet the local hardware requirements and no approved workaround covers the gap.";
  }
  return "Assessment verdict recorded by the backend Rule Engine.";
}

function verdictCardBorder(verdict: string): string {
  if (verdict === "Feasible") return "border-t-4 border-t-emerald-500";
  if (verdict === "Feasible with workaround") return "border-t-4 border-t-amber-500";
  if (verdict === "Not feasible locally") return "border-t-4 border-t-rose-500";
  return "";
}

function VerdictIcon({ verdict }: { verdict: string }) {
  if (verdict === "Feasible") {
    return <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-500" aria-hidden="true" />;
  }
  if (verdict === "Feasible with workaround") {
    return <AlertTriangle className="h-5 w-5 shrink-0 text-amber-500" aria-hidden="true" />;
  }
  if (verdict === "Not feasible locally") {
    return <XCircle className="h-5 w-5 shrink-0 text-rose-500" aria-hidden="true" />;
  }
  return <HelpCircle className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />;
}

function templateSummary(item: TrackAssessmentResultResponse): string {
  const base = `${item.verdict}: ${item.reasons.join(" ")}`;
  if (item.workarounds.length > 0) {
    return `${base} Approved workaround: ${item.workarounds.join(" ")}`;
  }
  return base;
}

function getNextStepText(item: TrackAssessmentResultResponse): string {
  if (item.verdict === "Feasible") {
    return "Open the learning roadmap to start Step 1 on your computer.";
  }
  if (item.verdict === "Feasible with workaround") {
    return "Open the roadmap and follow Step 0 (approved workaround) before starting the learning steps.";
  }
  return "Review the suggested alternatives or open the roadmap to see what this field covers.";
}

function ResultsContent() {
  const searchParams = useSearchParams();
  const queryId = searchParams.get("id") ?? "";

  const [userId, setUserIdState] = useState("");
  const [lookupId, setLookupId] = useState("");
  const [data, setData] = useState<AssessmentResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [explainBusyId, setExplainBusyId] = useState<string | null>(null);
  const [explainSources, setExplainSources] = useState<Record<string, "gemini" | "template">>({});
  const [explainErrors, setExplainErrors] = useState<Record<string, string>>({});

  const loadAssessment = useCallback(async (id: string, uid: string) => {
    if (!id.trim()) return;
    if (!uid.trim()) {
      setError("Please enter your Learner User UUID above to load saved assessment results.");
      return;
    }

    setLoading(true);
    setError("");
    try {
      const res = await getAssessment(id.trim(), uid.trim());
      setData(res);
    } catch (err) {
      setData(null);
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Could not reach the FastAPI backend. Check that it is running on port 8000.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const uid = getDevUserId();
    const initialId = queryId || getSavedAssessmentId();
    setUserIdState(uid);
    setLookupId(initialId);
    if (initialId && uid) {
      void loadAssessment(initialId, uid);
    }
  }, [queryId, loadAssessment]);

  function handleUserIdChange(value: string) {
    setUserIdState(value);
    setDevUserId(value);
  }

  function handleLookupSubmit(e: React.FormEvent) {
    e.preventDefault();
    void loadAssessment(lookupId, userId);
  }

  async function handleExplain(resultId: string) {
    if (!userId.trim()) {
      setExplainErrors((prev) => ({
        ...prev,
        [resultId]: "Enter your Learner User UUID above before requesting an explanation.",
      }));
      return;
    }

    setExplainBusyId(resultId);
    setExplainErrors((prev) => {
      const next = { ...prev };
      delete next[resultId];
      return next;
    });

    try {
      const res = await explainAssessmentResult(resultId, userId.trim());
      setData((prev) => {
        if (!prev) return prev;
        return {
          ...prev,
          results: prev.results.map((item) =>
            item.id === resultId ? { ...item, explanation: res.explanation } : item,
          ),
        };
      });
      setExplainSources((prev) => ({ ...prev, [resultId]: res.source }));
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? err.message
          : "Could not reach the FastAPI backend to generate an explanation.";
      setExplainErrors((prev) => ({ ...prev, [resultId]: msg }));
    } finally {
      setExplainBusyId(null);
    }
  }

  const feasibleCount = data?.results.filter((r) => r.verdict === "Feasible").length ?? 0;
  const workaroundCount =
    data?.results.filter((r) => r.verdict === "Feasible with workaround").length ?? 0;
  const notFeasibleCount =
    data?.results.filter((r) => r.verdict === "Not feasible locally").length ?? 0;

  return (
    <main className="mx-auto max-w-6xl px-4 py-10">
      <DevUserBanner userId={userId} onChange={handleUserIdChange} />

      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl font-bold">Your Learning Path Compatibility</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            See which technology fields match your computer, why each verdict was given, and your
            next step. Verdicts come exclusively from the deterministic Rule Engine.
          </p>
        </div>

        <form onSubmit={handleLookupSubmit} className="flex items-center gap-2">
          <Input
            value={lookupId}
            onChange={(e) => setLookupId(e.target.value)}
            placeholder="Assessment or Machine UUID"
            className="h-9 w-64 font-mono text-xs"
          />
          <Button type="submit" variant="outline" size="sm" disabled={loading || !lookupId.trim()}>
            Load
          </Button>
        </form>
      </div>

      {/* Beginner-friendly glossary */}
      <details className="mb-6 rounded-lg border border-border bg-card p-4 text-sm">
        <summary className="flex cursor-pointer items-center gap-2 font-medium text-foreground">
          <Cpu className="h-4 w-4 text-primary" aria-hidden="true" />
          New to hardware terms? Click to view simple definitions (RAM, CPU cores, GPU, VRAM)
        </summary>
        <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {HARDWARE_GLOSSARY.map((entry) => (
            <div key={entry.term} className="rounded-md border border-border bg-background/60 p-3">
              <p className="font-medium text-foreground">{entry.term}</p>
              <p className="mt-1 text-xs text-muted-foreground">{entry.meaning}</p>
            </div>
          ))}
        </div>
      </details>

      {loading && (
        <Card>
          <CardContent className="p-6 text-sm text-muted-foreground">
            Loading your compatibility results…
          </CardContent>
        </Card>
      )}

      {error && (
        <div
          role="alert"
          className="mb-6 rounded-md border border-destructive bg-destructive/15 p-4 text-sm text-foreground"
        >
          {error}
        </div>
      )}

      {!loading && !error && !data && (
        <Card>
          <CardHeader>
            <CardTitle>No assessment loaded yet</CardTitle>
            <CardDescription>
              Start at Machine Inventory to detect or enter your computer specs (or select no
              computer), complete your Learner Profile, and run an assessment.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Link href="/machine" className={buttonVariants()}>
              Go to Machine Inventory
            </Link>
          </CardContent>
        </Card>
      )}

      {!loading && data && (
        <div className="space-y-6">
          {/* STATE 1: No computer reported */}
          {data.has_device === false ? (
            <Card className="border-t-4 border-t-sky-500 bg-sky-500/5">
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <MonitorOff className="h-5 w-5 text-sky-500" aria-hidden="true" />
                    <CardTitle>No Computer Reported</CardTitle>
                  </div>
                  <Badge variant="secondary">No Local Device</Badge>
                </div>
                <CardDescription>
                  {data.message ??
                    "You indicated that you do not have a computer. Local hardware feasibility was not evaluated, and no verdicts were fabricated."}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-5 text-sm">
                <div className="rounded-md border border-border bg-background/70 p-3 text-xs text-muted-foreground">
                  Because you do not currently have a computer to test, SpecPath does not assign{" "}
                  <strong>Feasible</strong> or <strong>Not feasible locally</strong> verdicts. You
                  can still browse the learning roadmaps below to understand what each field covers.
                </div>

                {data.available_tracks && data.available_tracks.length > 0 ? (
                  <div className="space-y-3">
                    <p className="font-medium text-foreground">Explore Learning Roadmaps</p>
                    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                      {data.available_tracks.map((track) => {
                        const guide = TRACK_GUIDE[track.track_slug];
                        return (
                          <div
                            key={track.track_id}
                            className="flex flex-col justify-between rounded-md border border-border bg-background/80 p-4"
                          >
                            <div className="space-y-2">
                              <p className="font-semibold text-foreground">{track.track_name}</p>
                              {guide && (
                                <p className="text-xs text-muted-foreground">{guide.whatItIs}</p>
                              )}
                              {track.published_workarounds.length > 0 && (
                                <div className="rounded border border-amber-500/40 bg-amber-500/10 p-2">
                                  <p className="text-[11px] font-medium text-foreground">
                                    Approved Workaround
                                  </p>
                                  <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-muted-foreground">
                                    {track.published_workarounds.map((wa) => (
                                      <li key={wa}>{wa}</li>
                                    ))}
                                  </ul>
                                </div>
                              )}
                            </div>
                            <div className="mt-4 flex justify-end">
                              <Link
                                href={`/roadmap/${encodeURIComponent(track.track_slug || track.track_id)}?machine_id=${encodeURIComponent(data.machine_id)}`}
                                className={buttonVariants({ variant: "outline", size: "sm" })}
                              >
                                Open roadmap <ArrowRight className="ml-1.5 h-3.5 w-3.5" />
                              </Link>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                ) : (
                  <p className="text-muted-foreground">
                    No active technology tracks are currently available to display.
                  </p>
                )}

                <div className="flex flex-wrap gap-3 pt-1">
                  <Link href="/machine" className={buttonVariants({ variant: "outline", size: "sm" })}>
                    Update device status
                  </Link>
                  <Link href="/profile" className={buttonVariants({ size: "sm" })}>
                    Back to profile
                  </Link>
                </div>
              </CardContent>
            </Card>
          ) : data.results.length === 0 ? (
            data.incomplete_tracks && data.incomplete_tracks.length > 0 ? (
              <Card className="border-t-4 border-t-amber-500">
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <AlertTriangle className="h-5 w-5 text-amber-500" aria-hidden="true" />
                      <CardTitle>Incomplete Hardware Information</CardTitle>
                    </div>
                    <Badge variant="warning">Missing Required Specs</Badge>
                  </div>
                  <CardDescription>
                    {data.message ??
                      "Required hardware specifications are missing, so no feasibility verdict was fabricated."}
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4 text-sm">
                  {data.missing_fields && data.missing_fields.length > 0 && (
                    <div className="rounded-md border border-warning/40 bg-warning/10 p-3">
                      <p className="mb-1 text-xs font-medium text-foreground">
                        Hardware fields you need to enter:
                      </p>
                      <p className="text-xs text-muted-foreground">
                        {data.missing_fields.map(formatFieldLabel).join(", ")}
                      </p>
                    </div>
                  )}
                  <div className="rounded-md border border-border bg-muted/30 p-3">
                    <p className="mb-2 text-xs font-medium text-foreground">
                      Tracks awaiting missing hardware info ({data.incomplete_tracks.length}):
                    </p>
                    <ul className="list-disc space-y-1 pl-5 text-xs text-muted-foreground">
                      {data.incomplete_tracks.map((t) => (
                        <li key={`${t.track_id}-${t.profile_key ?? "default"}`}>
                          <strong>{t.track_name}</strong>{" "}
                          <span className="font-mono text-[11px]">
                            [{t.profile_name ?? "Default"} ({t.profile_key ?? "default"})]
                          </span>
                          : missing {t.missing_fields.map(formatFieldLabel).join(", ")}
                        </li>
                      ))}
                    </ul>
                  </div>
                  <div className="flex flex-wrap gap-3 pt-1">
                    <Link href="/machine" className={buttonVariants({ size: "sm" })}>
                      Enter missing hardware specs
                    </Link>
                    <Link href="/profile" className={buttonVariants({ variant: "outline", size: "sm" })}>
                      Back to profile
                    </Link>
                  </div>
                </CardContent>
              </Card>
            ) : (
              /* STATE 2: Knowledge-base facts pending reviewer approval */
              <Card className="border-t-4 border-t-amber-500 bg-amber-500/5">
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Clock className="h-5 w-5 text-amber-500" aria-hidden="true" />
                      <CardTitle>Approved Knowledge-Base Facts Are Pending</CardTitle>
                    </div>
                    <Badge variant="warning">Pending Reviewer Approval</Badge>
                  </div>
                  <CardDescription>
                    Your computer specs and learner profile are saved, but feasibility verdicts
                    cannot be generated yet.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4 text-sm">
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div className="rounded-md border border-border bg-background/70 p-3">
                      <p className="font-medium text-foreground">Why results cannot be generated yet</p>
                      <p className="mt-1 text-xs text-muted-foreground">
                        SpecPath only evaluates your computer against official, source-verified
                        hardware requirements. Right now, no tracks have{" "}
                        <strong>published (approved)</strong> hardware rules in the database, so
                        no fake verdicts are shown.
                      </p>
                    </div>
                    <div className="rounded-md border border-border bg-background/70 p-3">
                      <p className="font-medium text-foreground">What happens after reviewer approval</p>
                      <p className="mt-1 text-xs text-muted-foreground">
                        Once an administrator/reviewer approves and publishes the hardware rules for
                        these tracks, return to your Profile and run the assessment again to get
                        your verified verdicts.
                      </p>
                    </div>
                  </div>
                  {data.unsupported_tracks.length > 0 && (
                    <div className="rounded-md border border-border bg-background/60 p-3">
                      <p className="mb-2 text-xs font-medium text-foreground">
                        Tracks awaiting published requirements ({data.unsupported_tracks.length}):
                      </p>
                      <ul className="list-disc space-y-1 pl-5 text-xs text-muted-foreground">
                        {data.unsupported_tracks.map((t) => (
                          <li key={t.track_id}>{t.track_name}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  <div className="flex flex-wrap gap-3 pt-1">
                    <Link href="/machine" className={buttonVariants({ variant: "outline", size: "sm" })}>
                      Edit machine specs
                    </Link>
                    <Link href="/profile" className={buttonVariants({ size: "sm" })}>
                      Back to profile
                    </Link>
                  </div>
                </CardContent>
              </Card>
            )
          ) : (
            /* STATE 3: Normal evaluated results */
            <>
              <div className="grid gap-3 sm:grid-cols-3">
                <div className="flex items-center gap-3 rounded-lg border border-border bg-card p-4">
                  <CheckCircle2 className="h-5 w-5 text-emerald-500" aria-hidden="true" />
                  <div>
                    <p className="text-lg font-bold text-foreground">{feasibleCount}</p>
                    <p className="text-xs text-muted-foreground">Feasible locally</p>
                  </div>
                </div>
                <div className="flex items-center gap-3 rounded-lg border border-border bg-card p-4">
                  <AlertTriangle className="h-5 w-5 text-amber-500" aria-hidden="true" />
                  <div>
                    <p className="text-lg font-bold text-foreground">{workaroundCount}</p>
                    <p className="text-xs text-muted-foreground">Feasible with workaround</p>
                  </div>
                </div>
                <div className="flex items-center gap-3 rounded-lg border border-border bg-card p-4">
                  <XCircle className="h-5 w-5 text-rose-500" aria-hidden="true" />
                  <div>
                    <p className="text-lg font-bold text-foreground">{notFeasibleCount}</p>
                    <p className="text-xs text-muted-foreground">Not feasible locally</p>
                  </div>
                </div>
              </div>

              {data.incomplete_tracks && data.incomplete_tracks.length > 0 && (
                <Card className="border-warning/40 bg-warning/10">
                  <CardHeader className="pb-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <CardTitle className="text-base">
                        Some tracks could not be evaluated ({data.incomplete_tracks.length})
                      </CardTitle>
                      <Link
                        href="/machine"
                        className={buttonVariants({ variant: "outline", size: "sm" })}
                      >
                        Enter missing specs
                      </Link>
                    </div>
                    <CardDescription>
                      Enter {data.missing_fields?.map(formatFieldLabel).join(", ")} in Machine
                      Inventory to evaluate these tracks:
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="pt-0 text-xs text-muted-foreground">
                    <ul className="list-disc space-y-1 pl-5">
                      {data.incomplete_tracks.map((t) => (
                        <li key={`${t.track_id}-${t.profile_key ?? "default"}`}>
                          <strong>{t.track_name}</strong>{" "}
                          <span className="font-mono text-[11px]">
                            [{t.profile_name ?? "Default"} ({t.profile_key ?? "default"})]
                          </span>
                          : missing {t.missing_fields.map(formatFieldLabel).join(", ")}
                        </li>
                      ))}
                    </ul>
                  </CardContent>
                </Card>
              )}

              <div className="grid gap-5 lg:grid-cols-2">
                {data.results.map((item) => {
                  const guide = TRACK_GUIDE[item.track_slug] ?? {
                    whatItIs: "A structured technology learning track in SpecPath.",
                    whatYouBuild: "Hands-on software and technical projects step by step.",
                  };
                  const unmetSet = new Set(item.unmet_requirements ?? []);
                  const satisfiedCriteria = ALL_HARDWARE_CRITERIA.filter(
                    (c) => !unmetSet.has(c.key),
                  );
                  const unmetCriteria = ALL_HARDWARE_CRITERIA.filter((c) => unmetSet.has(c.key));

                  return (
                    <Card
                      key={item.id}
                      className={`flex flex-col justify-between ${verdictCardBorder(item.verdict)}`}
                    >
                      <CardHeader className="space-y-3">
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div className="flex items-start gap-2.5">
                            <VerdictIcon verdict={item.verdict} />
                            <div>
                              <div className="flex flex-wrap items-center gap-2">
                                <CardTitle className="text-xl">{item.track_name}</CardTitle>
                                <Badge variant="outline" className="text-xs">
                                  {item.profile_name ?? "Default"}
                                </Badge>
                              </div>
                              <p className="mt-0.5 font-mono text-xs text-muted-foreground">
                                track: {item.track_slug} · profile: {item.profile_key ?? "default"}
                              </p>
                            </div>
                          </div>
                          <Badge variant={verdictBadgeVariant(item.verdict)} className="text-xs">
                            {item.verdict}
                          </Badge>
                        </div>

                        <p className="rounded-md bg-muted/40 px-3 py-2 text-xs text-foreground">
                          {verdictPlainSummary(item.verdict)}
                        </p>
                      </CardHeader>

                      <CardContent className="space-y-4 text-sm">
                        {/* What this field is & what you can build */}
                        <div className="rounded-md border border-border bg-background/60 p-3 text-xs">
                          <p className="flex items-center gap-1.5 font-medium text-foreground">
                            <Compass className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                            About this field
                          </p>
                          <p className="mt-1 text-muted-foreground">
                            <strong className="text-foreground">What it is:</strong>{" "}
                            {guide.whatItIs}
                          </p>
                          <p className="mt-1 text-muted-foreground">
                            <strong className="text-foreground">What you can build:</strong>{" "}
                            {guide.whatYouBuild}
                          </p>
                        </div>

                        {/* Why the system gave this verdict */}
                        <div>
                          <p className="font-medium text-foreground">Why you got this verdict</p>
                          <ul className="mt-1 list-disc space-y-1 pl-5 text-xs text-muted-foreground">
                            {item.reasons.map((reason) => (
                              <li key={reason}>{reason}</li>
                            ))}
                          </ul>
                        </div>

                        {/* Hardware requirements satisfied vs not satisfied */}
                        <div className="grid gap-3 sm:grid-cols-2">
                          <div className="rounded-md border border-emerald-500/30 bg-emerald-500/5 p-3">
                            <p className="text-xs font-medium text-foreground">
                              Requirements satisfied
                            </p>
                            {satisfiedCriteria.length > 0 ? (
                              <ul className="mt-1.5 space-y-1 text-xs text-muted-foreground">
                                {satisfiedCriteria.map((c) => (
                                  <li key={c.key} className="flex items-center gap-1.5">
                                    <CheckCircle2
                                      className="h-3.5 w-3.5 shrink-0 text-emerald-500"
                                      aria-hidden="true"
                                    />
                                    <span>{c.label}</span>
                                  </li>
                                ))}
                              </ul>
                            ) : (
                              <p className="mt-1 text-xs text-muted-foreground">None satisfied.</p>
                            )}
                          </div>

                          <div className="rounded-md border border-rose-500/30 bg-rose-500/5 p-3">
                            <p className="text-xs font-medium text-foreground">
                              Requirements not satisfied
                            </p>
                            {unmetCriteria.length > 0 ? (
                              <ul className="mt-1.5 space-y-1 text-xs text-muted-foreground">
                                {unmetCriteria.map((c) => (
                                  <li key={c.key} className="flex items-center gap-1.5">
                                    <XCircle
                                      className="h-3.5 w-3.5 shrink-0 text-rose-500"
                                      aria-hidden="true"
                                    />
                                    <span>{c.label}</span>
                                  </li>
                                ))}
                              </ul>
                            ) : (
                              <p className="mt-1 text-xs text-muted-foreground">
                                None — all evaluated criteria passed.
                              </p>
                            )}
                          </div>
                        </div>

                        {/* Approved workarounds */}
                        {item.workarounds.length > 0 && (
                          <div className="rounded-md border border-amber-500/40 bg-amber-500/10 p-3">
                            <p className="flex items-center gap-1.5 text-xs font-medium text-foreground">
                              <Wrench className="h-3.5 w-3.5 text-amber-500" aria-hidden="true" />
                              Approved workaround
                            </p>
                            <ul className="mt-1 list-disc space-y-1 pl-5 text-xs text-muted-foreground">
                              {item.workarounds.map((wa) => (
                                <li key={wa}>{wa}</li>
                              ))}
                            </ul>
                          </div>
                        )}

                        {/* Alternatives */}
                        {item.alternatives.length > 0 && (
                          <div className="rounded-md border border-border bg-muted/40 p-3">
                            <p className="text-xs font-medium text-foreground">
                              Suggested alternative paths
                            </p>
                            <ul className="mt-1 list-disc space-y-1 pl-5 text-xs text-muted-foreground">
                              {item.alternatives.map((alt) => (
                                <li key={alt}>{alt}</li>
                              ))}
                            </ul>
                          </div>
                        )}

                        {/* AI Explanation (Gemini / template fallback) */}
                        <div className="rounded-md border border-border bg-background/60 p-3">
                          <div className="mb-1 flex items-center justify-between gap-2">
                            <span className="flex items-center gap-1.5 font-mono text-xs text-primary">
                              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                              {explainSources[item.id] === "gemini"
                                ? "Gemini AI explanation"
                                : explainSources[item.id] === "template"
                                  ? "Template fallback"
                                  : item.explanation
                                    ? "Stored explanation"
                                    : "Simple summary"}
                            </span>
                            <span className="font-mono text-[11px] text-muted-foreground">
                              {item.fact_version_ids.length} fact version(s)
                            </span>
                          </div>
                          <p className="text-xs text-muted-foreground">
                            {item.explanation ?? templateSummary(item)}
                          </p>
                          <p className="mt-1.5 text-[11px] text-muted-foreground/80">
                            Informational only — AI explanations never change your rule-engine
                            verdict.
                          </p>
                          {explainErrors[item.id] && (
                            <p role="alert" className="mt-2 text-xs text-destructive">
                              {explainErrors[item.id]}
                            </p>
                          )}
                        </div>

                        {/* Clear next step */}
                        <div className="rounded-md border border-border bg-muted/30 p-3">
                          <p className="text-xs font-medium text-foreground">Your next step</p>
                          <p className="mt-0.5 text-xs text-muted-foreground">
                            {getNextStepText(item)}
                          </p>
                          <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                            <span
                              className="truncate font-mono text-[11px] text-muted-foreground"
                              title={item.fact_version_ids.join(", ")}
                            >
                              vID: {item.fact_version_ids[0]?.slice(0, 8) ?? "—"}
                            </span>
                            <div className="flex flex-wrap items-center gap-2">
                              <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                disabled={explainBusyId === item.id}
                                onClick={() => void handleExplain(item.id)}
                              >
                                {explainBusyId === item.id
                                  ? "Explaining…"
                                  : item.explanation
                                    ? "Refresh AI explanation"
                                    : "Explain in plain English"}
                              </Button>
                              <Link
                                href={`/roadmap/${encodeURIComponent(item.track_slug || item.track_id)}?machine_id=${encodeURIComponent(item.machine_id)}&result_id=${encodeURIComponent(item.id)}`}
                                className={buttonVariants({ size: "sm" })}
                              >
                                Open roadmap <ArrowRight className="ml-1.5 h-3.5 w-3.5" />
                              </Link>
                            </div>
                          </div>
                        </div>
                      </CardContent>
                    </Card>
                  );
                })}
              </div>
            </>
          )}
        </div>
      )}
    </main>
  );
}

export default function ResultsPage() {
  return (
    <Suspense
      fallback={
        <main className="mx-auto max-w-6xl px-4 py-10 text-sm text-muted-foreground">
          Loading results…
        </main>
      }
    >
      <ResultsContent />
    </Suspense>
  );
}
