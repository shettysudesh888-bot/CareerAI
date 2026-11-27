// Typed client for the CareerAI FastAPI backend (contract: CareerAI_Frontend_Reference/contracts/).
import type { Analysis, AssistantReply, Career, Roadmap, ExtractResponse, Health, Jobs, Meta, OccupationSearch, Preferences, RoadmapPace, RoadmapResponse, TargetCareerResponse, Validation } from "./types";

export class ApiError extends Error {
  constructor(public code: string, message: string, public status = 0) { super(message); }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, init);
  } catch {
    throw new ApiError("network", "Cannot reach the CareerAI server. Check that it is running (START_CAREERAI.bat) and try again.");
  }
  const type = res.headers.get("content-type") || "";
  if (!res.ok) {
    if (type.includes("application/json")) {
      const body = await res.json().catch(() => null);
      if (body?.error) throw new ApiError(body.error.code, body.error.message, res.status);
    }
    throw new ApiError("http_" + res.status, `The server returned an error (HTTP ${res.status}).`, res.status);
  }
  return (type.includes("application/json") ? res.json() : res.blob()) as Promise<T>;
}

const json = (body: unknown): RequestInit => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const api = {
  health: () => request<Health>("/api/health"),
  meta: () => request<Meta>("/api/meta"),
  upload: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<ExtractResponse>("/api/resume/upload", { method: "POST", body: fd });
  },
  paste: (text: string, session_id?: string) => request<ExtractResponse>("/api/resume/text", json({ text, session_id })),
  revalidate: (session_id: string, text: string) =>
    request<{ session_id: string; text: string; warnings: string[]; validation: Validation }>("/api/resume/validate", json({ session_id, text })),
  analyze: (session_id: string, text: string, confirm_review: boolean, preferences: Preferences) =>
    request<Analysis>("/api/analyze", json({ session_id, text, confirm_review, preferences })),
  analysis: (session_id: string) => request<Analysis>(`/api/session/${encodeURIComponent(session_id)}/analysis`),
  /** Target careers and the roadmap in use per career, for restoring after a page reload. */
  workspace: (session_id: string) =>
    request<{ target_careers: Record<string, Career>; active_roadmaps: Record<string, Roadmap> }>(`/api/session/${encodeURIComponent(session_id)}/workspace`),
  jobs: (session_id: string, code: string, location: string, country: string) => request<Jobs>("/api/jobs", json({ session_id, code, location, country })),
  occupations: (query: string) => request<{ occupations: OccupationSearch[] }>(`/api/occupations?query=${encodeURIComponent(query)}`),
  targetCareer: (
    session_id: string,
    opts: { query?: string; code?: string; clarification?: string; consent_external?: boolean; force_refresh?: boolean; preferences: Preferences },
  ) => request<TargetCareerResponse>("/api/target-career", json({ session_id, ...opts })),
  standardRoadmap: (session_id: string, code: string, opts: { pace: RoadmapPace; weekly_hours: number; career_objective: string }) =>
    request<RoadmapResponse>("/api/roadmap/standard", json({ session_id, code, ...opts })),
  aiRoadmap: (
    session_id: string,
    code: string,
    consent_external: boolean,
    opts?: { pace?: RoadmapPace; weekly_hours?: number; career_objective?: string; force_refresh?: boolean },
  ) => request<RoadmapResponse>("/api/roadmap/ai", json({ session_id, code, consent_external, ...opts })),
  assistant: (session_id: string, message: string, career_code: string | null, mode: "guided" | "external", consent_external: boolean) =>
    request<AssistantReply>("/api/assistant", json({ session_id, message, career_code, mode, consent_external })),
  /** layout "summary" = one-page career snapshot; "full" = the multi-page report. */
  report: (session_id: string, career?: string, layout: "full" | "summary" = "full") => {
    const q = new URLSearchParams();
    if (career) q.set("career", career);
    if (layout !== "full") q.set("layout", layout);
    const qs = q.toString();
    return request<Blob>(`/api/report/${encodeURIComponent(session_id)}${qs ? `?${qs}` : ""}`);
  },
  deleteSession: (session_id: string) => request<{ deleted: boolean }>(`/api/session/${encodeURIComponent(session_id)}`, { method: "DELETE" }),
};

export function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
