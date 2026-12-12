"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { DevUserBanner } from "@/components/DevUserBanner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  ApiError,
  approveProposal,
  createProposal,
  listProposals,
  listTracks,
  rejectProposal,
  type ProposalResponse,
  type TrackSummary,
} from "@/lib/api";
import { getDevUserId, setDevUserId } from "@/lib/session";

const OS_OPTIONS = ["Windows", "Linux", "macOS"] as const;
const GAP_OPTIONS = ["ram", "storage", "cpu_cores", "gpu", "vram", "os"] as const;
const UUID_REGEX = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

const selectClassName =
  "flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50";

function statusBadgeVariant(
  status: string,
): "default" | "success" | "warning" | "destructive" | "secondary" | "outline" {
  if (status === "published") return "success";
  if (status === "approved" || status === "validated") return "default";
  if (status === "proposed") return "warning";
  if (status === "rejected") return "destructive";
  return "secondary";
}

function renderValueDetails(proposal: ProposalResponse) {
  const val = proposal.value;

  if (proposal.key === "hardware_requirement") {
    const allowedOs = Array.isArray(val.allowed_os) ? val.allowed_os.join(", ") : "—";
    return (
      <div className="grid gap-2 rounded-md border border-border bg-muted/30 p-3 text-xs sm:grid-cols-3">
        <div>
          <span className="text-muted-foreground">Min RAM:</span>{" "}
          <strong className="font-mono">{String(val.min_ram_gb ?? "—")} GB</strong>
        </div>
        <div>
          <span className="text-muted-foreground">Min Storage:</span>{" "}
          <strong className="font-mono">{String(val.min_storage_gb ?? "—")} GB</strong>
        </div>
        <div>
          <span className="text-muted-foreground">Min CPU:</span>{" "}
          <strong className="font-mono">{String(val.min_cores ?? "—")} cores</strong>
        </div>
        <div>
          <span className="text-muted-foreground">Dedicated GPU:</span>{" "}
          <strong className="font-mono">
            {typeof val.needs_gpu === "boolean" ? (val.needs_gpu ? "Required" : "No") : "—"}
          </strong>
        </div>
        <div>
          <span className="text-muted-foreground">Min VRAM:</span>{" "}
          <strong className="font-mono">{String(val.min_vram_gb ?? "—")} GB</strong>
        </div>
        <div>
          <span className="text-muted-foreground">Allowed OS:</span>{" "}
          <strong className="font-mono">{allowedOs}</strong>
        </div>
      </div>
    );
  }

  if (proposal.key === "workaround") {
    const gaps =
      Array.isArray(val.covered_gaps) && val.covered_gaps.length > 0
        ? val.covered_gaps.join(", ")
        : "none mapped";
    const appliesTo =
      Array.isArray(val.applies_to_profiles) && val.applies_to_profiles.length > 0
        ? val.applies_to_profiles.join(", ")
        : "All profiles";
    return (
      <div className="space-y-1 rounded-md border border-border bg-muted/30 p-3 text-xs">
        <p>
          <span className="text-muted-foreground">Workaround:</span>{" "}
          <span className="text-foreground">{String(val.description ?? "—")}</span>
        </p>
        <p>
          <span className="text-muted-foreground">Covered gaps:</span>{" "}
          <span className="font-mono">{gaps}</span>
        </p>
        <p>
          <span className="text-muted-foreground">Applies to profiles:</span>{" "}
          <span className="font-mono">{appliesTo}</span>
        </p>
      </div>
    );
  }

  return (
    <pre className="overflow-x-auto rounded-md border border-border bg-muted/30 p-3 font-mono text-xs">
      {JSON.stringify(val, null, 2)}
    </pre>
  );
}

export default function AdminReviewPage() {
  const [userId, setUserIdState] = useState("");
  const [tracks, setTracks] = useState<TrackSummary[]>([]);
  const [proposals, setProposals] = useState<ProposalResponse[]>([]);
  const [loading, setLoading] = useState(false);
  const [hasLoaded, setHasLoaded] = useState(false);
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [rejectReasons, setRejectReasons] = useState<Record<string, string>>({});
  const [changeNotes, setChangeNotes] = useState<Record<string, string>>({});
  const lastLoadedUserIdRef = useRef("");

  // Proposal submission form state (all numeric requirement fields blank by default)
  const [trackId, setTrackId] = useState("");
  const [factKey, setFactKey] = useState<"hardware_requirement" | "workaround">(
    "hardware_requirement",
  );
  const [profileName, setProfileName] = useState("Default");
  const [profileKey, setProfileKey] = useState("default");
  const [minRamGb, setMinRamGb] = useState("");
  const [minStorageGb, setMinStorageGb] = useState("");
  const [minCores, setMinCores] = useState("");
  const [needsGpu, setNeedsGpu] = useState<"" | "true" | "false">("");
  const [minVramGb, setMinVramGb] = useState("");
  const [allowedOs, setAllowedOs] = useState<string[]>([]);
  const [waDescription, setWaDescription] = useState("");
  const [coveredGaps, setCoveredGaps] = useState<string[]>([]);
  const [appliesToProfiles, setAppliesToProfiles] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [proposedBy, setProposedBy] = useState("");
  const [submittingProposal, setSubmittingProposal] = useState(false);

  const load = useCallback(async (uid: string) => {
    const trimmed = uid.trim();
    if (!UUID_REGEX.test(trimmed)) {
      return;
    }
    setLoading(true);
    setError("");
    try {
      const [trackRows, proposalRows] = await Promise.all([
        listTracks(trimmed),
        listProposals(trimmed),
      ]);
      setTracks(trackRows);
      setProposals(proposalRows);
      setHasLoaded(true);
      setTrackId((prev) => prev || trackRows[0]?.id || "");
    } catch (err) {
      setHasLoaded(false);
      if (err instanceof ApiError) {
        setError(`Failed to load admin data (${err.status}): ${err.message}`);
      } else {
        setError(
          "Could not reach the FastAPI backend on http://127.0.0.1:8000. Check that the server is running and CORS allows this origin.",
        );
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    setUserIdState(getDevUserId());
  }, []);

  useEffect(() => {
    const trimmed = userId.trim();
    if (!trimmed || !UUID_REGEX.test(trimmed)) {
      lastLoadedUserIdRef.current = "";
      if (!trimmed) {
        setTracks([]);
        setProposals([]);
        setHasLoaded(false);
        setError("");
      }
      return;
    }
    if (trimmed === lastLoadedUserIdRef.current) {
      return;
    }
    lastLoadedUserIdRef.current = trimmed;
    void load(trimmed);
  }, [userId, load]);

  function handleUserIdChange(value: string) {
    setUserIdState(value);
    setDevUserId(value);
  }

  function toggleListValue(list: string[], value: string, setter: (next: string[]) => void) {
    setter(list.includes(value) ? list.filter((x) => x !== value) : [...list, value]);
  }

  async function handleSubmitProposal(e: React.FormEvent) {
    e.preventDefault();
    setError("");

    if (!userId.trim()) {
      setError("Please enter a valid Dev User UUID above.");
      return;
    }
    if (!trackId) {
      setError("Please select a technology track.");
      return;
    }
    if (!sourceUrl.trim()) {
      setError("A source URL (http:// or https://) is required.");
      return;
    }

    let valuePayload: Record<string, unknown>;
    if (factKey === "hardware_requirement") {
      if (!profileName.trim() || !profileKey.trim()) {
        setError("Profile Name and Profile Key are required.");
        return;
      }
      const parsedRam = minRamGb.trim() ? Number(minRamGb) : null;
      const parsedStorage = minStorageGb.trim() ? Number(minStorageGb) : null;
      const parsedCores = minCores.trim() ? Number(minCores) : null;
      const parsedGpu = needsGpu === "" ? null : needsGpu === "true";
      const parsedVram = minVramGb.trim() ? Number(minVramGb) : null;
      const parsedOs = allowedOs.length > 0 ? allowedOs : null;

      if (
        parsedRam === null &&
        parsedStorage === null &&
        parsedCores === null &&
        parsedGpu === null &&
        parsedVram === null &&
        parsedOs === null
      ) {
        setError(
          "Please provide at least one documented hardware criterion (leave undocumented fields blank).",
        );
        return;
      }

      valuePayload = {
        min_ram_gb: parsedRam,
        min_storage_gb: parsedStorage,
        min_cores: parsedCores,
        needs_gpu: parsedGpu,
        min_vram_gb: parsedVram,
        allowed_os: parsedOs,
      };
    } else {
      if (!waDescription.trim() || coveredGaps.length === 0) {
        setError("Please provide a workaround description and select at least one covered gap.");
        return;
      }
      const parsedProfiles = appliesToProfiles
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      valuePayload = {
        description: waDescription.trim(),
        covered_gaps: coveredGaps,
        applies_to_profiles: parsedProfiles.length > 0 ? parsedProfiles : null,
      };
    }

    setSubmittingProposal(true);
    try {
      await createProposal(
        {
          track_id: trackId,
          key: factKey,
          profile_key: factKey === "hardware_requirement" ? profileKey.trim() : "default",
          profile_name: factKey === "hardware_requirement" ? profileName.trim() : "Default",
          value: valuePayload,
          source_url: sourceUrl.trim(),
          proposed_by: proposedBy.trim() || null,
        },
        userId,
      );
      setProfileName("Default");
      setProfileKey("default");
      setMinRamGb("");
      setMinStorageGb("");
      setMinCores("");
      setNeedsGpu("");
      setMinVramGb("");
      setAppliesToProfiles("");
      setAllowedOs([]);
      setWaDescription("");
      setCoveredGaps([]);
      setSourceUrl("");
      setProposedBy("");
      await load(userId);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Proposal submission failed due to a network error.");
      }
    } finally {
      setSubmittingProposal(false);
    }
  }

  async function handleApprove(proposalId: string) {
    setBusyId(proposalId);
    setError("");
    try {
      await approveProposal(proposalId, userId, changeNotes[proposalId]);
      await load(userId);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Approval failed due to a network error.");
      }
    } finally {
      setBusyId(null);
    }
  }

  async function handleReject(proposalId: string) {
    const reason = (rejectReasons[proposalId] ?? "").trim();
    if (!reason) {
      setError("A rejection reason is required when rejecting a proposal (USE-06).");
      return;
    }
    setBusyId(proposalId);
    setError("");
    try {
      await rejectProposal(proposalId, userId, reason);
      await load(userId);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Rejection failed due to a network error.");
      }
    } finally {
      setBusyId(null);
    }
  }

  return (
    <main className="mx-auto max-w-5xl px-4 py-10">
      <DevUserBanner userId={userId} onChange={handleUserIdChange} />

      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl font-bold">Reviewer Proposal Queue</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            New submissions enter as <code className="font-mono">proposed</code> and are never
            used by the Rule Engine until validated and approved.{" "}
            <code className="font-mono">X-User-Id</code> is a temporary local dev identity and does
            not enforce reviewer role authorization.
          </p>
        </div>
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={loading || !UUID_REGEX.test(userId.trim())}
          onClick={() => void load(userId)}
        >
          {loading ? "Refreshing…" : "Refresh queue"}
        </Button>
      </div>

      {error && (
        <div
          role="alert"
          className="mb-6 rounded-md border border-destructive bg-destructive/15 p-4 text-sm text-foreground"
        >
          {error}
        </div>
      )}

      {!UUID_REGEX.test(userId.trim()) ? (
        <Card>
          <CardHeader>
            <CardTitle>
              {userId.trim() ? "Enter a complete valid UUID" : "Enter a temporary Dev User UUID"}
            </CardTitle>
            <CardDescription>
              Provide a valid <code className="font-mono">users.id</code> UUID above to load tracks
              and review knowledge-base proposals from PostgreSQL.
            </CardDescription>
          </CardHeader>
        </Card>
      ) : (
        <div className="space-y-8">
          <Card>
            <CardHeader>
              <CardTitle className="text-xl">Submit New Fact Proposal</CardTitle>
              <CardDescription>
                Submitted facts always start in <code className="font-mono">proposed</code> status
                and require separate validation and human approval before publication.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleSubmitProposal} className="space-y-4">
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <Label htmlFor="proposal_track">Technology track</Label>
                    <select
                      id="proposal_track"
                      className={selectClassName}
                      disabled={loading}
                      value={trackId}
                      onChange={(e) => setTrackId(e.target.value)}
                    >
                      {loading && tracks.length === 0 ? (
                        <option value="">Loading tracks...</option>
                      ) : tracks.length > 0 ? (
                        tracks.map((t) => (
                          <option key={t.id} value={t.id}>
                            {t.name} ({t.slug})
                          </option>
                        ))
                      ) : error ? (
                        <option value="">Failed to load tracks</option>
                      ) : hasLoaded ? (
                        <option value="">No tracks available</option>
                      ) : (
                        <option value="">Loading tracks...</option>
                      )}
                    </select>
                  </div>

                  <div className="space-y-1.5">
                    <Label htmlFor="proposal_key">Requirement key</Label>
                    <select
                      id="proposal_key"
                      className={selectClassName}
                      value={factKey}
                      onChange={(e) =>
                        setFactKey(e.target.value as "hardware_requirement" | "workaround")
                      }
                    >
                      <option value="hardware_requirement">hardware_requirement</option>
                      <option value="workaround">workaround</option>
                    </select>
                  </div>
                </div>

                {factKey === "hardware_requirement" ? (
                  <div className="space-y-4 rounded-md border border-border bg-muted/20 p-4">
                    <div className="grid gap-3 sm:grid-cols-2">
                      <div className="space-y-1">
                        <Label htmlFor="p_profile_name" className="text-xs">
                          Profile name
                        </Label>
                        <Input
                          id="p_profile_name"
                          placeholder="e.g. Deep Learning"
                          value={profileName}
                          onChange={(e) => setProfileName(e.target.value)}
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="p_profile_key" className="text-xs">
                          Profile key (slug)
                        </Label>
                        <Input
                          id="p_profile_key"
                          placeholder="e.g. deep-learning"
                          value={profileKey}
                          onChange={(e) => setProfileKey(e.target.value)}
                        />
                      </div>
                    </div>
                    <p className="text-[11px] text-muted-foreground">
                      Leave any undocumented hardware field blank/unknown rather than guessing.
                      At least one hardware criterion is required.
                    </p>
                    <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-5">
                      <div className="space-y-1">
                        <Label htmlFor="p_ram" className="text-xs">
                          Min RAM (GB)
                        </Label>
                        <Input
                          id="p_ram"
                          type="number"
                          step="any"
                          placeholder="Blank"
                          value={minRamGb}
                          onChange={(e) => setMinRamGb(e.target.value)}
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="p_storage" className="text-xs">
                          Min Storage (GB)
                        </Label>
                        <Input
                          id="p_storage"
                          type="number"
                          step="any"
                          placeholder="Blank"
                          value={minStorageGb}
                          onChange={(e) => setMinStorageGb(e.target.value)}
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="p_cores" className="text-xs">
                          Min CPU (cores)
                        </Label>
                        <Input
                          id="p_cores"
                          type="number"
                          step={1}
                          placeholder="Blank"
                          value={minCores}
                          onChange={(e) => setMinCores(e.target.value)}
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="p_gpu" className="text-xs">
                          Needs GPU
                        </Label>
                        <select
                          id="p_gpu"
                          className={selectClassName}
                          value={needsGpu}
                          onChange={(e) => setNeedsGpu(e.target.value as "" | "true" | "false")}
                        >
                          <option value="">Unknown / Undocumented</option>
                          <option value="true">Yes (Required)</option>
                          <option value="false">No (Not required)</option>
                        </select>
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="p_vram" className="text-xs">
                          Min VRAM (GB)
                        </Label>
                        <Input
                          id="p_vram"
                          type="number"
                          step="any"
                          placeholder="Blank"
                          value={minVramGb}
                          onChange={(e) => setMinVramGb(e.target.value)}
                        />
                      </div>
                    </div>
                    <div className="space-y-1.5">
                      <Label className="text-xs">Allowed OS</Label>
                      <div className="flex flex-wrap gap-3 text-xs">
                        {OS_OPTIONS.map((osName) => (
                          <label key={osName} className="flex items-center gap-1.5">
                            <input
                              type="checkbox"
                              checked={allowedOs.includes(osName)}
                              onChange={() => toggleListValue(allowedOs, osName, setAllowedOs)}
                            />
                            {osName}
                          </label>
                        ))}
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="space-y-3 rounded-md border border-border bg-muted/20 p-4">
                    <div className="space-y-1">
                      <Label htmlFor="p_wa_desc" className="text-xs">
                        Workaround description
                      </Label>
                      <Input
                        id="p_wa_desc"
                        placeholder="e.g. Use Google Colab for GPU training"
                        value={waDescription}
                        onChange={(e) => setWaDescription(e.target.value)}
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label className="text-xs">Covered requirement gaps</Label>
                      <div className="flex flex-wrap gap-3 text-xs">
                        {GAP_OPTIONS.map((gap) => (
                          <label key={gap} className="flex items-center gap-1.5 font-mono">
                            <input
                              type="checkbox"
                              checked={coveredGaps.includes(gap)}
                              onChange={() => toggleListValue(coveredGaps, gap, setCoveredGaps)}
                            />
                            {gap}
                          </label>
                        ))}
                      </div>
                    </div>
                    <div className="space-y-1">
                      <Label htmlFor="p_wa_profiles" className="text-xs">
                        Applies to profiles (optional, comma-separated profile keys)
                      </Label>
                      <Input
                        id="p_wa_profiles"
                        placeholder="Leave blank for all profiles, e.g. deep-learning, unity-blender"
                        value={appliesToProfiles}
                        onChange={(e) => setAppliesToProfiles(e.target.value)}
                      />
                    </div>
                  </div>
                )}

                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <Label htmlFor="p_source">Source URL (required)</Label>
                    <Input
                      id="p_source"
                      type="url"
                      placeholder="https://official-docs.example.org/requirements"
                      value={sourceUrl}
                      onChange={(e) => setSourceUrl(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="p_proposer">Proposed by (optional)</Label>
                    <Input
                      id="p_proposer"
                      placeholder="e.g. official-docs-review"
                      value={proposedBy}
                      onChange={(e) => setProposedBy(e.target.value)}
                    />
                  </div>
                </div>

                <div className="flex justify-end">
                  <Button type="submit" size="sm" disabled={submittingProposal || !trackId}>
                    {submittingProposal ? "Submitting…" : "Submit proposal (PROPOSED)"}
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>

          {loading && proposals.length === 0 ? (
            <Card>
              <CardContent className="p-6 text-sm text-muted-foreground">
                Loading knowledge-base proposals…
              </CardContent>
            </Card>
          ) : proposals.length === 0 ? (
            <Card>
              <CardHeader>
                <CardTitle>No fact proposals found</CardTitle>
                <CardDescription>
                  PostgreSQL currently has no knowledge-base fact proposals. Submit one above or wait
                  for proposals to enter the queue. SpecPath never invents or auto-approves
                  hardware thresholds.
                </CardDescription>
              </CardHeader>
            </Card>
          ) : (
            <div className="space-y-4">
              {proposals.map((p) => {
                const actionable = p.status === "proposed" || p.status === "validated";
                const isBusy = busyId === p.id;
                return (
                  <Card key={p.id}>
                    <CardHeader>
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <CardTitle className="text-lg">
                            {p.track_name}{" "}
                            {p.key === "hardware_requirement" && p.profile_name && (
                              <Badge variant="outline" className="ml-1 align-middle text-xs">
                                {p.profile_name} ({p.profile_key ?? "default"})
                              </Badge>
                            )}{" "}
                            <span className="font-mono text-xs font-normal text-muted-foreground">
                              ({p.key})
                            </span>
                          </CardTitle>
                          <CardDescription className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-xs">
                            <span>
                              Source:{" "}
                              {p.source_url ? (
                                <a
                                  href={p.source_url}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="text-primary hover:underline"
                                >
                                  {p.source_url}
                                </a>
                              ) : (
                                <span>{p.proposed_by || "Not specified"}</span>
                              )}
                            </span>
                            {p.version_no !== null && (
                              <span className="font-mono">Version: v{p.version_no}</span>
                            )}
                          </CardDescription>
                        </div>
                        <Badge variant={statusBadgeVariant(p.status)}>{p.status}</Badge>
                      </div>
                    </CardHeader>

                    <CardContent className="space-y-4">
                      {renderValueDetails(p)}

                      {p.rejection_reason && (
                        <p className="rounded-md border border-destructive/40 bg-destructive/10 p-2.5 text-xs text-foreground">
                          <strong>Rejection reason:</strong> {p.rejection_reason}
                        </p>
                      )}

                      {actionable && (
                        <div className="flex flex-col gap-3 border-t border-border pt-4 sm:flex-row sm:items-center">
                          <Input
                            value={changeNotes[p.id] ?? ""}
                            onChange={(e) =>
                              setChangeNotes((prev) => ({ ...prev, [p.id]: e.target.value }))
                            }
                            placeholder="Optional approval note"
                            className="h-9 text-xs sm:max-w-xs"
                          />
                          <Button
                            type="button"
                            size="sm"
                            disabled={isBusy}
                            onClick={() => void handleApprove(p.id)}
                          >
                            {isBusy ? "Working…" : "Approve & Publish"}
                          </Button>

                          <div className="flex flex-1 items-center gap-2 sm:justify-end">
                            <Input
                              value={rejectReasons[p.id] ?? ""}
                              onChange={(e) =>
                                setRejectReasons((prev) => ({ ...prev, [p.id]: e.target.value }))
                              }
                              placeholder="Required rejection reason"
                              className="h-9 text-xs sm:max-w-xs"
                            />
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              disabled={isBusy}
                              onClick={() => void handleReject(p.id)}
                            >
                              Reject
                            </Button>
                          </div>
                        </div>
                      )}
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          )}
        </div>
      )}
    </main>
  );
}
