import { careerFixes, normLine } from "../lib/fixes";
import type { Analysis, Career, Requirement } from "../lib/types";

const req = (over: Partial<Requirement>): Requirement => ({
  name: "X", category: "software", importance: null, hot: false, in_demand: false, source: "onet", status: "evidenced", evidence: null, ...over,
});

const career = {
  code: "15-1252.00", title: "Software Developers",
  evidence: {
    task_matches: [
      { resume_text: "• Built REST APIs in FastAPI", onet_task: "Develop software systems.", similarity: 0.62 },
      { resume_text: "Worked on the team website", onet_task: "Modify existing software.", similarity: 0.41 },
    ],
    shared_terms: [], skills_evidenced: [],
  },
  requirements: {
    items: [
      req({ name: "Git", status: "evidenced", evidence: { type: "named", text: "Git" } }),
      req({ name: "Jira", status: "not_found", hot: true }),
      req({ name: "AWS", status: "not_found", hot: true, in_demand: true }),
      req({ name: "Critical Thinking", category: "essential_skills", status: "not_confirmed", importance: 3.9 }),
      req({ name: "Writing", category: "essential_skills", status: "not_confirmed", importance: 3.2 }),
      req({ name: "Systems Analysis", category: "transferable_skills", status: "not_confirmed", importance: 3.5,
        evidence: { type: "related", text: "Worked on the team website", similarity: 0.36 } }),
    ],
    listed: 6, evidenced: 1, coverage: null, by_category: {}, data_note: null,
  },
} as unknown as Career;

const analysis = {
  evidence_rules: { task_evidence_min: 0.35, task_close_min: 0.5, skill_evidence_min: 0.4, statement_rule: "", strength: { strong: 0, moderate: 0 } },
  quality: { rewrites: [
    { original: "worked on the team website", suggestion: "Developed the team website [add a result]", why: ["Starts with an action."] },
    { original: "Helped at a bakery", suggestion: "Served customers", why: [] },
  ] },
} as unknown as Pick<Analysis, "quality" | "evidence_rules">;

describe("careerFixes", () => {
  const fx = careerFixes(career, analysis);

  it("groups every reason for the same resume line", () => {
    expect(fx.lines).toHaveLength(1);
    expect(fx.lines[0].reasons.map((r) => r.kind).sort()).toEqual(["skill", "task", "wording"]);
  });
  it("skips close task matches and rewrites unrelated to the career", () => {
    expect(fx.lines.some((l) => normLine(l.line).includes("fastapi"))).toBe(false);
    expect(fx.lines.some((l) => normLine(l.line).includes("bakery"))).toBe(false);
  });
  it("lists missing tools with in-demand ones first", () => {
    expect(fx.tools.map((t) => t.name)).toEqual(["AWS", "Jira"]);
  });
  it("lists unshown skills by importance and leaves out ones with a related line", () => {
    expect(fx.skills.map((t) => t.name)).toEqual(["Critical Thinking", "Writing"]);
  });
});

describe("careerFixes dedupe", () => {
  it("shows a skill listed in two categories once", () => {
    const c = { ...career, requirements: { ...career.requirements, items: [
      req({ name: "Mathematics", category: "knowledge", status: "not_confirmed", importance: 3.5 }),
      req({ name: "Mathematics", category: "essential_skills", status: "not_confirmed", importance: 3.0 }),
    ] } } as Career;
    expect(careerFixes(c, analysis).skills.map((k) => [k.name, k.importance])).toEqual([["Mathematics", 3.5]]);
  });
});
