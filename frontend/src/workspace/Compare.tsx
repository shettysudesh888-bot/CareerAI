import { Route } from "lucide-react";
import type { ReactNode } from "react";
import { Bar, Note, PageHead, StrengthChip, Summary } from "../components/ui";
import { cos, isTarget, relatedCount, sd, shortTitle, zoneName } from "../lib/format";
import { allCareers, useApp } from "../lib/store";
import type { Career } from "../lib/types";

interface Col {
  code: string;
  title: string;
  target: boolean;
  strength: string;
  primary: number | null;
  similarity: number | null;
  listed: number;
  evidenced: number;
  related: number;
  softwareGaps: string[];
  zone: number | null;
  zoneName: string | null;
  tasks: number;
}

function toCol(c: Career): Col {
  const sw = c.requirements.items.filter((r) => r.category === "software" && r.status !== "evidenced").map((r) => r.name);
  return {
    code: c.code,
    title: c.title,
    target: isTarget(c),
    strength: c.strength,
    primary: isTarget(c) ? null : c.primary_score,
    similarity: c.semantic_similarity,
    listed: c.requirements.listed,
    evidenced: c.requirements.evidenced,
    related: relatedCount(c),
    softwareGaps: sw,
    zone: c.job_zone?.zone ?? null,
    zoneName: zoneName(c.job_zone?.name),
    tasks: c.evidence.task_matches.length,
  };
}

const ROWS: { label: string; hint?: string; cell: (c: Col) => ReactNode }[] = [
  { label: "Match strength", cell: (c) => <StrengthChip strength={c.strength} /> },
  {
    label: "Score vs. average occupation",
    hint: "Standard deviations above the average of all occupations",
    cell: (c) => (c.primary == null ? <span className="muted small">Not ranked (target career)</span> : <b className="num">{sd(c.primary)}</b>),
  },
  { label: "Text similarity", hint: "Cosine similarity, 0 to 1", cell: (c) => <span className="num">{cos(c.similarity)}</span> },
  {
    label: "Requirements shown",
    cell: (c) => (
      <div style={{ maxWidth: 180 }}>
        <div>
          <b>{c.evidenced}</b> <span className="muted small">of {c.listed}</span>
          {c.related > 0 && <span className="xs muted"> · {c.related} related</span>}
        </div>
        <div className="mt4">
          <Bar tone="ev" value={c.evidenced} max={c.listed || 1} label={`${c.evidenced} of ${c.listed} requirements shown`} />
        </div>
      </div>
    ),
  },
  { label: "Sentence matches", hint: "Resume sentences close to an O*NET task", cell: (c) => <span className="num">{c.tasks}</span> },
  {
    label: "Software not yet shown",
    cell: (c) =>
      c.softwareGaps.length ? (
        <div className="row gap4 wrap">
          {c.softwareGaps.slice(0, 5).map((s) => (
            <span key={s} className="tag">
              {s}
            </span>
          ))}
          {c.softwareGaps.length > 5 && <span className="xs muted">+{c.softwareGaps.length - 5} more</span>}
        </div>
      ) : (
        <span className="small muted">None</span>
      ),
  },
  {
    label: "Preparation",
    cell: (c) =>
      c.zone ? (
        <>
          <div className="small b">Job Zone {c.zone} of 5</div>
          <div className="xs muted">{c.zoneName}</div>
        </>
      ) : (
        <span className="small muted">Not rated</span>
      ),
  },
];

export function Compare() {
  const s = useApp();
  const cols = allCareers(s).map(toCol);
  const ranked = cols.filter((c) => !c.target);
  const bestCoverage = [...cols].sort((a, b) => b.evidenced / (b.listed || 1) - a.evidenced / (a.listed || 1))[0];
  const easiest = [...cols].filter((c) => c.zone).sort((a, b) => (a.zone ?? 9) - (b.zone ?? 9))[0];

  const open = (code: string) => {
    s.select(code);
    s.go("roadmap");
  };

  return (
    <>
      <Summary
        kicker="Side by side"
        main={<>{plainCount(cols.length)} careers compared</>}
        meaning={
          <>
            <b>{shortTitle(ranked[0]?.title ?? cols[0].title)}</b> fits your wording best.{" "}
            {bestCoverage && (
              <>
                <b>{shortTitle(bestCoverage.title)}</b> has the most requirements already shown ({bestCoverage.evidenced} of {bestCoverage.listed}).{" "}
              </>
            )}
            {easiest && easiest.code !== ranked[0]?.code && (
              <>
                <b>{shortTitle(easiest.title)}</b> needs the least preparation (Job Zone {easiest.zone}).
              </>
            )}
          </>
        }
        actions={
          s.targets && Object.keys(s.targets).length === 0 ? (
            <button type="button" className="btn" onClick={() => s.go("target")}>
              Add a target career
            </button>
          ) : undefined
        }
      />

      <div className="mt32">
        <PageHead title="Compare careers" sub="Your three strongest matches and any target careers you added. Higher is not always better: preparation level and what you enjoy matter too." />
      </div>

      <div className="table-wrap cmp-table">
        <table className="cmp">
          <thead>
            <tr>
              <th scope="col" className="metric">
                <span className="sr-only">Measure</span>
              </th>
              {cols.map((c) => (
                <th key={c.code} scope="col" className="colhead">
                  {c.title}
                  <div className="xs muted mt4" style={{ fontWeight: 500 }}>
                    {c.target ? "Target career" : `O*NET ${c.code}`}
                  </div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {ROWS.map((r) => (
              <tr key={r.label}>
                <th scope="row" className="metric">
                  {r.label}
                  {r.hint && <div className="xs faint" style={{ fontWeight: 400 }}>{r.hint}</div>}
                </th>
                {cols.map((c) => (
                  <td key={c.code}>{r.cell(c)}</td>
                ))}
              </tr>
            ))}
            <tr>
              <th scope="row" className="metric">
                <span className="sr-only">Actions</span>
              </th>
              {cols.map((c) => (
                <td key={c.code}>
                  <button type="button" className="btn sm" onClick={() => open(c.code)}>
                    <Route size={14} aria-hidden="true" /> Roadmap
                  </button>
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>

      <div className="cmp-cards" aria-label="Career comparison cards">
        {cols.map((c) => (
          <section key={c.code} className="cmp-card" aria-label={c.title}>
            <h3>{c.title}</h3>
            <div className="xs muted">{c.target ? "Target career" : `O*NET ${c.code}`}</div>
            <dl className="kv mt12">
              {ROWS.map((r) => (
                <div key={r.label} style={{ display: "contents" }}>
                  <dt>{r.label}</dt>
                  <dd>{r.cell(c)}</dd>
                </div>
              ))}
            </dl>
            <button type="button" className="btn sm mt12" onClick={() => open(c.code)}>
              <Route size={14} aria-hidden="true" /> Open roadmap
            </button>
          </section>
        ))}
      </div>

      <div className="mt16">
        <Note tone="plain">Scores compare your resume's wording with O*NET occupation descriptions. They are not hiring probabilities. Target careers are not ranked, so they show no score versus average.</Note>
      </div>
    </>
  );
}

function plainCount(n: number) {
  return ["No", "One", "Two", "Three", "Four", "Five", "Six"][n] ?? String(n);
}
