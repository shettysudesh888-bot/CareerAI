import {
  BookOpenCheck, BriefcaseBusiness, CircleCheck, CircleDashed, CircleHelp, ClipboardCheck, GraduationCap, Lightbulb, ListChecks, MessagesSquare, RotateCcw,
  Sparkles, Wrench,
} from "lucide-react";
import { useState } from "react";
import { Bridge, Chip, Note, PageHead, Spinner, Stat, StatGrid, Summary } from "../components/ui";
import { ApiError } from "../lib/api";
import { compareJd, JD_MIN_WORDS, type JdMatch, type JdRequirement } from "../lib/jd";
import { useApp, workspaceSession } from "../lib/store";

const STATUS: Record<JdRequirement["status"], { label: string; tone: "ev" | "nc" | "nf" }> = {
  shown: { label: "Shown in resume", tone: "ev" },
  partly: { label: "Partly shown", tone: "nc" },
  related: { label: "Related wording", tone: "nc" },
  not_shown: { label: "Not shown", tone: "nf" },
};
const PRIORITY: Record<JdRequirement["priority"], string> = { required: "Required", preferred: "Nice to have", responsibility: "Responsibility", general: "Requirement" };
const EDU_LABEL: Record<JdMatch["education"]["status"], { label: string; tone: "ev" | "nc" | "nf" }> = {
  met: { label: "Requirement met", tone: "ev" },
  check: { label: "Check the subject", tone: "nc" },
  below: { label: "Below what's asked", tone: "nc" },
  not_shown: { label: "Not shown", tone: "nf" },
  not_stated: { label: "Not stated in the ad", tone: "nf" },
};
const YEARS_LABEL: Record<JdMatch["years"]["status"], { label: string; tone: "ev" | "nc" | "nf" }> = {
  met: { label: "Requirement met", tone: "ev" },
  below: { label: "Below what's asked", tone: "nc" },
  not_stated: { label: "Not stated", tone: "nf" },
};
const KIND: Record<string, string> = { story: "Your examples", technical: "Technical", gap: "Gaps", behavioural: "Behavioural", research: "Preparation" };

function words(t: string) {
  return t.trim() ? t.trim().split(/\s+/).length : 0;
}

export function JdMatchPage() {
  const sid = useApp(workspaceSession);
  const text = useApp((s) => s.jdText);
  const result = useApp((s) => s.jdResult);
  const setJd = useApp((s) => s.setJd);
  const handleError = useApp((s) => s.handleError);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const n = words(text);

  async function run() {
    if (!sid || n < JD_MIN_WORDS) return;
    setBusy(true);
    setError(null);
    try {
      const r = await compareJd(sid, text);
      setJd(text, r);
      requestAnimationFrame(() => document.getElementById("jd-results")?.scrollIntoView({ block: "start" }));
    } catch (e) {
      setError(e instanceof ApiError && e.code !== "network" && e.code !== "session_not_found" ? e.message : handleError(e));
    } finally {
      setBusy(false);
    }
  }

  const r = result;
  const gaps = r ? r.requirements.filter((x) => x.status !== "shown") : [];
  const shownReqs = r ? r.requirements.filter((x) => x.status === "shown") : [];

  return (
    <>
      <Summary
        kicker="Job description match"
        main={
          r ? (
            <>
              {r.counts.shown} of {r.counts.requirements} requirements shown
            </>
          ) : (
            <>Compare your resume with a real job ad</>
          )
        }
        meaning={
          r ? (
            <>
              {r.title ? <>For “{r.title}”. </> : null}
              {r.counts.tools ? `${r.counts.tools_shown} of ${r.counts.tools} tools named in the ad are in your resume. ` : ""}
              This counts evidence. It is not a hiring probability or an ATS score.
            </>
          ) : (
            <>Paste the full job description. CareerAI shows which requirements your resume already evidences, what's missing, and how to prepare.</>
          )
        }
        actions={
          r ? (
            <a className="btn primary" href="#jd-improve">
              See resume fixes
            </a>
          ) : undefined
        }
      />

      <div className="mt32">
        <PageHead
          title="Job description match"
          sub="Uses the same sentence model and O*NET tool names as your analysis. The ad is not saved: it is used for this comparison and then discarded."
        />
      </div>

      <section className="panel pad-l jd-input" aria-labelledby="jd-label">
        <label id="jd-label" htmlFor="jd-text" className="label">
          Job description
        </label>
        <textarea
          id="jd-text"
          className="textarea mt8"
          rows={12}
          value={text}
          onChange={(e) => setJd(e.target.value)}
          placeholder={"Paste the whole ad, including the responsibilities, requirements and qualifications sections."}
          maxLength={60000}
        />
        <div className="row spread mt12 gap12 wrap">
          <span className="small muted">
            {n.toLocaleString()} words{n > 0 && n < JD_MIN_WORDS ? ` · paste at least ${JD_MIN_WORDS}` : ""}
          </span>
          <div className="row gap8">
            {text && (
              <button type="button" className="btn ghost" onClick={() => setJd("", null)} disabled={busy}>
                <RotateCcw size={15} aria-hidden="true" /> Clear
              </button>
            )}
            <button type="button" className="btn primary" onClick={run} disabled={busy || n < JD_MIN_WORDS || !sid}>
              {busy ? <Spinner label="Comparing" /> : <ClipboardCheck size={16} aria-hidden="true" />} Compare with my resume
            </button>
          </div>
        </div>
        {error && (
          <div className="mt12">
            <Note tone="err">{error}</Note>
          </div>
        )}
      </section>

      {r && (
        <div id="jd-results" className="jd-results">
          {r.method === "shared_wording" && (
            <div className="mt16">
              <Note tone="warn">The sentence model wasn't available, so requirements were matched on shared words only. Results are rougher than usual.</Note>
            </div>
          )}
          <div className="mt24">
            <StatGrid label="Job description match at a glance">
              <Stat icon={<ListChecks />} tone="ev" label="Requirements shown" value={r.counts.shown} unit={`/ ${r.counts.requirements}`} meter={{ value: r.counts.shown, max: r.counts.requirements }} sub={`${r.counts.related + r.counts.partly} related or partly shown`} />
              <Stat icon={<Wrench />} tone="accent" label="Tools named" value={r.counts.tools_shown} unit={`/ ${r.counts.tools}`} meter={{ value: r.counts.tools_shown, max: r.counts.tools }} sub="Tools in the ad that your resume names" />
              <Stat icon={<GraduationCap />} tone="violet" label="Education" value={EDU_LABEL[r.education.status].label} text sub={r.education.required_level ? `Ad asks for: ${r.education.required_level}` : "No level stated"} />
              <Stat icon={<BriefcaseBusiness />} tone="sky" label="Experience" value={YEARS_LABEL[r.years.status].label} text sub={r.years.required_min != null ? `Ad asks for ${r.years.required_min}+ years` : "No years stated"} />
            </StatGrid>
          </div>

          <div className="jd-grid mt24">
            <section className="panel pad" aria-labelledby="jd-shown">
              <h2 id="jd-shown" className="jd-h">
                <CircleCheck className="ico ev" aria-hidden="true" /> Skills shown in your resume
              </h2>
              {r.tools.some((t) => t.status === "shown") && (
                <div className="row gap6 wrap mt12">
                  {r.tools
                    .filter((t) => t.status === "shown")
                    .map((t) => (
                      <span key={t.name} className="chip ev" title={t.resume_line ?? undefined}>
                        <span className="dot" aria-hidden="true" />
                        {t.label}
                      </span>
                    ))}
                </div>
              )}
              {shownReqs.length ? (
                <ul className="jd-list mt12">
                  {shownReqs.map((x) => (
                    <li key={x.text}>
                      <span className="jd-req">{x.text}</span>
                      <span className="xs muted">
                        {x.evidence?.type === "named" ? `Named in your resume: ${x.evidence.text}` : `Your line: “${x.evidence?.text}”`}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="small muted mt12">No requirement in this ad is clearly shown yet.</p>
              )}
            </section>

            <section className="panel pad" aria-labelledby="jd-gaps">
              <h2 id="jd-gaps" className="jd-h">
                <CircleDashed className="ico nc" aria-hidden="true" /> Missing or not confirmed
              </h2>
              {r.tools.some((t) => t.status === "not_shown") && (
                <div className="row gap6 wrap mt12">
                  <span className="xs muted">Tools not named:</span>
                  {r.tools
                    .filter((t) => t.status === "not_shown")
                    .map((t) => (
                      <span key={t.name} className="chip nf">
                        {t.label}
                      </span>
                    ))}
                </div>
              )}
              {gaps.length ? (
                <ul className="jd-list mt12">
                  {gaps.map((x) => (
                    <li key={x.text}>
                      <span className="row gap6 wrap">
                        <Chip tone={STATUS[x.status].tone} dot>
                          {STATUS[x.status].label}
                        </Chip>
                        <span className="tag xs">{PRIORITY[x.priority]}</span>
                      </span>
                      <span className="jd-req">{x.text}</span>
                      {x.evidence && x.status !== "not_shown" && (
                        <span className="xs muted">
                          {x.evidence.type === "named"
                            ? `Named: ${x.evidence.text}${x.evidence.missing?.length ? ` · not named: ${x.evidence.missing.join(", ")}` : ""}`
                            : `Closest line: “${x.evidence.text}”`}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="small muted mt12">Every requirement CareerAI found in the ad is shown in your resume.</p>
              )}
              <p className="xs faint mt12">“Not shown” means CareerAI couldn't find it in your resume. It doesn't mean you lack it.</p>
            </section>
          </div>

          <section className="mt24" aria-labelledby="jd-exp">
            <h2 id="jd-exp" className="jd-h">
              <BriefcaseBusiness className="ico" aria-hidden="true" /> Relevant experience
            </h2>
            <p className="small muted mt4">Your resume lines closest to what the ad describes. The number is sentence similarity (0 to 1), not a probability.</p>
            <div className="mt12">
              {r.experience.length ? (
                r.experience.map((e) => (
                  <Bridge key={e.resume_text + e.jd_text} m={{ resume_text: e.resume_text, onet_task: e.jd_text, similarity: e.similarity ?? 0, strength: e.strength }} rightLabel="Job description" />
                ))
              ) : (
                <Note tone="plain">No resume statement was similar enough to the ad's requirements. Describing what you did in full sentences helps.</Note>
              )}
            </div>
          </section>

          <div className="jd-grid mt24">
            <section className="panel pad" aria-labelledby="jd-edu">
              <h2 id="jd-edu" className="jd-h">
                <GraduationCap className="ico" aria-hidden="true" /> Education
              </h2>
              <div className="mt8">
                <Chip tone={EDU_LABEL[r.education.status].tone} dot>
                  {EDU_LABEL[r.education.status].label}
                </Chip>
              </div>
              <p className="small mt8">{r.education.note}</p>
              {r.education.jd_lines.length > 0 && (
                <dl className="jd-dl mt12">
                  <dt>The ad says</dt>
                  {r.education.jd_lines.map((l) => (
                    <dd key={l}>{l}</dd>
                  ))}
                  <dt>Your resume</dt>
                  {r.education.resume_lines.length ? r.education.resume_lines.map((l) => <dd key={l}>{l}</dd>) : <dd className="muted">No degree line found</dd>}
                </dl>
              )}
              <h3 className="jd-h3 mt16">Years of experience</h3>
              <div className="mt8">
                <Chip tone={YEARS_LABEL[r.years.status].tone} dot>
                  {YEARS_LABEL[r.years.status].label}
                </Chip>
              </div>
              <p className="small mt8">{r.years.note}</p>
            </section>

            <section className="panel pad" aria-labelledby="jd-str">
              <h2 id="jd-str" className="jd-h">
                <Sparkles className="ico violet" aria-hidden="true" /> Transferable strengths
              </h2>
              {r.strengths.length ? (
                <ul className="jd-list mt12">
                  {r.strengths.map((x) => (
                    <li key={x.name}>
                      <span className="row gap6">
                        {x.status === "shown" ? <CircleCheck size={15} className="ev" aria-hidden="true" /> : <CircleHelp size={15} className="faint" aria-hidden="true" />}
                        <b>{x.name}</b>
                      </span>
                      <span className="xs muted">{x.resume_text ? `Shown by: “${x.resume_text}”` : "Asked for in the ad; no resume statement shows it yet."}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="small muted mt12">The ad doesn't ask for general strengths such as communication or teamwork.</p>
              )}
            </section>
          </div>

          <section id="jd-improve" className="panel pad mt24" aria-labelledby="jd-imp">
            <h2 id="jd-imp" className="jd-h">
              <Lightbulb className="ico nc" aria-hidden="true" /> Prioritised resume improvements
            </h2>
            <p className="small muted mt4">Only add what is true. CareerAI never writes experience for you.</p>
            {r.improvements.length ? (
              <ol className="jd-steps mt12">
                {r.improvements.map((x, i) => (
                  <li key={i}>
                    <span className={`prio-dot ${x.priority}`} aria-label={`${x.priority} priority`}>
                      {x.priority === "high" ? "High" : x.priority === "medium" ? "Medium" : "Low"}
                    </span>
                    <div>
                      <div>{x.text}</div>
                      <div className="xs muted mt4">
                        {x.area} · {x.why}
                      </div>
                    </div>
                  </li>
                ))}
              </ol>
            ) : (
              <p className="small muted mt12">Nothing to fix for this ad. Keep your strongest matching lines near the top.</p>
            )}
          </section>

          <section className="panel pad mt24" aria-labelledby="jd-int">
            <h2 id="jd-int" className="jd-h">
              <MessagesSquare className="ico" aria-hidden="true" /> Interview preparation
            </h2>
            <ul className="jd-list mt12">
              {r.interview.map((x, i) => (
                <li key={i}>
                  <span className="tag xs">{KIND[x.kind] ?? x.kind}</span>
                  <span>{x.text}</span>
                </li>
              ))}
            </ul>
          </section>

          <p className="xs faint mt16 row gap6">
            <BookOpenCheck size={13} aria-hidden="true" /> {r.notice} Matches use the analysis thresholds: close at {r.thresholds.close.toFixed(2)}, related at{" "}
            {r.thresholds.related.toFixed(2)}.{r.dropped_statements ? ` ${r.dropped_statements} further lines of the ad were not compared.` : ""}
          </p>
        </div>
      )}
    </>
  );
}
