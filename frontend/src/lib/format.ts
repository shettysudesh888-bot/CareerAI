import type { Career, Requirement } from "./types";

export const STRENGTH: Record<string, { label: string; short: string; tone: "ev" | "ac" | "nf" }> = {
  strong: { label: "Strong foundation", short: "Strong", tone: "ev" },
  moderate: { label: "Moderate alignment", short: "Moderate", tone: "ac" },
  weak: { label: "Exploratory match", short: "Exploratory", tone: "nf" },
  unknown: { label: "Target career", short: "Target", tone: "nf" },
};

export const STATUS: Record<Requirement["status"], { label: string; tone: "ev" | "nc" | "nf" }> = {
  evidenced: { label: "Shown in resume", tone: "ev" },
  not_confirmed: { label: "Not confirmed", tone: "nc" },
  not_found: { label: "Not found", tone: "nf" },
};

export const CATEGORY: Record<Requirement["category"], string> = {
  software: "Software",
  essential_skills: "Essential skill",
  knowledge: "Knowledge",
  transferable_skills: "Transferable",
};
export const CATEGORY_PLURAL: Record<Requirement["category"], string> = {
  software: "Software",
  essential_skills: "Essential skills",
  knowledge: "Knowledge",
  transferable_skills: "Transferable",
};

export const STAGES = [
  { v: "fresher", label: "Student or fresher", hint: "Studying or just graduated" },
  { v: "early", label: "Early career", hint: "Up to about 3 years of work" },
  { v: "experienced", label: "Experienced", hint: "Several years in your field" },
  { v: "career_change", label: "Changing careers", hint: "Moving to a new field" },
] as const;
export const STAGE_LABEL: Record<string, string> = Object.fromEntries(STAGES.map((s) => [s.v, s.label]));

export const COUNTRIES: Record<string, string> = {
  us: "United States", in: "India", uk: "United Kingdom", ca: "Canada", au: "Australia",
  de: "Germany", sg: "Singapore", ae: "United Arab Emirates", ie: "Ireland", nz: "New Zealand",
};

export const cos = (n: number | null | undefined) => (n == null ? "–" : n.toFixed(2));
export const sd = (n: number | null | undefined) => (n == null ? "–" : `${n >= 0 ? "+" : "−"}${Math.abs(n).toFixed(2)} SD`);
export const plural = (n: number, one: string, many = one + "s") => `${n} ${n === 1 ? one : many}`;
export const fmtInt = (n: number | undefined) => (n == null ? "–" : n.toLocaleString("en-US"));

/** Short official title: drops ", Except ..." and ", All Other" qualifiers for compact UI. */
export const shortTitle = (t: string) => t.replace(/,\s*(Except|Including)\b.*$/i, "").replace(/,\s*All Other$/i, "").trim();

export function isTarget(c: Career) {
  return Boolean(c.target_career || c.rank === 0);
}
export function careerBadge(c: Career): string {
  if (!isTarget(c)) return `O*NET ${c.code}`;
  if (c.match_type === "custom_ai") return "Target career · emerging role";
  if (c.match_type === "related_onet") return "Target career · closest O*NET match";
  return `Target career · O*NET ${c.code}`;
}

export function reqCounts(c: Career) {
  const r = c.requirements;
  return { shown: r.evidenced, total: r.listed };
}

export function stripCareerTitle(s: string) {
  return s.length > 42 ? s.slice(0, 40) + "…" : s;
}

/** "Job Zone Four: Considerable Preparation Needed" -> "Considerable preparation needed" */
export function zoneName(n: string | null | undefined) {
  if (!n) return "";
  const t = n.replace(/^Job Zone \w+:\s*/i, "");
  return t.charAt(0) + t.slice(1).toLowerCase();
}

/** Requirements not confirmed but with a related resume sentence (similarity just below the evidence threshold). */
export function relatedCount(c: Career) {
  return c.requirements.items.filter((r) => r.status !== "evidenced" && r.evidence?.type === "related").length;
}
