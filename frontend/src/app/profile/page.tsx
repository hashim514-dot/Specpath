"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { DevUserBanner } from "@/components/DevUserBanner";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, createAssessment, upsertProfile } from "@/lib/api";
import {
  getDevUserId,
  getSavedMachineId,
  setDevUserId,
  setSavedAssessmentId,
  setSavedMachineId,
} from "@/lib/session";
import { cn } from "@/lib/utils";

const INTEREST_OPTIONS = ["Web", "Mobile", "AI/ML", "Data", "Games", "Cyber Security"];

export default function ProfilePage() {
  const router = useRouter();
  const [userId, setUserIdState] = useState("");
  const [machineId, setMachineIdState] = useState("");
  const [interests, setInterests] = useState<string[]>([]);
  const [skillsText, setSkillsText] = useState("");
  const [budgetUsd, setBudgetUsd] = useState("");
  const [hoursPerWeek, setHoursPerWeek] = useState("");
  const [freeFirst, setFreeFirst] = useState(false);

  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");
  const [missingHardwareErrors, setMissingHardwareErrors] = useState<Record<string, string>>({});

  useEffect(() => {
    setUserIdState(getDevUserId());
    setMachineIdState(getSavedMachineId());
  }, []);

  function handleUserIdChange(value: string) {
    setUserIdState(value);
    setDevUserId(value);
  }

  function handleMachineIdChange(value: string) {
    setMachineIdState(value);
    setSavedMachineId(value);
  }

  function toggleInterest(interest: string) {
    setInterests((prev) =>
      prev.includes(interest) ? prev.filter((item) => item !== interest) : [...prev, interest],
    );
  }

  function handleFreeFirstToggle(checked: boolean) {
    setFreeFirst(checked);
    if (checked) {
      setBudgetUsd("0");
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setErrorMessage("");
    setMissingHardwareErrors({});

    if (!userId.trim()) {
      setErrorMessage("Please enter a valid Learner User UUID above.");
      return;
    }
    if (!machineId.trim()) {
      setErrorMessage("No saved machine ID found. Please save your machine inventory first.");
      return;
    }

    const parsedBudget =
      budgetUsd.trim() === "" ? null : Number(budgetUsd.trim());
    if (parsedBudget !== null && (!Number.isFinite(parsedBudget) || parsedBudget < 0)) {
      setErrorMessage("Budget (USD) must be 0 or greater.");
      return;
    }

    const parsedHours =
      hoursPerWeek.trim() === "" ? null : Number(hoursPerWeek.trim());
    if (parsedHours !== null && (!Number.isFinite(parsedHours) || parsedHours < 0)) {
      setErrorMessage("Hours per week must be 0 or greater.");
      return;
    }

    const skills = skillsText
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);

    setSubmitting(true);
    try {
      await upsertProfile(
        {
          interests,
          skills,
          budget_usd: freeFirst && parsedBudget === null ? 0 : parsedBudget,
          hours_per_week: parsedHours,
        },
        userId,
      );

      const assessment = await createAssessment(machineId.trim(), userId);
      setSavedAssessmentId(assessment.assessment_id);
      router.push(`/results?id=${encodeURIComponent(assessment.assessment_id)}`);
    } catch (err) {
      if (err instanceof ApiError) {
        setErrorMessage(err.message);
        if (Object.keys(err.fieldErrors).length > 0) {
          setMissingHardwareErrors(err.fieldErrors);
        }
      } else {
        setErrorMessage(
          "Could not reach the FastAPI backend. Check that it is running on port 8000.",
        );
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="mx-auto max-w-4xl px-4 py-10">
      <DevUserBanner userId={userId} onChange={handleUserIdChange} />

      <Card>
        <CardHeader>
          <CardTitle className="font-display text-2xl">Your goals &amp; learner profile</CardTitle>
          <CardDescription>
            Save your learning preferences and run the deterministic backend rule engine against your
            saved machine inventory.
          </CardDescription>
        </CardHeader>

        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-6">
            <div className="rounded-md border border-border bg-muted/30 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <Label htmlFor="machine_id" className="text-xs text-muted-foreground">
                  Linked Machine ID (from /machine)
                </Label>
                <Link href="/machine" className="text-xs font-medium text-primary hover:underline">
                  Edit / create machine →
                </Link>
              </div>
              <Input
                id="machine_id"
                className="mt-2 h-9 font-mono text-xs"
                placeholder="Save a machine on /machine or paste a machine UUID"
                value={machineId}
                onChange={(e) => handleMachineIdChange(e.target.value)}
              />
            </div>

            <div className="space-y-2">
              <Label>Interests</Label>
              <div className="flex flex-wrap gap-2">
                {INTEREST_OPTIONS.map((interest) => {
                  const selected = interests.includes(interest);
                  return (
                    <button
                      key={interest}
                      type="button"
                      onClick={() => toggleInterest(interest)}
                      className={cn(
                        "rounded-full border px-3.5 py-1.5 text-sm font-medium transition-colors",
                        selected
                          ? "border-primary bg-primary text-primary-foreground"
                          : "border-border bg-background text-foreground hover:bg-muted",
                      )}
                    >
                      {interest}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-3">
              <div className="space-y-1.5 sm:col-span-1">
                <Label htmlFor="skills">Current skills</Label>
                <Input
                  id="skills"
                  placeholder="e.g. Python, HTML"
                  value={skillsText}
                  onChange={(e) => setSkillsText(e.target.value)}
                />
                <p className="text-xs text-muted-foreground">Comma-separated</p>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="budget_usd">Budget (USD)</Label>
                <Input
                  id="budget_usd"
                  type="number"
                  min={0}
                  step="any"
                  disabled={freeFirst}
                  placeholder="Optional"
                  value={budgetUsd}
                  onChange={(e) => setBudgetUsd(e.target.value)}
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="hours_per_week">Hours / week</Label>
                <Input
                  id="hours_per_week"
                  type="number"
                  min={0}
                  step="any"
                  placeholder="Optional"
                  value={hoursPerWeek}
                  onChange={(e) => setHoursPerWeek(e.target.value)}
                />
              </div>
            </div>

            <label className="flex items-center gap-2 text-sm text-foreground">
              <input
                type="checkbox"
                checked={freeFirst}
                onChange={(e) => handleFreeFirstToggle(e.target.checked)}
              />
              Prefer free resources first (sets budget to $0)
            </label>

            {errorMessage && (
              <div
                role="alert"
                className="space-y-2 rounded-md border border-destructive bg-destructive/15 p-4 text-sm"
              >
                <p className="font-medium text-foreground">{errorMessage}</p>
                {Object.keys(missingHardwareErrors).length > 0 && (
                  <>
                    <ul className="list-disc space-y-1 pl-5 text-xs text-muted-foreground">
                      {Object.entries(missingHardwareErrors).map(([field, msg]) => (
                        <li key={field}>
                          <code className="font-mono text-foreground">{field}</code>: {msg}
                        </li>
                      ))}
                    </ul>
                    <div className="pt-1">
                      <Link
                        href="/machine"
                        className={buttonVariants({ variant: "outline", size: "sm" })}
                      >
                        Update machine specifications →
                      </Link>
                    </div>
                  </>
                )}
              </div>
            )}

            <div className="flex items-center justify-between gap-4">
              {submitting ? (
                <Badge variant="secondary">
                  Saving profile &amp; running deterministic rule engine…
                </Badge>
              ) : (
                <span />
              )}
              <Button type="submit" size="lg" disabled={submitting}>
                {submitting ? "Checking feasibility…" : "Check feasibility"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </main>
  );
}
