import * as Tabs from "@radix-ui/react-tabs";
import { CircleCheck, CircleHelp, Flame, Info, MessageCircle, Pencil, Route, SearchX, X } from "lucide-react";
import { useMemo, useState } from "react";
import { Bar, Bridge, Note, PageHead, Stat, StatGrid, StatusChip, Summary } from "../components/ui";
import { CATEGORY, CATEGORY_PLURAL, cos, STATUS } from "../lib/format";
import { activeRoadmap, useApp, useSelectedCareer } from "../lib/store";
import type { Requirement } from "../lib/types";

type Cat = "all" | Requirement["category"];
type St = "all" | Requirement["status"];
const CATS: Requirement["category"][] = ["software", "essential_skills", "knowledge", "transferable_skills"];

function evidenceText(r: Requirement) {
  if (!r.evidence) return null;
  const t = r.evidence.text ? `“${r.evidence.text.length > 90 ? r.evidence.text.slice(0, 88) + "…" : r.evidence.text}”` : "in your resume";
  if (r.evidence.type === "related")
    return (
      <>
        Related wording only: {t} · <span className="num">{cos(r.evidence.similarity)}</span>
      </>
    );
  return r.evidence.type === "named" ? (
    <>Named: {t}</>
  ) : (
    <>
      Similar sentence: {t} · <span className="num">{cos(r.evidence.similarity)}</span>
    </>
  );
}

export function Skills() {
  const c = useSelectedCareer()!;
  const a = useApp((s) => s.analysis)!;
  const roadmaps = useApp((s) => s.roadmaps);
  const go = useApp((s) => s.go);
  const openAssistant = useApp((s) => s.openAssistant);
  const [cat, setCat] = useState<Cat>("all");
  const [st, setSt] = useState<St>("all");
  const [sel, setSel] = useState<string | null>(null);
  const items = c.requirements.items;
  const rules = a.evidence_rules;

  const rows = useMemo(() => items.filter((r) => (cat === "all" || r.category === cat) && (st === "all" || r.status === st)), [items, cat, st]);
  const selected = items.find((r) => r.name + r.category === sel) ?? null;
  const count = (f: (r: Requirement) => boolean) => items.filter(f).length;
  const nc = count((r) => r.status === "not_confirmed");
  const rel = count((r) => r.status === "not_confirmed" && r.evidence?.type === "related");
  const nf = count((r) => r.status === "not_found");
  const rm = activeRoadmap(c, roadmaps);
  const hot = items.filter((r) => r.hot);
  const hotShown = hot.filter((r) => r.status === "evidenced").length;
  const phaseOf = (r: Requirement) =>
    rm.phases.find((p) => p.topics.some((t) => t.title === r.name) || p.tools.includes(r.name))?.phase_number ?? null;

  return (
    <>
      <Summary
        kicker={`Skills & evidence · ${c.title}`}
        main={
          <>
            {c.requirements.evidenced} of {c.requirements.listed} requirements shown in your resume
          </>
        }
        meaning={
          <>
            {nf > 0 && <>{nf} tool{nf === 1 ? " isn't" : "s aren't"} named. </>}
            {nc > 0 && <>{nc} abstract skill{nc === 1 ? "" : "s"} couldn't be confirmed from your wording{rel > 0 ? `; ${rel} of them are close to a sentence you wrote` : ""}. </>}
            Neither means you lack them.
          </>
        }
        actions={
          <>
            <button type="button" className="btn" onClick={() => go("review")}>
              <Pencil size={15} aria-hidden="true" /> Improve wording
            </button>
            <button type="button" className="btn primary" onClick={() => go("roadmap")}>
              <Route size={15} aria-hidden="true" /> Plan the gaps
            </button>
          </>
        }
      />

      <StatGrid label="Requirement status">
        <Stat icon={<CircleCheck />} tone="ev" label="Shown in resume" value={c.requirements.evidenced} unit={`/ ${c.requirements.listed}`} meter={{ value: c.requirements.evidenced, max: c.requirements.listed }} sub="Named or described in your wording" />
        <Stat icon={<CircleHelp />} tone="nc" label="Not confirmed" value={nc} sub={rel > 0 ? `${rel} close to a sentence you wrote` : "Abstract skills your wording doesn't confirm yet"} />
        <Stat icon={<SearchX />} tone="nf" label="Not found in resume" value={nf} sub="Not named; does not imply you cannot use it" />
        <Stat icon={<Flame />} tone="violet" label="Hot technologies shown" value={hotShown} unit={`/ ${hot.length}`} sub="O*NET Hot Technology flags" />
      </StatGrid>

      <div className="mt32">
        <PageHead
          crumb={
            <>
              {c.title} <span className="code">{c.code}</span>
            </>
          }
          title="Skills & evidence"
          sub="Each requirement O*NET lists for this occupation, and whether your resume shows it. Select a row to see the exact evidence."
          right={
            <div className="cat-stats">
              {CATS.filter((k) => c.requirements.by_category[k]).map((k) => {
                const b = c.requirements.by_category[k];
                return (
                  <div key={k} className="cat-stat">
                    <div className="k">{CATEGORY_PLURAL[k]}</div>
                    <div className="v">
                      {b.evidenced}/{b.listed}
                      <Bar tone="ev" value={b.evidenced} max={b.listed || 1} label={`${CATEGORY_PLURAL[k]}: ${b.evidenced} of ${b.listed} shown`} />
                    </div>
                  </div>
                );
              })}
            </div>
          }
        />
      </div>

      <Tabs.Root defaultValue="req">
        <Tabs.List className="tabs-list" aria-label="Evidence views">
          <Tabs.Trigger value="req">Requirements</Tabs.Trigger>
          <Tabs.Trigger value="sent">Sentence evidence ({c.evidence.task_matches.length})</Tabs.Trigger>
          <Tabs.Trigger value="found">Skills found in your resume ({a.resume_skills.length})</Tabs.Trigger>
        </Tabs.List>

        <Tabs.Content value="req">
          {items.length === 0 ? (
            <Note tone="warn">{c.requirements.data_note ?? "O*NET lists no software, skill or knowledge requirements for this occupation."}</Note>
          ) : (
            <div className="skills-layout">
              <div>
                <div className="filters">
                  <div className="seg" role="group" aria-label="Filter by category">
                    <button type="button" aria-pressed={cat === "all"} onClick={() => setCat("all")}>
                      All <span className="n">{items.length}</span>
                    </button>
                    {CATS.filter((k) => count((r) => r.category === k)).map((k) => (
                      <button key={k} type="button" aria-pressed={cat === k} onClick={() => setCat(k)}>
                        {CATEGORY_PLURAL[k]} <span className="n">{count((r) => r.category === k)}</span>
                      </button>
                    ))}
                  </div>
                  <div className="seg" role="group" aria-label="Filter by status">
                    <button type="button" aria-pressed={st === "all"} onClick={() => setSt("all")}>
                      All
                    </button>
                    {(["evidenced", "not_confirmed", "not_found"] as const).map((k) => (
                      <button key={k} type="button" aria-pressed={st === k} onClick={() => setSt(k)}>
                        {STATUS[k].label} <span className="n">{count((r) => r.status === k)}</span>
                      </button>
                    ))}
                  </div>
                </div>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th scope="col">Requirement</th>
                        <th scope="col" className="hide-m">
                          Category
                        </th>
                        <th scope="col" className="hide-m">
                          O*NET importance
                        </th>
                        <th scope="col">Status</th>
                        <th scope="col" className="hide-m">
                          Evidence
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((r) => {
                        const key = r.name + r.category;
                        return (
                          <tr key={key} className={`clickable${sel === key ? " sel" : ""}`} onClick={() => setSel(key)}>
                            <td>
                              <button type="button" className="b" style={{ textAlign: "left" }} onClick={() => setSel(key)} aria-label={`${r.name}: show details`}>
                                {r.name}
                              </button>
                              {(r.hot || r.in_demand) && (
                                <div className="row gap4 mt4 wrap">
                                  {r.hot && <span className="flag">Hot technology</span>}
                                  {r.in_demand && <span className="flag d">In demand</span>}
                                </div>
                              )}
                            </td>
                            <td className="hide-m small muted">{CATEGORY[r.category]}</td>
                            <td className="hide-m">
                              {r.importance != null ? (
                                <span className="imp">
                                  <Bar value={r.importance} max={5} label={`Importance ${r.importance} of 5`} /> {r.importance.toFixed(1)}
                                </span>
                              ) : (
                                <span className="small faint" title="O*NET does not rate importance for software">Not rated</span>
                              )}
                            </td>
                            <td style={{ whiteSpace: "nowrap" }}>
                              <StatusChip status={r.status} />
                            </td>
                            <td className="hide-m small muted" style={{ minWidth: 160, maxWidth: 320 }}>
                              <span className="clamp2">{evidenceText(r)}</span>
                            </td>
                          </tr>
                        );
                      })}
                      {rows.length === 0 && (
                        <tr>
                          <td colSpan={5} className="muted small">
                            No requirements match these filters.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
                <p className="xs muted mt12 row gap6">
                  <Info size={14} aria-hidden="true" /> “Not found” means the resume doesn't name the tool. “Not confirmed” means an abstract skill couldn't be verified from your wording. Neither means you lack it.
                </p>
              </div>

              <aside className="detail" aria-live="polite" aria-label="Requirement details">
                {selected ? (
                  <div>
                    <div className="row spread">
                      <span className="xs muted">
                        {CATEGORY[selected.category]}
                        {selected.importance != null ? ` · O*NET importance ${selected.importance.toFixed(2)} of 5` : ""}
                      </span>
                      <button type="button" className="icon-btn" aria-label="Close details" onClick={() => setSel(null)}>
                        <X className="ico" />
                      </button>
                    </div>
                    <h2 className="mt4">{selected.name}</h2>
                    {selected.description && <p className="small mt8">{selected.description}</p>}
                    <div className="mt12">
                      <StatusChip status={selected.status} />
                    </div>
                    <p className="small mt12">
                      {selected.status === "evidenced" && selected.evidence?.type === "named" && <>Your resume names this: “{selected.evidence.text}”.</>}
                      {selected.status === "evidenced" && selected.evidence?.type === "semantic" && (
                        <>
                          This sentence in your resume is similar to the O*NET definition ({cos(selected.evidence.similarity)}, threshold {cos(rules?.skill_evidence_min ?? 0.4)}): “{selected.evidence.text}”.
                        </>
                      )}
                      {selected.status === "not_found" && <>Your resume doesn't name this tool. That doesn't mean you can't use it.</>}
                      {selected.status === "not_confirmed" && selected.evidence?.type === "related" && (
                        <>
                          The closest sentence in your resume is related ({cos(selected.evidence.similarity)}) but below the {cos(rules?.skill_evidence_min ?? 0.4)} needed to confirm it: “{selected.evidence.text}”. Making the skill explicit in that line would help.
                        </>
                      )}
                      {selected.status === "not_confirmed" && selected.evidence?.type !== "related" && (
                        <>No statement in your resume was similar enough ({cos(rules?.skill_evidence_min ?? 0.4)} or higher) to confirm this. That says something about your wording, not your ability.</>
                      )}
                    </p>
                    {selected.status !== "evidenced" && (
                      <>
                        <h4 className="mt16">Ways to act on this</h4>
                        <ul className="next-steps mt4">
                          <li>
                            <Pencil className="ico" aria-hidden="true" />
                            <span>
                              {selected.category === "software"
                                ? `If you have used ${selected.name}, name it in the role or project where you used it.`
                                : `Describe a concrete situation where you used ${selected.name.toLowerCase()}, and what came of it.`}
                            </span>
                            <span />
                          </li>
                          {phaseOf(selected) && (
                            <li>
                              <Route className="ico" aria-hidden="true" />
                              <span>Covered in roadmap phase {phaseOf(selected)}</span>
                              <button type="button" className="link small" onClick={() => go("roadmap")}>
                                Open
                              </button>
                            </li>
                          )}
                          <li>
                            <MessageCircle className="ico" aria-hidden="true" />
                            <span>Ask the assistant for examples</span>
                            <button type="button" className="link small" onClick={() => openAssistant(`How can I show ${selected.name} in my resume?`)}>
                              Ask
                            </button>
                          </li>
                        </ul>
                      </>
                    )}
                  </div>
                ) : (
                  <div className="small muted">
                    <h3 style={{ color: "var(--ink)" }}>Select a requirement</h3>
                    <p className="mt8">Choose any row to see its O*NET definition, the exact evidence from your resume, and what you can do about a gap.</p>
                  </div>
                )}
              </aside>
            </div>
          )}
        </Tabs.Content>

        <Tabs.Content value="sent">
          <p className="muted" style={{ maxWidth: 820 }}>
            Statements from your resume paired with the most similar O*NET task for {c.title}. Only statements that describe an activity count. Pairs at
            {" "}{cos(rules?.task_close_min ?? 0.5)} or higher are close matches; from {cos(rules?.task_evidence_min ?? 0.35)} they are shown as related wording. Headings, degree lines, skill lists and summary or objective lines are never used as evidence.
          </p>
          <div className="mt16" style={{ maxWidth: 1100 }}>
            {c.evidence.task_matches.length ? (
              c.evidence.task_matches.map((m) => <Bridge key={m.resume_text + m.onet_task} m={m} />)
            ) : (
              <Note tone="plain">No statement reached the threshold for this occupation. Writing what you did as full sentences (action, tool, result) gives CareerAI more to match.</Note>
            )}
          </div>
        </Tabs.Content>

        <Tabs.Content value="found">
          <p className="muted">Skills and tools CareerAI recognised in your resume. O*NET matches use official software names; listed items come from your skills section.</p>
          <div className="table-wrap mt16">
            <table>
              <thead>
                <tr>
                  <th scope="col">Skill or tool</th>
                  <th scope="col">How it was found</th>
                  <th scope="col" className="hide-m">
                    Where
                  </th>
                </tr>
              </thead>
              <tbody>
                {a.resume_skills.map((r) => (
                  <tr key={r.name + r.source}>
                    <td className="b">{r.name}</td>
                    <td className="small">
                      {r.source}
                      {r.in_context && <span className="chip ev" style={{ marginLeft: 8 }}>Used in a statement</span>}
                    </td>
                    <td className="hide-m small muted" style={{ maxWidth: 480 }}>
                      {r.evidence}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Tabs.Content>
      </Tabs.Root>
    </>
  );
}
