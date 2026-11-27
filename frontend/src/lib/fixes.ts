// Resume fix suggestions for one career, built only from data the backend already returns:
// task matches, requirement evidence and the quality rewrites. Nothing here invents content.
import type { Analysis, Career, Requirement, Rewrite } from "./types";

export type LineReason =
  | { kind: "wording"; rewrite: Rewrite }
  | { kind: "task"; task: string; similarity: number }
  | { kind: "skill"; skill: string; category: Requirement["category"]; similarity: number | null };

export interface LineFix {
  line: string;
  reasons: LineReason[];
}

export interface KeywordFix {
  name: string;
  category: Requirement["category"] | "custom";
  importance: number | null;
  hot: boolean;
  in_demand: boolean;
}

export interface CareerFixes {
  lines: LineFix[];
  tools: KeywordFix[];
  skills: KeywordFix[];
  fromAi: boolean;
}

/** Same line in different shapes (bullets, spacing, case) compares equal. */
export function normLine(s: string) {
  return s
    .replace(/^[\s•●▪◦‣*\-–—·]+/, "")
    .replace(/\s+/g, " ")
    .trim()
    .toLowerCase();
}

export function careerFixes(c: Career, a: Pick<Analysis, "quality" | "evidence_rules">): CareerFixes {
  const closeMin = a.evidence_rules?.task_close_min ?? 0.5;
  const byLine = new Map<string, LineFix>();
  const add = (line: string, reason: LineReason) => {
    const key = normLine(line);
    if (!key) return;
    const cur = byLine.get(key) ?? { line, reasons: [] };
    cur.reasons.push(reason);
    byLine.set(key, cur);
  };

  // Resume lines this career's match leans on: task matches and requirement evidence.
  const evidenceLines = new Set<string>();
  for (const m of c.evidence.task_matches) evidenceLines.add(normLine(m.resume_text));
  for (const r of c.requirements.items) if (r.evidence?.text) evidenceLines.add(normLine(r.evidence.text));

  // 1. Wording rewrites (from the resume review) for lines that count as evidence for this career.
  for (const rw of a.quality.rewrites ?? []) {
    if (evidenceLines.has(normLine(rw.original))) add(rw.original, { kind: "wording", rewrite: rw });
  }

  // 2. Lines that only loosely match one of this career's O*NET tasks.
  for (const m of c.evidence.task_matches) {
    const related = (m.strength ?? (m.similarity >= closeMin ? "close" : "related")) === "related";
    if (related) add(m.resume_text, { kind: "task", task: m.onet_task, similarity: m.similarity });
  }

  // 3. Lines close to a requirement that still could not be confirmed.
  for (const r of c.requirements.items) {
    if (r.status !== "evidenced" && r.evidence?.type === "related" && r.evidence.text) {
      add(r.evidence.text, { kind: "skill", skill: r.name, category: r.category, similarity: r.evidence.similarity ?? null });
    }
  }

  const weight = (f: LineFix) => f.reasons.length * 10 + (f.reasons.some((x) => x.kind === "wording") ? 5 : 0);
  const lines = [...byLine.values()].sort((x, y) => weight(y) - weight(x));

  const kw = (r: Requirement): KeywordFix => ({ name: r.name, category: r.category, importance: r.importance, hot: r.hot, in_demand: r.in_demand });
  const items = c.requirements.items;

  // Named tools and software that never appear in the resume, in-demand and hot first.
  const tools = items
    .filter((r) => r.status === "not_found")
    .map(kw)
    .sort((x, y) => Number(y.in_demand) - Number(x.in_demand) || Number(y.hot) - Number(x.hot) || (y.importance ?? 0) - (x.importance ?? 0));

  // Abstract skills and knowledge the wording did not show (no close sentence either), most important first.
  let skills = items
    .filter((r) => r.status === "not_confirmed" && r.evidence?.type !== "related")
    .map(kw)
    .sort((x, y) => (y.importance ?? 0) - (x.importance ?? 0))
    // O*NET lists some names (e.g. Mathematics) as both a skill and a knowledge area; show each name once.
    .filter((k, i, all) => all.findIndex((o) => o.name === k.name) === i);

  // Emerging roles have no O*NET requirement rows; fall back to the backend's own analysis of the role.
  let fromAi = false;
  if (!items.length && c.custom_analysis?.skills_to_develop?.length) {
    fromAi = true;
    skills = c.custom_analysis.skills_to_develop.map((name) => ({ name, category: "custom", importance: null, hot: false, in_demand: false }));
  }

  return { lines, tools, skills, fromAi };
}
