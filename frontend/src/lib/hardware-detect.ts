// Genuine browser-only hardware detection (SDD Section 6.1).
// Unknown specifications ALWAYS remain null — never fabricated or defaulted.

export type HardwareFieldKey =
  | "cpu_model"
  | "cpu_cores"
  | "ram_gb"
  | "storage_gb"
  | "storage_type"
  | "os"
  | "has_gpu"
  | "gpu_model"
  | "gpu_vram_gb";

export type BrowserDetectionResult = {
  cpu_cores: number | null;
  ram_gb: number | null;
  os: "Windows" | "Linux" | "macOS" | null;
  gpu_model: string | null;
  detectedFields: HardwareFieldKey[];
  raw: Record<string, unknown>;
  notes: string[];
};

function detectOS(): { os: "Windows" | "Linux" | "macOS" | null; rawPlatform: string | null } {
  if (typeof navigator === "undefined") return { os: null, rawPlatform: null };

  const nav = navigator as Navigator & {
    userAgentData?: { platform?: string };
  };
  const platform = nav.userAgentData?.platform?.trim() || null;
  const ua = navigator.userAgent || "";

  // Mobile UAs contain "Linux" (Android) or "Mac" (iOS); do not misclassify them as desktop OS.
  if (/Android|iPhone|iPad|iPod/i.test(ua)) {
    return { os: null, rawPlatform: platform ?? ua };
  }

  const hint = (platform || ua).toLowerCase();
  if (hint.includes("win")) return { os: "Windows", rawPlatform: platform ?? ua };
  if (hint.includes("mac")) return { os: "macOS", rawPlatform: platform ?? ua };
  if (hint.includes("linux") && !hint.includes("cros")) {
    return { os: "Linux", rawPlatform: platform ?? ua };
  }

  return { os: null, rawPlatform: platform ?? (ua || null) };
}

function detectWebGLRenderer(): string | null {
  if (typeof document === "undefined") return null;
  try {
    const canvas = document.createElement("canvas");
    const gl =
      canvas.getContext("webgl2") ||
      canvas.getContext("webgl") ||
      canvas.getContext("experimental-webgl");
    if (!gl || typeof (gl as WebGLRenderingContext).getExtension !== "function") {
      return null;
    }
    const webgl = gl as WebGLRenderingContext;
    const ext = webgl.getExtension("WEBGL_debug_renderer_info");
    if (!ext) return null;
    const renderer = webgl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
    if (typeof renderer === "string" && renderer.trim().length > 0) {
      return renderer.trim();
    }
    return null;
  } catch {
    return null;
  }
}

export function detectBrowserHardware(): BrowserDetectionResult {
  const nav =
    typeof navigator !== "undefined"
      ? (navigator as Navigator & { deviceMemory?: number })
      : null;

  const detectedFields: HardwareFieldKey[] = [];
  const notes: string[] = [];

  let cpu_cores: number | null = null;
  const hwConcurrency = nav?.hardwareConcurrency;
  if (typeof hwConcurrency === "number" && Number.isInteger(hwConcurrency) && hwConcurrency > 0) {
    cpu_cores = hwConcurrency;
    detectedFields.push("cpu_cores");
  }

  let ram_gb: number | null = null;
  const devMem = nav?.deviceMemory;
  if (typeof devMem === "number" && Number.isFinite(devMem) && devMem > 0) {
    ram_gb = devMem;
    detectedFields.push("ram_gb");
    if (devMem >= 8) {
      notes.push("Browsers cap navigator.deviceMemory at 8 GB. Edit RAM if your PC has more.");
    }
  } else {
    notes.push("RAM could not be detected by this browser; please enter it manually.");
  }

  const { os, rawPlatform } = detectOS();
  if (os !== null) {
    detectedFields.push("os");
  } else {
    notes.push("Desktop OS could not be confirmed; please select it manually.");
  }

  const gpu_model = detectWebGLRenderer();
  if (gpu_model !== null) {
    detectedFields.push("gpu_model");
  }

  notes.push(
    "Browsers cannot expose CPU model, free disk storage, dedicated GPU status, or exact VRAM. Please enter these manually.",
  );

  const raw: Record<string, unknown> = {
    source: "browser_navigator_webgl",
    captured_at: new Date().toISOString(),
    hardwareConcurrency: hwConcurrency ?? null,
    deviceMemory: devMem ?? null,
    platformHint: rawPlatform,
    webglRenderer: gpu_model,
  };

  return {
    cpu_cores,
    ram_gb,
    os,
    gpu_model,
    detectedFields,
    raw,
    notes,
  };
}
