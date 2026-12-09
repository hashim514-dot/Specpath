// Simple browser storage for facts, proposals, ratings and saved assessments.
import { useEffect, useState } from "react";
import { INITIAL_FACTS, type TrackFact } from "./specpath-data";
import type { Result } from "./rule-engine";

export type Proposal = {
  id: string;
  fact: TrackFact;
  note: string;
  status: "Pending" | "Approved" | "Rejected";
};

export function useStored<T>(key: string, initial: T) {
  const [value, setValue] = useState<T>(initial);
  useEffect(() => {
    try {
      const raw = localStorage.getItem(key);
      if (raw) setValue(JSON.parse(raw) as T);
    } catch {
      // Corrupted or unavailable storage: keep the initial value instead of crashing.
    }
  }, [key]);
  const save = (v: T) => {
    setValue(v);
    localStorage.setItem(key, JSON.stringify(v));
  };
  return [value, save] as const;
}

export const useFacts = () => useStored<TrackFact[]>("sp_facts", INITIAL_FACTS);
export const useProposals = () => useStored<Proposal[]>("sp_proposals", []);
export const useRatings = () => useStored<Record<string, number>>("sp_ratings", {});
export const useHistory = () => useStored<{ date: string; results: Result[] }[]>("sp_history", []);
