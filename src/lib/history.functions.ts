// Private assessment history. The logged-in user ID comes from the verified session, never the form.
import { createServerFn } from "@tanstack/react-start";
import { z } from "zod";
import { requireSupabaseAuth } from "@/integrations/supabase/auth-middleware";
import type { Json } from "@/integrations/supabase/types";
import type { Machine, Profile } from "./specpath-data";
import type { Result } from "./rule-engine";

const machineSchema = z.object({
  ramGB: z.number().positive(),
  storageGB: z.number().positive(),
  cpuCores: z.number().positive(),
  hasGPU: z.boolean(),
  vramGB: z.number().nonnegative(),
  os: z.enum(["Windows", "Linux", "macOS"]),
});
const profileSchema = z.object({
  interests: z.array(z.string()),
  skillLevel: z.enum(["Beginner", "Intermediate", "Advanced"]),
  budget: z.enum(["Free only", "Low", "Any"]),
  hoursPerWeek: z.number().positive(),
});
const resultSchema = z.object({
  trackId: z.string(),
  trackName: z.string(),
  verdict: z.enum(["Feasible", "Feasible with workaround", "Not feasible locally"]),
  reasons: z.array(z.string()),
  workaround: z.string().optional(),
  alternatives: z.array(z.string()),
  factVersion: z.number().int().nonnegative(),
});
const assessmentSchema = z.object({
  machine: machineSchema,
  profile: profileSchema,
  results: z.array(resultSchema),
});

export type SavedAssessment = {
  id: string;
  date: string;
  machine: Machine;
  profile: Profile;
  results: Result[];
};

export const saveAssessment = createServerFn({ method: "POST" })
  .middleware([requireSupabaseAuth])
  .validator((input) => assessmentSchema.parse(input))
  .handler(async ({ data, context }) => {
    const { data: row, error } = await context.supabase
      .from("assessment_history")
      .insert({
        user_id: context.userId,
        machine: data.machine as unknown as NonNullable<Json>,
        profile: data.profile as unknown as NonNullable<Json>,
        results: data.results as unknown as NonNullable<Json>,
      })
      .select("id, created_at")
      .single();
    if (error) throw new Error("Could not save the assessment. Please try again.");
    return { id: row.id, date: row.created_at };
  });

export const getAssessments = createServerFn({ method: "GET" })
  .middleware([requireSupabaseAuth])
  .handler(async ({ context }): Promise<SavedAssessment[]> => {
    const { data, error } = await context.supabase
      .from("assessment_history")
      .select("id, created_at, machine, profile, results")
      .order("created_at", { ascending: false })
      .limit(50);
    if (error) throw new Error("Could not load your saved assessments.");
    return (data ?? []).map((row) => ({
      id: row.id,
      date: row.created_at,
      machine: machineSchema.parse(row.machine),
      profile: profileSchema.parse(row.profile),
      results: z.array(resultSchema).parse(row.results) as Result[],
    }));
  });

export const clearAssessments = createServerFn({ method: "POST" })
  .middleware([requireSupabaseAuth])
  .handler(async ({ context }) => {
    const { error } = await context.supabase
      .from("assessment_history")
      .delete()
      .eq("user_id", context.userId);
    if (error) throw new Error("Could not clear your history.");
    return { ok: true };
  });
