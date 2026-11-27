export type Decision = "ACCEPT" | "REVIEW" | "REJECT";

export interface ValidationReason { code: string; message: string; effect: "supports" | "concern" | "reject"; points: number }
export interface Validation {
  decision: Decision; summary: string; points: number; reasons: ValidationReason[];
  stats: { words: number; lines: number; sections: string[]; letter_ratio: number }; method: string;
}
export interface ExtractResponse {
  session_id: string; text: string; warnings: string[]; validation: Validation;
  source: { type: string; filename?: string; pages?: number; pages_read?: number; characters: number; words: number; edited?: boolean };
}
export interface Preferences {
  location: string; country: string; experience_stage: "" | "fresher" | "early" | "experienced" | "career_change";
  interests: string; use_interests_for_ranking: boolean;
}
export interface TaskMatch { resume_text: string; onet_task: string; similarity: number; strength?: "close" | "related" }
export interface Requirement {
  name: string; category: "software" | "essential_skills" | "knowledge" | "transferable_skills"; importance: number | null; level?: number | null;
  hot: boolean; in_demand: boolean; source: string; status: "evidenced" | "not_found" | "not_confirmed"; description?: string | null;
  evidence: null | { type: "named" | "semantic" | "related"; text: string | null; matched?: string; similarity?: number };
}
export interface Requirements {
  items: Requirement[]; listed: number; evidenced: number; coverage: number | null;
  by_category: Record<string, { listed: number; evidenced: number }>; data_note: string | null;
}
export type RoadmapPace = "relaxed" | "balanced" | "intensive";
export interface RoadmapTopic { id: string; title: string; priority: "core" | "supporting"; rationale: string }
export interface RoadmapAction { id: string; text: string }
export interface RoadmapExercise { id: string; title: string; description: string; safety_note?: string | null }
export interface RoadmapResource { title: string; kind: "documentation" | "platform" | "search_term" | "subject"; source: string; search_term: string; url: string | null }
export interface RoadmapPhase {
  id: string; phase_number: number; title: string; objective: string; why_it_matters: string;
  estimated_effort: string; topics: RoadmapTopic[]; actions: RoadmapAction[];
  practical_exercises: RoadmapExercise[]; tools: string[]; resources: RoadmapResource[];
  deliverable: string; milestone: string;
}
export interface RoadmapMilestone { id: string; phase_number: number; title: string; description: string }
export interface RoadmapPreferences { pace: RoadmapPace; weekly_hours: number; career_objective: string; using_defaults: boolean }
export interface Roadmap {
  id: string; mode: "standard" | "gemini"; mode_label: string; career_code: string; career_title: string;
  objective: string; career_stage: string; preferences: RoadmapPreferences;
  estimated_duration: string; weekly_effort: string; phase_count: number;
  phases: RoadmapPhase[]; milestones: RoadmapMilestone[];
  qualification_notice: string; disclaimer: string; data_note: string | null;
}
export interface JobSearch { keyword: string; linkedin: string; indeed: string }
export interface Jobs { keywords: string[]; searches: JobSearch[]; location: string; country: string; notice: string }
export interface JobZone { zone: number; name: string | null; experience: string | null; education: string | null; training: string | null; examples: string | null }
export interface CustomCareerAnalysis {
  status: string;
  normalized_title: string;
  specialization: string;
  overview: string;
  responsibilities: string[];
  evidenced_skills: string[];
  transferable_skills: string[];
  skills_to_develop: string[];
  typical_tools: string[];
  education_experience: string;
  preparation_priorities: string[];
  next_actions: string[];
  sample_job_titles: string[];
  regulated_notice: string | null;
  related_onet_note: string;
}
export interface TargetCareerResponse {
  status: "ok" | "needs_clarification";
  career?: Career;
  clarification_prompt?: string;
  clarification_options?: string[];
  cached?: boolean;
}
export interface Career {
  rank: number; code: string; title: string; description: string; onet_url: string | null;
  scores: Record<string, number>; primary_score: number; semantic_similarity: number | null; strength: "strong" | "moderate" | "weak" | "unknown";
  evidence: { task_matches: TaskMatch[]; shared_terms: string[]; skills_evidenced: string[] };
  details: Record<string, unknown>; job_zone: JobZone | null; job_zone_number: number | null;
  data_availability: Record<string, boolean>; requirements: Requirements; roadmap: Roadmap; jobs: Jobs;
  sample_job_titles: string[]; top_tasks: string[];
  target_career?: boolean;
  match_type?: "exact_onet" | "related_onet" | "custom_ai" | "unmatched_no_ai";
  source_label?: string;
  related_onet?: { code: string; title: string; onet_url: string } | null;
  custom_analysis?: CustomCareerAnalysis | null;
  ai_notice?: string | null;
}
export interface QualityDimension { key: string; name: string; score: number; max: number; findings: string[]; suggestions: string[] }
export interface Rewrite { original: string; suggestion: string; why: string[]; kind?: "weak_opening" | "first_person" | "tense" | "missing_result" }
export interface EvidenceRules { task_evidence_min: number; task_close_min?: number; skill_evidence_min: number; skill_related_min?: number; statement_rule: string; strength: { strong: number; moderate: number } }
export interface Quality {
  score: number; max: number; label: string; dimensions: QualityDimension[]; disclaimer: string; rewrites: Rewrite[];
  stats: Record<string, number>;
}
export interface ComparisonRow {
  rank: number; code: string; title: string; primary_score: number; scores: Record<string, number>; semantic_similarity: number | null;
  strength: string; requirements_listed: number; requirements_evidenced: number; coverage: number | null;
  by_category: Record<string, { listed: number; evidenced: number }>; evidenced: string[]; not_found: string[]; not_confirmed: string[];
  job_zone: number | null; job_zone_name: string | null; preparation: string | null; task_evidence_count: number;
}
export interface CatalogCounts {
  occupations?: number; tasks?: number; software_names?: number; elements?: number; tfidf_vocabulary?: number;
  occupations_with_tasks?: number; occupations_with_essential_skills?: number;
}
export interface CatalogInfo {
  kind: "official_onet" | "test_fixture"; onet_version: string; occupations: number; built_at: string;
  license: string; source: string | null; counts?: CatalogCounts;
}
export interface DomainPrediction { category: string; similarity: number }
export interface CareerDomains {
  status: "ok" | "disabled" | "unavailable";
  model?: string; score_semantics?: string; predictions?: DomainPrediction[];
}
export interface Analysis {
  session_id: string;
  predictor: { name: string; version: string; type: string; score_semantics: string; model?: string; weights?: Record<string, number> };
  catalog: CatalogInfo; careers: Career[]; match_quality: { level: string; message: string };
  comparison: ComparisonRow[]; resume_skills: { name: string; source: string; evidence: string; in_context: boolean; onet_names?: string[] }[];
  quality: Quality; improvements: { text: string; area: string; basis: string }[]; preferences: Preferences;
  career_domains: CareerDomains;
  notices: { similarity: string; skills: string; data: string; fixture: boolean }; validation: Validation; timing_ms: number;
  evidence_rules?: EvidenceRules;
}
export interface Health {
  status: "ok" | "degraded"; app_version: string; problems: string[];
  ready?: boolean; warm_up?: "warming" | "ready" | "failed";
  model: { loaded: boolean; verified?: boolean; id: string; revision: string };
  index: Partial<CatalogInfo> & { available: boolean; error?: string };
  predictor: { name: string } | null;
}
export interface Meta {
  limits: { max_upload_mb: number; max_pdf_pages: number; max_text_chars: number; session_ttl_minutes: number; accepted_types: string[] };
  assistant: { external_available: boolean; provider: string | null; model: string | null };
  indeed_countries: string[];
}
export interface AssistantReply { mode: "guided" | "external"; answer: string; intent: string; sources: string[]; suggestions: string[]; notice: string | null }
export interface OccupationSearch { code: string; title: string; description: string }
export interface RoadmapResponse { mode: "standard" | "gemini" | "fallback"; roadmap: Roadmap; notice: string; cached: boolean }
