import { ChevronRight, CircleCheck, ExternalLink, Gauge, GitCompareArrows, GraduationCap, Info, Route, Target, TrendingUp, TriangleAlert } from "lucide-react";
import { Bar, Bridge, Chip, Note, PageHead, Stat, StatGrid, StrengthChip, Summary } from "../components/ui";
import { fmtInt, isTarget, relatedCount, sd, shortTitle, STRENGTH, zoneName } from "../lib/format";
import { activeRoadmap, useApp, useSelectedCareer } from "../lib/store";
import type { Career } from "../lib/types";

const MQ: Record<string, { label: string; tone: "ev" | "ac" | "nc" | "nf" }> = {
  strong: { label: "Strong alignment overall", tone: "ev" },
  moderate: { label: "Moderate alignment overall", tone: "ac" },
  close: { label: "Close call between the top matches", tone: "nc" },
  weak: { label: "Exploratory results", tone: "nf" },
};

function JobZone({ c }: { c: Career }) {
  const jz = c.job_zone;
  if (!jz) return <p className="small muted">O*NET has no preparation level (Job Zone) for this occupation.</p>;
  return (
    <div>
      <h3>Preparation: Job Zone {jz.zone} of 5</h3>
      <div className="jz" aria-hidden="true">
        {[1, 2, 3, 4, 5].map((i) => (
          <i key={i} className={i <= jz.zone ? "on" : ""} />
        ))}
      </div>
      <dl className="kv">
        {jz.name && (
          <>
            <dt>Level</dt>
            <dd>{zoneName(jz.name)}</dd>
          </>
        )}
        {jz.education && (
          <>
            <dt>Education</dt>
            <dd>{jz.education}</dd>
          </>
        )}
        {jz.experience && (
          <>
            <dt>Experience</dt>
            <dd>{jz.experience}</dd>
          </>
        )}
        {jz.training && (
          <>
            <dt>Training</dt>
            <dd>{jz.training}</dd>
          </>
        )}
      </dl>
    </div>
  );
}

export function Overview() {
  const a = useApp((s) => s.analysis)!;
  const roadmaps = useApp((s) => s.roadmaps);
  const select = useApp((s) => s.select);
  const go = useApp((s) => s.go);
  const c = useSelectedCareer()!;
  const top = a.careers[0];
  const n = a.catalog.occupations || a.catalog.counts?.occupations || 1016;
  const mq = MQ[a.match_quality.level] ?? MQ.moderate;
  const rm = activeRoadmap(c, roadmaps);
  const notConfirmed = c.requirements.items.filter((r) => r.status === "not_confirmed").length;
  const notFound = c.requirements.items.filter((r) => r.status === "not_found").length;
  const interest = a.preferences?.use_interests_for_ranking;

  return (
    <>
      <Summary
        kicker="Your strongest match"
        main={
          <>
            {shortTitle(top.title)} · {STRENGTH[top.strength]?.label ?? "Match"}
          </>
        }
        meaning={
          <>
            Your resume's wording is closest to this occupation out of {fmtInt(n)}. It shows {top.requirements.evidenced} of {top.requirements.listed} requirements O*NET lists for it
            {relatedCount(top) > 0 ? `, and ${relatedCount(top)} more are close to your wording` : ""}.
          </>
        }
        actions={
          <>
            <button type="button" className="btn" onClick={() => (select(top.code), go("skills"))}>
              See the evidence
            </button>
            <button type="button" className="btn primary" onClick={() => (select(top.code), go("roadmap"))}>
              <Route size={16} aria-hidden="true" /> Open roadmap
            </button>
          </>
        }
      />

      <StatGrid label="Selected career at a glance" caption={<>At a glance · {shortTitle(c.title)}</>}>
        <Stat
          icon={<Gauge />}
          tone={STRENGTH[c.strength]?.tone === "ev" ? "ev" : STRENGTH[c.strength]?.tone === "ac" ? "accent" : "nf"}
          label="Match strength"
          value={STRENGTH[c.strength]?.short ?? "Target"}
          text
          sub={c.semantic_similarity != null ? <>Text similarity {c.semantic_similarity.toFixed(2)} (0 to 1)</> : "Similarity of wording, not a hiring chance"}
        />
        <Stat
          icon={<TrendingUp />}
          tone="accent"
          label="Score vs. average occupation"
          value={isTarget(c) ? "–" : `${c.primary_score >= 0 ? "+" : "−"}${Math.abs(c.primary_score).toFixed(2)}`}
          unit={isTarget(c) ? undefined : "SD"}
          sub={isTarget(c) ? "Target careers are not ranked" : "Standard deviations above the catalog average"}
        />
        <Stat
          icon={<CircleCheck />}
          tone="ev"
          label="Requirements shown"
          value={c.requirements.evidenced}
          unit={`/ ${c.requirements.listed}`}
          meter={{ value: c.requirements.evidenced, max: c.requirements.listed }}
          sub={relatedCount(c) > 0 ? `${relatedCount(c)} more close to your wording` : "Named or described in your resume"}
        />
        <Stat icon={<GitCompareArrows />} tone="violet" label="Sentence matches" value={c.evidence.task_matches.length} sub="Resume sentences close to an O*NET task" />
        <Stat
          icon={<GraduationCap />}
          tone="sky"
          label="Preparation"
          value={c.job_zone ? c.job_zone.zone : "–"}
          unit={c.job_zone ? "/ 5" : undefined}
          sub={c.job_zone ? zoneName(c.job_zone.name) : "No Job Zone in O*NET"}
        />
      </StatGrid>

      <div className="mt32">
        <PageHead
          title="Your strongest occupational matches"
          sub={`Ranked across all ${fmtInt(n)} O*NET occupations by how closely your resume's wording matches each occupation's description, tasks and tools.`}
          right={
            <div className="row gap12 wrap">
              {interest && <Chip tone="ac">Interest-adjusted ranking</Chip>}
              <Chip tone={mq.tone} dot>
                {mq.label}
              </Chip>
              <span className="xs muted">Analysed in {(a.timing_ms / 1000).toFixed(2)} s</span>
            </div>
          }
        />
      </div>

      {(a.match_quality.level === "weak" || a.match_quality.level === "close") && (
        <div className="mb16" style={{ marginBottom: 16 }}>
          <Note tone={a.match_quality.level === "weak" ? "warn" : "info"}>{a.match_quality.message}</Note>
        </div>
      )}

      <div className="table-wrap rank-table">
        <table>
          <thead>
            <tr>
              <th scope="col">Rank</th>
              <th scope="col">Occupation</th>
              <th scope="col">Match strength</th>
              <th scope="col">Requirements shown in resume</th>
              <th scope="col">Preparation</th>
              <th scope="col">
                <span className="sr-only">Open</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {a.careers.map((k) => (
              <tr key={k.code} className={`clickable${k.code === c.code ? " sel" : ""}`} onClick={() => select(k.code)}>
                <td className="rank-num"><span>{k.rank}</span></td>
                <td>
                  <button type="button" className="b" style={{ fontSize: 16, textAlign: "left" }} onClick={() => select(k.code)}>
                    {k.title}
                  </button>{" "}
                  <span className="code small">{k.code}</span>
                  {k.sample_job_titles.length > 0 && <div className="small muted clamp2">Also titled: {k.sample_job_titles.slice(0, 3).join(", ")}</div>}
                </td>
                <td>
                  <StrengthChip strength={k.strength} />
                  <div className="xs muted mt4">
                    <b className="num" style={{ color: "var(--ink2)" }}>
                      {sd(k.primary_score)}
                    </b>{" "}
                    above the average occupation
                  </div>
                </td>
                <td style={{ minWidth: 170 }}>
                  <div>
                    <b>{k.requirements.evidenced}</b> <span className="muted small">of {k.requirements.listed}</span>
                    {relatedCount(k) > 0 && <span className="xs muted"> · {relatedCount(k)} related</span>}
                  </div>
                  <div className="mt4" style={{ width: 150 }}>
                    <Bar tone="ev" value={k.requirements.evidenced} max={k.requirements.listed || 1} label={`${k.requirements.evidenced} of ${k.requirements.listed} requirements shown`} />
                  </div>
                </td>
                <td>
                  {k.job_zone ? (
                    <>
                      <div className="small b">Job Zone {k.job_zone.zone}</div>
                      <div className="xs muted">{zoneName(k.job_zone.name)}</div>
                    </>
                  ) : (
                    <span className="small muted">Not rated</span>
                  )}
                </td>
                <td>
                  <ChevronRight className="ico" aria-hidden="true" style={{ color: "var(--faint)" }} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="rank-cards">
        {a.careers.map((k) => (
          <button key={k.code} type="button" className="rank-card" aria-pressed={k.code === c.code} onClick={() => select(k.code)}>
            <div className="row gap8">
              <span className="rank-num" style={{ width: "auto" }}>
                <span>{k.rank}</span>
              </span>
              <b>{k.title}</b>
            </div>
            <div className="row gap8 wrap mt8">
              <StrengthChip strength={k.strength} />
              <span className="xs muted">{sd(k.primary_score)} above average</span>
            </div>
            <div className="row gap8 mt8 small">
              <span>
                <b>{k.requirements.evidenced}</b> of {k.requirements.listed} requirements shown
                {relatedCount(k) > 0 && ` · ${relatedCount(k)} related`}
              </span>
              {k.job_zone && <span className="muted">· Job Zone {k.job_zone.zone}</span>}
            </div>
          </button>
        ))}
      </div>

      <p className="xs muted mt12 row gap6 wrap">
        <Info size={14} aria-hidden="true" /> Scores compare text with official occupation definitions. They are not hiring probabilities, ATS scores or judgements of your ability.
        <button type="button" className="link" onClick={() => go("methodology")}>
          How scoring works
        </button>
      </p>

      <div className="ov-grid">
        <section aria-labelledby="sel-title">
          <div className="row spread gap12 wrap" style={{ alignItems: "baseline" }}>
            <div className="row gap12 wrap" style={{ alignItems: "baseline" }}>
              <h2 id="sel-title">{c.title}</h2>
              <span className="code">{isTarget(c) ? (c.match_type === "custom_ai" ? "Emerging / custom role" : c.code) : c.code}</span>
            </div>
            {c.onet_url && (
              <a className="link small" href={c.onet_url} target="_blank" rel="noopener noreferrer">
                View on O*NET OnLine <ExternalLink size={14} aria-hidden="true" />
              </a>
            )}
          </div>
          <p className="mt8" style={{ maxWidth: 820 }}>
            {c.description}
          </p>
          {c.requirements.data_note && (
            <div className="mt12">
              <Note tone="warn" icon={<TriangleAlert className="ico" aria-hidden="true" />}>
                <b>Limited O*NET data.</b> {c.requirements.data_note}
              </Note>
            </div>
          )}

          <div className="sec-title mt24">
            <h3>Why it matched</h3>
            {c.evidence.task_matches.length > 2 && (
              <button type="button" className="link small" onClick={() => go("skills")}>
                See all {c.evidence.task_matches.length} sentence matches
              </button>
            )}
          </div>
          {c.evidence.task_matches.length ? (
            c.evidence.task_matches.slice(0, 2).map((m) => <Bridge key={m.resume_text + m.onet_task} m={m} />)
          ) : (
            <Note tone="plain">
              No resume statement was similar enough (0.35 or higher) to one of this occupation's O*NET tasks. Describing what you did in full sentences helps CareerAI find evidence.
            </Note>
          )}
          {c.evidence.shared_terms.length > 0 && (
            <div className="row gap8 wrap mt16">
              <span className="small muted">Shared terms</span>
              {c.evidence.shared_terms.slice(0, 8).map((t) => (
                <span key={t} className="tag">
                  {t}
                </span>
              ))}
            </div>
          )}
        </section>

        <aside className="col gap24" aria-label="Occupation facts and next steps">
          <JobZone c={c} />
          {c.top_tasks.length > 0 && (
            <div>
              <hr className="hr" />
              <h3 className="mt16">Top tasks in this occupation</h3>
              <ul className="bullets mt8">
                {c.top_tasks.slice(0, 3).map((t) => (
                  <li key={t}>{t}</li>
                ))}
              </ul>
            </div>
          )}
          <div>
            <hr className="hr" />
            <h3 className="mt16">Next steps</h3>
            <ul className="next-steps mt8">
              {notConfirmed + notFound > 0 && (
                <li>
                  <TriangleAlert className="ico" aria-hidden="true" style={{ color: "var(--nc)" }} />
                  <span>
                    {notConfirmed + notFound} requirement{notConfirmed + notFound === 1 ? "" : "s"} not yet shown in your wording
                  </span>
                  <button type="button" className="link small" onClick={() => go("skills")}>
                    Review
                  </button>
                </li>
              )}
              <li>
                <Route className="ico" aria-hidden="true" />
                <span>
                  {rm.phase_count}-phase roadmap, {rm.estimated_duration.replace(" (estimate)", "")}
                </span>
                <button type="button" className="link small" onClick={() => go("roadmap")}>
                  Open
                </button>
              </li>
              <li>
                <Target className="ico" aria-hidden="true" />
                <span>Have a different role in mind?</span>
                <button type="button" className="link small" onClick={() => go("target")}>
                  Explore
                </button>
              </li>
            </ul>
          </div>
        </aside>
      </div>
    </>
  );
}
