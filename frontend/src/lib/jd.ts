// Job-description match: types and API call for POST /api/jd-match (backend/app/jd_match.py).
import { ApiError } from "./api";

export type ReqStatus = "shown" | "partly" | "related" | "not_shown";
export type ReqPriority = "required" | "preferred" | "responsibility" | "general";

export interface JdTool { name: string; label: string; jd_text: string; status: "shown" | "not_shown"; resume_line: string | null }
export interface JdRequirement {
  text: string; section: string; priority: ReqPriority; status: ReqStatus; similarity: number | null; tools: string[];
  evidence: null | { type: "named" | "sentence" | "shared_wording"; text: string; missing?: string[] };
}
export interface JdExperience { resume_text: string; jd_text: string; similarity: number | null; strength: "close" | "related" }
export interface JdYears {
  status: "met" | "below" | "not_stated"; jd: { text: string; min: number; max: number | null }[]; required_min?: number;
  resume_years: number | null; resume_line: string | null; note: string;
}
export interface JdEducation {
  status: "met" | "below" | "not_shown" | "check" | "not_stated"; jd_lines: string[]; resume_lines: string[];
  required_level: string | null; resume_level: string | null; fields_required: string[]; fields_shown: string[]; note: string;
}
export interface JdStrength { name: string; status: "shown" | "not_shown"; resume_text: string | null }
export interface JdImprovement { priority: "high" | "medium" | "low"; area: string; text: string; why: string }
export interface JdInterview { kind: "story" | "technical" | "gap" | "behavioural" | "research"; text: string }
export interface JdMatch {
  title: string | null;
  counts: { requirements: number; shown: number; partly: number; related: number; not_shown: number; required_not_shown: number; tools: number; tools_shown: number; strengths: number };
  tools: JdTool[]; requirements: JdRequirement[]; experience: JdExperience[]; years: JdYears; education: JdEducation;
  strengths: JdStrength[]; improvements: JdImprovement[]; interview: JdInterview[];
  method: "sentence_model" | "shared_wording"; thresholds: { close: number; related: number }; dropped_statements: number; notice: string;
}

export const JD_MIN_WORDS = 40;

export async function compareJd(session_id: string, text: string): Promise<JdMatch> {
  let res: Response;
  try {
    res = await fetch("/api/jd-match", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ session_id, text }) });
  } catch {
    throw new ApiError("network", "Cannot reach the CareerAI server. Check that it is running (START_CAREERAI.bat) and try again.");
  }
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(body?.error?.code ?? `http_${res.status}`, body?.error?.message ?? `The server returned an error (HTTP ${res.status}).`, res.status);
  return body as JdMatch;
}
