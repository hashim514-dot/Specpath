// Temporary client-side session state for local development flow.
// PostgreSQL remains the authoritative store of record (SDD Section 5.1).

const KEYS = {
  devUserId: "specpath_dev_user_id",
  machineId: "specpath_machine_id",
  assessmentId: "specpath_assessment_id",
} as const;

export const DEFAULT_DEV_USER_ID = process.env.NEXT_PUBLIC_DEV_USER_ID?.trim() || "";

function safeGet(key: string): string {
  if (typeof window === "undefined") return "";
  try {
    return window.sessionStorage.getItem(key) ?? "";
  } catch {
    return "";
  }
}

function safeSet(key: string, value: string): void {
  if (typeof window === "undefined") return;
  try {
    if (value.trim()) {
      window.sessionStorage.setItem(key, value.trim());
    } else {
      window.sessionStorage.removeItem(key);
    }
  } catch {
    // Ignore storage quota / privacy mode errors.
  }
}

export function getDevUserId(): string {
  return safeGet(KEYS.devUserId) || DEFAULT_DEV_USER_ID;
}

export function setDevUserId(userId: string): void {
  safeSet(KEYS.devUserId, userId);
}

export function getSavedMachineId(): string {
  return safeGet(KEYS.machineId);
}

export function setSavedMachineId(machineId: string): void {
  safeSet(KEYS.machineId, machineId);
}

export function getSavedAssessmentId(): string {
  return safeGet(KEYS.assessmentId);
}

export function setSavedAssessmentId(assessmentId: string): void {
  safeSet(KEYS.assessmentId, assessmentId);
}
