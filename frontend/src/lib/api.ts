export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/+$/, "") || "http://127.0.0.1:8000";

export type HealthResponse = {
  status: string;
  service?: string;
};

export type MachineCreateRequest = {
  cpu_model: string | null;
  gpu_model: string | null;
  os: string | null;
  storage_type: string | null;
  ram_gb: number | null;
  gpu_vram_gb: number | null;
  storage_gb: number | null;
  cpu_cores: number | null;
  has_gpu: boolean | null;
  has_device?: boolean;
  user_edited: boolean;
  detected_raw: Record<string, unknown> | null;
};

export type MachineResponse = {
  id: string;
  user_id: string;
  cpu_model: string | null;
  gpu_model: string | null;
  os: string | null;
  storage_type: string | null;
  ram_gb: number | null;
  gpu_vram_gb: number | null;
  storage_gb: number | null;
  cpu_cores: number | null;
  has_gpu: boolean | null;
  has_device: boolean;
  user_edited: boolean;
  detected_raw: Record<string, unknown> | null;
  created_at: string;
};

export type LearnerProfileUpsertRequest = {
  interests: string[];
  skills: string[];
  budget_usd: number | null;
  hours_per_week: number | null;
};

export type LearnerProfileResponse = {
  id: string;
  user_id: string;
  interests: string[];
  skills: string[];
  budget_usd: number | null;
  hours_per_week: number | null;
  updated_at: string;
};

export type TrackAssessmentResultResponse = {
  id: string;
  machine_id: string;
  track_id: string;
  track_slug: string;
  track_name: string;
  profile_key?: string;
  profile_name?: string;
  verdict: "Feasible" | "Feasible with workaround" | "Not feasible locally" | string;
  reasons: string[];
  unmet_requirements?: string[];
  workarounds: string[];
  alternatives: string[];
  fact_version_ids: string[];
  explanation: string | null;
  created_at: string;
};

export type UnsupportedTrackResponse = {
  track_id: string;
  track_name: string;
  reason: string;
};

export type IncompleteTrackResponse = {
  track_id: string;
  track_name: string;
  profile_key?: string;
  profile_name?: string;
  missing_fields: string[];
  reason: string;
};

export type NoDeviceTrackResponse = {
  track_id: string;
  track_slug: string;
  track_name: string;
  published_workarounds: string[];
};

export type AssessmentResponse = {
  assessment_id: string;
  machine_id: string;
  has_device?: boolean;
  results: TrackAssessmentResultResponse[];
  unsupported_tracks: UnsupportedTrackResponse[];
  incomplete_tracks?: IncompleteTrackResponse[];
  missing_fields?: string[];
  available_tracks?: NoDeviceTrackResponse[];
  message?: string | null;
};

export class ApiError extends Error {
  status: number;
  fieldErrors: Record<string, string>;

  constructor(status: number, message: string, fieldErrors: Record<string, string> = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.fieldErrors = fieldErrors;
  }
}

async function parseErrorResponse(response: Response): Promise<ApiError> {
  let message = `Request failed with status ${response.status}`;
  const fieldErrors: Record<string, string> = {};

  try {
    const body = (await response.json()) as { detail?: unknown };
    const detail = body?.detail;
    if (typeof detail === "string") {
      message = detail;
    } else if (Array.isArray(detail)) {
      const msgs: string[] = [];
      for (const item of detail) {
        if (item && typeof item === "object") {
          const rec = item as { loc?: unknown[]; msg?: string };
          const field = Array.isArray(rec.loc) ? String(rec.loc[rec.loc.length - 1] ?? "") : "";
          const msg = rec.msg ?? "Invalid value";
          if (field && field !== "body") {
            fieldErrors[field] = msg;
          }
          msgs.push(field ? `${field}: ${msg}` : msg);
        }
      }
      if (msgs.length > 0) message = msgs.join("; ");
    } else if (detail && typeof detail === "object") {
      const obj = detail as { message?: string; field_errors?: Record<string, string> };
      if (obj.message) message = obj.message;
      if (obj.field_errors && typeof obj.field_errors === "object") {
        Object.assign(fieldErrors, obj.field_errors);
      }
    }
  } catch {
    // Keep default HTTP status message if body is not JSON.
  }

  return new ApiError(response.status, message, fieldErrors);
}

async function apiRequest<T>(
  path: string,
  options: RequestInit & { userId?: string } = {},
): Promise<T> {
  const { userId, headers, ...rest } = options;
  const reqHeaders = new Headers(headers);
  if (!reqHeaders.has("Content-Type") && rest.body !== undefined) {
    reqHeaders.set("Content-Type", "application/json");
  }
  if (userId && userId.trim()) {
    reqHeaders.set("X-User-Id", userId.trim());
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...rest,
    headers: reqHeaders,
    cache: "no-store",
  });

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  return (await response.json()) as T;
}

export async function fetchBackendHealth(): Promise<HealthResponse> {
  return apiRequest<HealthResponse>("/health", { method: "GET" });
}

export async function createMachine(
  payload: MachineCreateRequest,
  userId: string,
): Promise<MachineResponse> {
  return apiRequest<MachineResponse>("/api/machines", {
    method: "POST",
    body: JSON.stringify(payload),
    userId,
  });
}

export async function upsertProfile(
  payload: LearnerProfileUpsertRequest,
  userId: string,
): Promise<LearnerProfileResponse> {
  return apiRequest<LearnerProfileResponse>("/api/profile", {
    method: "PUT",
    body: JSON.stringify(payload),
    userId,
  });
}

export async function createAssessment(
  machineId: string,
  userId: string,
): Promise<AssessmentResponse> {
  return apiRequest<AssessmentResponse>("/api/assessments", {
    method: "POST",
    body: JSON.stringify({ machine_id: machineId }),
    userId,
  });
}

export type ProposalResponse = {
  id: string;
  track_id: string;
  track_slug: string;
  track_name: string;
  key: string;
  profile_key?: string;
  profile_name?: string;
  value: Record<string, unknown>;
  source_url: string | null;
  status: string;
  proposed_by: string | null;
  rejection_reason: string | null;
  version_no: number | null;
  created_at: string;
};

export type ProposalActionResponse = {
  proposal: ProposalResponse;
  fact_version_id: string | null;
  version_no: number | null;
};

export interface ExplanationResponse {
  result_id: string;
  explanation: string;
  source: "gemini" | "template";
  verdict: string;
  profile_key?: string;
  profile_name?: string;
}

export async function getAssessment(
  assessmentId: string,
  userId: string,
): Promise<AssessmentResponse> {
  return apiRequest<AssessmentResponse>(`/api/assessments/${encodeURIComponent(assessmentId)}`, {
    method: "GET",
    userId,
  });
}

export async function explainAssessmentResult(
  resultId: string,
  userId: string,
): Promise<ExplanationResponse> {
  return apiRequest<ExplanationResponse>(
    `/api/assessments/results/${encodeURIComponent(resultId)}/explain`,
    {
      method: "POST",
      userId,
    },
  );
}

export type TrackSummary = {
  id: string;
  slug: string;
  name: string;
  interest: string;
  active: boolean;
};

export type ProposalCreateRequest = {
  track_id: string;
  key: "hardware_requirement" | "workaround";
  profile_key?: string;
  profile_name?: string;
  value: Record<string, unknown>;
  source_url: string;
  proposed_by?: string | null;
};

export type RoadmapResourceResponse = {
  id: string;
  title: string;
  url: string;
  is_free: boolean;
  default_rating: number | null;
  score: number;
  user_rating: number | null;
  rating_count: number;
};

export type ResourceRatingResponse = {
  id: string;
  user_id: string;
  resource_id: string;
  score: number;
  created_at: string;
};

export type RoadmapStepResponse = {
  id: string;
  position: number;
  title: string;
  description: string | null;
  resources: RoadmapResourceResponse[];
};

export type TrackRoadmapResponse = {
  track_id: string;
  track_slug: string;
  track_name: string;
  verdict: string | null;
  workaround_steps: string[];
  steps: RoadmapStepResponse[];
  content_available: boolean;
};

export async function getTrackRoadmap(
  trackIdOrSlug: string,
  userId: string,
  options?: { machineId?: string; resultId?: string },
): Promise<TrackRoadmapResponse> {
  const params = new URLSearchParams();
  if (options?.machineId) params.set("machine_id", options.machineId);
  if (options?.resultId) params.set("result_id", options.resultId);
  const query = params.toString();
  const suffix = query ? `?${query}` : "";
  return apiRequest<TrackRoadmapResponse>(
    `/api/tracks/${encodeURIComponent(trackIdOrSlug)}/roadmap${suffix}`,
    {
      method: "GET",
      userId,
    },
  );
}

export async function submitResourceRating(
  resourceId: string,
  score: number,
  userId: string,
): Promise<ResourceRatingResponse> {
  return apiRequest<ResourceRatingResponse>(
    `/api/resources/${encodeURIComponent(resourceId)}/ratings`,
    {
      method: "POST",
      body: JSON.stringify({ score }),
      userId,
    },
  );
}

export async function listTracks(userId: string): Promise<TrackSummary[]> {
  return apiRequest<TrackSummary[]>("/api/admin/tracks", {
    method: "GET",
    userId,
  });
}

export async function createProposal(
  payload: ProposalCreateRequest,
  userId: string,
): Promise<ProposalResponse> {
  return apiRequest<ProposalResponse>("/api/admin/proposals", {
    method: "POST",
    body: JSON.stringify(payload),
    userId,
  });
}

export async function listProposals(userId: string): Promise<ProposalResponse[]> {
  return apiRequest<ProposalResponse[]>("/api/admin/proposals", {
    method: "GET",
    userId,
  });
}

export async function approveProposal(
  proposalId: string,
  userId: string,
  changeNote?: string,
): Promise<ProposalActionResponse> {
  return apiRequest<ProposalActionResponse>(
    `/api/admin/proposals/${encodeURIComponent(proposalId)}/approve`,
    {
      method: "POST",
      body: JSON.stringify({ change_note: changeNote || null }),
      userId,
    },
  );
}

export async function rejectProposal(
  proposalId: string,
  userId: string,
  reason: string,
): Promise<ProposalActionResponse> {
  return apiRequest<ProposalActionResponse>(
    `/api/admin/proposals/${encodeURIComponent(proposalId)}/reject`,
    {
      method: "POST",
      body: JSON.stringify({ reason }),
      userId,
    },
  );
}
