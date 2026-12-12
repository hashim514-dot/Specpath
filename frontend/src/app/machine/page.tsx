"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { DevUserBanner } from "@/components/DevUserBanner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, createMachine, type MachineCreateRequest } from "@/lib/api";
import { detectBrowserHardware, type HardwareFieldKey } from "@/lib/hardware-detect";
import { getDevUserId, setDevUserId, setSavedMachineId } from "@/lib/session";

type FormState = {
  cpu_model: string;
  cpu_cores: string;
  ram_gb: string;
  storage_gb: string;
  storage_type: string;
  os: string;
  has_gpu: "" | "true" | "false";
  gpu_model: string;
  gpu_vram_gb: string;
};

const INITIAL_FORM: FormState = {
  cpu_model: "",
  cpu_cores: "",
  ram_gb: "",
  storage_gb: "",
  storage_type: "",
  os: "",
  has_gpu: "",
  gpu_model: "",
  gpu_vram_gb: "",
};

const selectClassName =
  "flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50";

export default function MachinePage() {
  const router = useRouter();
  const [userId, setUserIdState] = useState("");
  const [hasDevice, setHasDevice] = useState(true);
  const [form, setForm] = useState<FormState>(INITIAL_FORM);
  const [detectedFields, setDetectedFields] = useState<Set<HardwareFieldKey>>(new Set());
  const [editedFields, setEditedFields] = useState<Set<HardwareFieldKey>>(new Set());
  const [detectedRaw, setDetectedRaw] = useState<Record<string, unknown> | null>(null);
  const [detectionNotes, setDetectionNotes] = useState<string[]>([]);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    setUserIdState(getDevUserId());
  }, []);

  function handleUserIdChange(value: string) {
    setUserIdState(value);
    setDevUserId(value);
  }

  function updateField<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((prev) => {
      const next = { ...prev, [key]: value };
      if (key === "has_gpu" && value !== "true") {
        next.gpu_vram_gb = "";
      }
      return next;
    });

    const fieldKey = key as HardwareFieldKey;
    if (detectedFields.has(fieldKey)) {
      setEditedFields((prev) => new Set(prev).add(fieldKey));
    }
    setFieldErrors((prev) => {
      if (!prev[fieldKey]) return prev;
      const copy = { ...prev };
      delete copy[fieldKey];
      return copy;
    });
  }

  function handleDetect() {
    const result = detectBrowserHardware();
    const detectedSet = new Set<HardwareFieldKey>(result.detectedFields);

    setForm((prev) => ({
      ...prev,
      cpu_cores: result.cpu_cores !== null ? String(result.cpu_cores) : prev.cpu_cores,
      ram_gb: result.ram_gb !== null ? String(result.ram_gb) : prev.ram_gb,
      os: result.os !== null ? result.os : prev.os,
      gpu_model: result.gpu_model !== null ? result.gpu_model : prev.gpu_model,
    }));
    setDetectedFields(detectedSet);
    setEditedFields(new Set());
    setDetectedRaw(result.raw);
    setDetectionNotes(result.notes);
    setFieldErrors({});
    setFormError("");
  }

  function validateClient(): { errors: Record<string, string>; payload: MachineCreateRequest | null } {
    const errors: Record<string, string> = {};

    const parseOptionalPositiveFloat = (raw: string, key: string, label: string): number | null => {
      const trimmed = raw.trim();
      if (!trimmed) return null;
      const num = Number(trimmed);
      if (!Number.isFinite(num) || num <= 0) {
        errors[key] = `${label} must be a positive number.`;
        return null;
      }
      return num;
    };

    const parseOptionalPositiveInt = (raw: string, key: string, label: string): number | null => {
      const trimmed = raw.trim();
      if (!trimmed) return null;
      const num = Number(trimmed);
      if (!Number.isInteger(num) || num <= 0) {
        errors[key] = `${label} must be a positive integer.`;
        return null;
      }
      return num;
    };

    const parseOptionalNonNegativeFloat = (
      raw: string,
      key: string,
      label: string,
    ): number | null => {
      const trimmed = raw.trim();
      if (!trimmed) return null;
      const num = Number(trimmed);
      if (!Number.isFinite(num) || num < 0) {
        errors[key] = `${label} cannot be negative.`;
        return null;
      }
      return num;
    };

    const ram_gb = parseOptionalPositiveFloat(form.ram_gb, "ram_gb", "RAM (GB)");
    const storage_gb = parseOptionalPositiveFloat(form.storage_gb, "storage_gb", "Storage (GB)");
    const cpu_cores = parseOptionalPositiveInt(form.cpu_cores, "cpu_cores", "CPU cores");
    const gpu_vram_gb =
      form.has_gpu === "true"
        ? parseOptionalNonNegativeFloat(form.gpu_vram_gb, "gpu_vram_gb", "GPU memory (GB)")
        : null;

    if (Object.keys(errors).length > 0) {
      return { errors, payload: null };
    }

    const has_gpu =
      form.has_gpu === "true" ? true : form.has_gpu === "false" ? false : null;

    const payload: MachineCreateRequest = {
      cpu_model: form.cpu_model.trim() || null,
      gpu_model: form.gpu_model.trim() || null,
      os: form.os.trim() || null,
      storage_type: form.storage_type.trim() || null,
      ram_gb,
      gpu_vram_gb,
      storage_gb,
      cpu_cores,
      has_gpu,
      has_device: true,
      user_edited: editedFields.size > 0,
      detected_raw: detectedRaw,
    };

    return { errors: {}, payload };
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setFormError("");
    setFieldErrors({});

    if (!userId.trim()) {
      setFormError("Please enter a valid Learner User UUID above before saving.");
      return;
    }

    let payload: MachineCreateRequest;
    if (!hasDevice) {
      payload = {
        cpu_model: null,
        gpu_model: null,
        os: null,
        storage_type: null,
        ram_gb: null,
        gpu_vram_gb: null,
        storage_gb: null,
        cpu_cores: null,
        has_gpu: null,
        has_device: false,
        user_edited: false,
        detected_raw: null,
      };
    } else {
      const validation = validateClient();
      if (!validation.payload) {
        setFieldErrors(validation.errors);
        setFormError("Please fix the highlighted hardware fields.");
        return;
      }
      payload = validation.payload;
    }

    setSubmitting(true);
    try {
      const saved = await createMachine(payload, userId);
      setSavedMachineId(saved.id);
      router.push("/profile");
    } catch (err) {
      if (err instanceof ApiError) {
        setFormError(err.message);
        if (Object.keys(err.fieldErrors).length > 0) {
          setFieldErrors(err.fieldErrors);
        }
      } else {
        setFormError("Could not reach the FastAPI backend. Check that it is running on port 8000.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  function renderFieldStatus(field: HardwareFieldKey) {
    if (editedFields.has(field)) {
      return <Badge variant="warning">Edited</Badge>;
    }
    if (detectedFields.has(field)) {
      return <Badge variant="success">Detected</Badge>;
    }
    return null;
  }

  return (
    <main className="mx-auto max-w-4xl px-4 py-10">
      <DevUserBanner userId={userId} onChange={handleUserIdChange} />

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle className="font-display text-2xl">Your machine</CardTitle>
              <CardDescription className="mt-1">
                {hasDevice
                  ? "Detected values are pre-filled when available. Edit anything that is inaccurate, and leave unknown specifications blank."
                  : "No hardware specifications are needed. Your no-device status will be saved so you can continue to your learner profile and explore roadmaps."}
              </CardDescription>
            </div>
            {hasDevice && (
              <Button type="button" variant="outline" onClick={handleDetect}>
                Detect browser specs
              </Button>
            )}
          </div>
          <div className="flex flex-wrap gap-2 pt-3">
            <Button
              type="button"
              variant={hasDevice ? "default" : "outline"}
              size="sm"
              onClick={() => {
                setHasDevice(true);
                setFormError("");
              }}
            >
              I have a computer
            </Button>
            <Button
              type="button"
              variant={!hasDevice ? "default" : "outline"}
              size="sm"
              onClick={() => {
                setHasDevice(false);
                setFieldErrors({});
                setFormError("");
              }}
            >
              I do not have a computer
            </Button>
          </div>
          {hasDevice && (
            <div className="flex flex-wrap gap-2 pt-2">
              <Badge variant="secondary">Detected: {detectedFields.size} fields</Badge>
              <Badge variant="secondary">Edited by you: {editedFields.size} fields</Badge>
            </div>
          )}
        </CardHeader>

        <CardContent>
          {hasDevice && detectionNotes.length > 0 && (
            <div className="mb-6 rounded-md border border-border bg-muted/40 p-3 text-xs text-muted-foreground">
              <ul className="list-disc space-y-1 pl-4">
                {detectionNotes.map((note) => (
                  <li key={note}>{note}</li>
                ))}
              </ul>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-6">
            {!hasDevice ? (
              <div className="rounded-md border border-border bg-muted/30 p-4 text-sm text-muted-foreground">
                You selected <strong>I do not have a computer</strong>. SpecPath will not store
                zero or placeholder hardware values and will not fabricate local feasibility
                verdicts. Click <strong>Save and continue</strong> to proceed to your learner
                profile.
              </div>
            ) : (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <Label htmlFor="cpu_model">CPU model</Label>
                  {renderFieldStatus("cpu_model")}
                </div>
                <Input
                  id="cpu_model"
                  placeholder="e.g. Intel Core i5-8250U"
                  value={form.cpu_model}
                  onChange={(e) => updateField("cpu_model", e.target.value)}
                />
                {fieldErrors.cpu_model && (
                  <p className="text-xs text-destructive">{fieldErrors.cpu_model}</p>
                )}
              </div>

              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <Label htmlFor="cpu_cores">CPU cores</Label>
                  {renderFieldStatus("cpu_cores")}
                </div>
                <Input
                  id="cpu_cores"
                  type="number"
                  min={1}
                  step={1}
                  placeholder="Unknown"
                  value={form.cpu_cores}
                  onChange={(e) => updateField("cpu_cores", e.target.value)}
                />
                {fieldErrors.cpu_cores && (
                  <p className="text-xs text-destructive">{fieldErrors.cpu_cores}</p>
                )}
              </div>

              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <Label htmlFor="ram_gb">RAM (GB)</Label>
                  {renderFieldStatus("ram_gb")}
                </div>
                <Input
                  id="ram_gb"
                  type="number"
                  min={0.5}
                  step="any"
                  placeholder="Unknown"
                  value={form.ram_gb}
                  onChange={(e) => updateField("ram_gb", e.target.value)}
                />
                {fieldErrors.ram_gb && (
                  <p className="text-xs text-destructive">{fieldErrors.ram_gb}</p>
                )}
              </div>

              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <Label htmlFor="storage_gb">Free storage (GB)</Label>
                  {renderFieldStatus("storage_gb")}
                </div>
                <Input
                  id="storage_gb"
                  type="number"
                  min={1}
                  step="any"
                  placeholder="Unknown"
                  value={form.storage_gb}
                  onChange={(e) => updateField("storage_gb", e.target.value)}
                />
                {fieldErrors.storage_gb && (
                  <p className="text-xs text-destructive">{fieldErrors.storage_gb}</p>
                )}
              </div>

              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <Label htmlFor="storage_type">Storage type</Label>
                  {renderFieldStatus("storage_type")}
                </div>
                <select
                  id="storage_type"
                  className={selectClassName}
                  value={form.storage_type}
                  onChange={(e) => updateField("storage_type", e.target.value)}
                >
                  <option value="">Unknown / not specified</option>
                  <option value="SSD">SSD</option>
                  <option value="NVMe">NVMe</option>
                  <option value="HDD">HDD</option>
                </select>
              </div>

              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <Label htmlFor="os">Operating system</Label>
                  {renderFieldStatus("os")}
                </div>
                <select
                  id="os"
                  className={selectClassName}
                  value={form.os}
                  onChange={(e) => updateField("os", e.target.value)}
                >
                  <option value="">Unknown / select OS</option>
                  <option value="Windows">Windows</option>
                  <option value="Linux">Linux</option>
                  <option value="macOS">macOS</option>
                </select>
                {fieldErrors.os && <p className="text-xs text-destructive">{fieldErrors.os}</p>}
              </div>

              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <Label htmlFor="has_gpu">Dedicated GPU</Label>
                  {renderFieldStatus("has_gpu")}
                </div>
                <select
                  id="has_gpu"
                  className={selectClassName}
                  value={form.has_gpu}
                  onChange={(e) =>
                    updateField("has_gpu", e.target.value as FormState["has_gpu"])
                  }
                >
                  <option value="">Unknown</option>
                  <option value="true">Yes (Dedicated GPU)</option>
                  <option value="false">No (Integrated only)</option>
                </select>
                {fieldErrors.has_gpu && (
                  <p className="text-xs text-destructive">{fieldErrors.has_gpu}</p>
                )}
              </div>

              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <Label htmlFor="gpu_model">GPU model</Label>
                  {renderFieldStatus("gpu_model")}
                </div>
                <Input
                  id="gpu_model"
                  placeholder="Unknown"
                  value={form.gpu_model}
                  onChange={(e) => updateField("gpu_model", e.target.value)}
                />
              </div>

              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <Label htmlFor="gpu_vram_gb">GPU memory (GB)</Label>
                  {renderFieldStatus("gpu_vram_gb")}
                </div>
                <Input
                  id="gpu_vram_gb"
                  type="number"
                  min={0}
                  step="any"
                  disabled={form.has_gpu !== "true"}
                  placeholder={form.has_gpu === "true" ? "e.g. 6" : "Requires Dedicated GPU = Yes"}
                  value={form.gpu_vram_gb}
                  onChange={(e) => updateField("gpu_vram_gb", e.target.value)}
                />
                {fieldErrors.gpu_vram_gb && (
                  <p className="text-xs text-destructive">{fieldErrors.gpu_vram_gb}</p>
                )}
              </div>
            </div>
            )}

            {formError && (
              <div
                role="alert"
                className="rounded-md border border-destructive bg-destructive/15 p-3 text-sm text-foreground"
              >
                {formError}
              </div>
            )}

            <div className="flex justify-end">
              <Button type="submit" size="lg" disabled={submitting}>
                {submitting ? "Saving machine…" : "Save and continue"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </main>
  );
}
