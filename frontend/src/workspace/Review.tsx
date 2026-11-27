import { Award, Check, Copy, Lightbulb, PenLine, Sparkles, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { Note, PageHead, Stat, StatGrid, Summary, WithPlaceholders } from "../components/ui";
import { useApp } from "../lib/store";
import { ResumeFixes } from "./ResumeFixes";

export function Review() {
  const a = useApp((s) => s.analysis)!;
  const notify = useApp((s) => s.notify);
  const q = a.quality;
  const lowest = [...q.dimensions].sort((x, y) => x.score / x.max - y.score / y.max)[0];
  const best = [...q.dimensions].sort((x, y) => y.score / y.max - x.score / x.max)[0];
  const [dimKey, setDimKey] = useState(lowest?.key ?? q.dimensions[0]?.key);
  const dim = q.dimensions.find((d) => d.key === dimKey) ?? q.dimensions[0];
  const [copied, setCopied] = useState<number | null>(null);

  async function copy(text: string, i: number) {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(i);
      notify("Suggestion copied. Fill in the bracketed placeholders before using it.");
      setTimeout(() => setCopied(null), 2000);
    } catch {
      notify("Copy isn't available in this browser. Select the text instead.");
    }
  }

  return (
    <>
      <Summary
        kicker="Resume review"
        main={
          <>
            {q.score}/100 · {q.label}
          </>
        }
        meaning={
          lowest ? (
            <>
              Biggest opportunity: <b>{lowest.name}</b> ({lowest.score}/{lowest.max}). {lowest.suggestions[0] ?? ""}
            </>
          ) : null
        }
        actions={
          <>
            <a className="btn primary" href="#career-fixes">
              Fixes for each career
            </a>
            <button type="button" className="btn" onClick={() => useApp.getState().startEdit()}>
              <PenLine size={15} aria-hidden="true" /> Edit resume &amp; analyse again
            </button>
            {q.rewrites.length > 0 && (
              <a className="btn" href="#rewrites">
                See {q.rewrites.length} wording suggestion{q.rewrites.length === 1 ? "" : "s"}
              </a>
            )}
          </>
        }
      />

      <div className="mt32">
        <PageHead title="Resume review" sub="Five transparent checks on how clearly your resume shows your experience. This is CareerAI's own heuristic, not an applicant tracking system (ATS) rating." />
      </div>

      <StatGrid label="Resume review at a glance">
        <Stat icon={<Award />} tone="accent" label="Overall score" value={q.score} unit={`/ ${q.max}`} meter={{ value: q.score, max: q.max }} sub="Internal heuristic score; not an official ATS rating." />
        {best && <Stat icon={<Sparkles />} tone="ev" label="Strongest area" value={best.name} text sub={`${best.score} of ${best.max}`} />}
        {lowest && <Stat icon={<TriangleAlert />} tone="nc" label="Biggest opportunity" value={lowest.name} text sub={`${lowest.score} of ${lowest.max}`} />}
        <Stat icon={<PenLine />} tone="violet" label="Wording suggestions" value={q.rewrites.length} sub="Before and after rewrites below" />
      </StatGrid>

      <div className="mt24">
        <div className="dim-grid" role="group" aria-label="Quality dimensions">
          {q.dimensions.map((d) => (
            <button key={d.key} type="button" className="dim" aria-pressed={d.key === dim.key} onClick={() => setDimKey(d.key)}>
              <div className="small muted">{d.name}</div>
              <div className="v">
                {d.score}
                <small>/{d.max}</small>
              </div>
              <div className="bar mt8" aria-hidden="true">
                <i style={{ width: `${(d.score / d.max) * 100}%` }} />
              </div>
            </button>
          ))}
        </div>
      </div>

      <div className="two mt24">
        <section className="panel pad" aria-labelledby="dim-title">
          <h3 id="dim-title">{dim.name}</h3>
          <h4 className="mt12 small muted">What CareerAI found</h4>
          <ul className="bullets">
            {dim.findings.map((f) => (
              <li key={f}>{f}</li>
            ))}
          </ul>
          {dim.suggestions.length > 0 ? (
            <>
              <h4 className="mt16 small muted">How to improve</h4>
              <ul className="bullets">
                {dim.suggestions.map((f) => (
                  <li key={f}>{f}</li>
                ))}
              </ul>
            </>
          ) : (
            <p className="small mt16" style={{ color: "var(--ev)" }}>
              <Check size={14} aria-hidden="true" style={{ display: "inline", verticalAlign: "-2px" }} /> Nothing to improve here.
            </p>
          )}
        </section>
        <section className="panel pad" aria-labelledby="imp-title">
          <h3 id="imp-title">Key improvements</h3>
          <ul className="next-steps mt8">
            {a.improvements.map((i) => (
              <li key={i.text}>
                <Lightbulb className="ico" aria-hidden="true" />
                <span>
                  {i.text}
                  <span className="xs faint" style={{ display: "block" }}>
                    {i.area} · {i.basis}
                  </span>
                </span>
                <span />
              </li>
            ))}
          </ul>
        </section>
      </div>

      <ResumeFixes />

      <section id="rewrites" className="sec" aria-labelledby="rw-title">
        <div className="sec-title">
          <h2 id="rw-title">Wording suggestions</h2>
          <span className="small muted">Your own sentences, restructured. Bracketed parts are placeholders for facts only you know.</span>
        </div>
        {q.rewrites.length === 0 ? (
          <Note tone="ok">Your statements already start with clear actions and include results where it matters. No rewrites suggested.</Note>
        ) : (
          q.rewrites.map((r, i) => (
            <div key={r.original} className="rw">
              <div className="before">
                <span className="xs b muted" style={{ display: "block", marginBottom: 4 }}>
                  Before
                </span>
                {r.original}
              </div>
              <div className="after">
                <span className="xs b" style={{ display: "block", marginBottom: 4, color: "var(--accent)" }}>
                  Suggested
                </span>
                <WithPlaceholders text={r.suggestion} />
              </div>
              <div className="why">
                <span>{r.why.join(" ")}</span>
                <button type="button" className="btn sm" onClick={() => copy(r.suggestion, i)} aria-label={`Copy suggestion ${i + 1}`}>
                  {copied === i ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />}
                  {copied === i ? "Copied" : "Copy suggestion"}
                </button>
              </div>
            </div>
          ))
        )}
        <p className="xs faint mt12">{q.disclaimer} Suggestions never add numbers, employers or results that are not in your resume.</p>
      </section>
    </>
  );
}
