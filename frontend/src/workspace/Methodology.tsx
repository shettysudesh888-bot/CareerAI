import { ExternalLink } from "lucide-react";
import { PageHead, Summary } from "../components/ui";
import { fmtInt } from "../lib/format";
import { useApp } from "../lib/store";

const WEIGHT_LABEL: Record<string, string> = {
  semantic: "Meaning similarity (MiniLM sentence embeddings)",
  lexical: "Shared wording (TF-IDF)",
  domain_optional: "Career-domain prior (ResumeAtlas model)",
  qualification_aware: "Qualification fit (education and experience)",
  interest_optional: "Your stated interests (only when you turn it on)",
};

export function Methodology() {
  const a = useApp((s) => s.analysis)!;
  const p = a.predictor;
  const cat = a.catalog;
  const rules = a.evidence_rules;
  const counts = cat.counts ?? {};
  const weights = Object.entries(p.weights ?? {});
  const domains = a.career_domains;

  return (
    <>
      <Summary
        kicker="How CareerAI works"
        main={<>Text matching against {fmtInt(cat.occupations)} O*NET occupations</>}
        meaning={<>Everything runs on this computer. Your resume is compared with official occupation descriptions; scores show closeness of wording, not hiring chances or ability.</>}
      />

      <div className="mt32">
        <PageHead title="Methodology" sub="What the numbers mean, where the data comes from, and what CareerAI cannot tell you." />
      </div>

      <div className="two">
        <section className="panel pad" aria-labelledby="m-rank">
          <h2 id="m-rank">1. Ranking</h2>
          <p className="mt8">
            Every occupation gets a combined score from the signals below. Scores are then standardised against all occupations, so “+2.00 SD” means two standard deviations above the average occupation for your resume.
          </p>
          {weights.length > 0 && (
            <table className="mt12">
              <caption className="sr-only">Ranking signal weights</caption>
              <thead>
                <tr>
                  <th scope="col">Signal</th>
                  <th scope="col">Weight</th>
                </tr>
              </thead>
              <tbody>
                {weights.map(([k, w]) => (
                  <tr key={k}>
                    <td>{WEIGHT_LABEL[k] ?? k}</td>
                    <td className="num">{w > 0 ? `${Math.round(w * 100)}%` : "Off"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <p className="small muted mt12">
            Predictor: {p.name} {p.version}
            {p.model ? ` · ${p.model}` : ""}. {p.score_semantics}
          </p>
        </section>

        <section className="panel pad" aria-labelledby="m-str">
          <h2 id="m-str">2. Match strength labels</h2>
          <dl className="kv mt12">
            <dt>Strong foundation</dt>
            <dd>Text similarity {rules ? rules.strength.strong.toFixed(2) : "0.45"} or higher</dd>
            <dt>Moderate alignment</dt>
            <dd>
              Text similarity {rules ? rules.strength.moderate.toFixed(2) : "0.33"} to {rules ? rules.strength.strong.toFixed(2) : "0.45"}
            </dd>
            <dt>Exploratory match</dt>
            <dd>Text similarity below {rules ? rules.strength.moderate.toFixed(2) : "0.33"}</dd>
          </dl>
          <p className="small muted mt12">The label uses the MiniLM similarity between your whole resume and the occupation, so it is comparable across resumes. The rank itself uses the combined score. Cosine similarity is shown as a decimal between 0 and 1 (for example 0.52), never as a percentage, because it is not a probability.</p>
        </section>

        <section className="panel pad" aria-labelledby="m-ev">
          <h2 id="m-ev">3. Evidence rules</h2>
          <ul className="bullets mt8">
            <li>
              <b>Shown in resume:</b> the requirement is named in your resume, or one of your statements is close enough in meaning
              {rules ? ` (similarity ${rules.skill_evidence_min.toFixed(2)} or higher)` : ""}.
            </li>
            <li>
              <b>Not confirmed:</b> no sentence is close enough. When one comes within reach
              {rules?.skill_related_min != null ? ` (${rules.skill_related_min.toFixed(2)} or higher)` : ""}, it is shown as related wording, but it is not counted.
            </li>
            <li>
              <b>Not found:</b> nothing in your resume points to it. That does not mean you lack the skill, only that the resume does not show it.
            </li>
            <li>
              <b>Sentence matches</b> with an O*NET task are shown as a close match at {rules?.task_close_min != null ? rules.task_close_min.toFixed(2) : "0.50"} or higher, and as related wording from {rules ? rules.task_evidence_min.toFixed(2) : "0.35"}. Summary and objective lines are never used.
            </li>
          </ul>
          {rules?.statement_rule && <p className="small muted mt12">{rules.statement_rule}</p>}
        </section>

        <section className="panel pad" aria-labelledby="m-data">
          <h2 id="m-data">4. Data and models</h2>
          <dl className="kv mt12">
            <dt>Occupation data</dt>
            <dd>
              {cat.kind === "official_onet" ? `O*NET ${cat.onet_version} database` : "Test fixture (not O*NET)"}, {fmtInt(cat.occupations)} occupations
            </dd>
            {counts.tasks != null && (
              <>
                <dt>Tasks indexed</dt>
                <dd>{fmtInt(counts.tasks)}</dd>
              </>
            )}
            {counts.software_names != null && (
              <>
                <dt>Software names</dt>
                <dd>{fmtInt(counts.software_names)}</dd>
              </>
            )}
            <dt>Index built</dt>
            <dd>{cat.built_at ? new Date(cat.built_at).toLocaleDateString() : "Unknown"}</dd>
            <dt>Text model</dt>
            <dd>{p.model ?? "all-MiniLM-L6-v2 (sentence-transformers)"}</dd>
            {domains?.status === "ok" && domains.model && (
              <>
                <dt>Domain prior</dt>
                <dd>{domains.model} (a small ranking signal; its resume categories do not cover every field, for example nursing)</dd>
              </>
            )}
          </dl>
          <p className="xs muted mt12">{cat.license}</p>
          <p className="small mt8">
            <a className="link" href="https://www.onetonline.org/" target="_blank" rel="noopener noreferrer">
              O*NET OnLine <ExternalLink size={12} aria-hidden="true" />
            </a>
          </p>
        </section>

        <section className="panel pad" aria-labelledby="m-lim">
          <h2 id="m-lim">Limitations and privacy</h2>
          <ul className="bullets mt8">
            <li>Results depend on how your resume is worded. Short or list-only resumes give weaker evidence.</li>
            <li>The resume review score is CareerAI's own heuristic, not an applicant tracking system rating.</li>
            <li>O*NET describes US occupations; titles and requirements can differ elsewhere.</li>
            <li>Your resume stays in this server's memory and is cleared after a period of inactivity or when you start over. Only roadmap checkbox IDs are saved in your browser.</li>
            <li>External AI (Gemini) is used only when you tick a consent box, and only receives a redacted summary.</li>
          </ul>
          <p className="xs muted mt12">{a.notices.similarity}</p>
        </section>
      </div>
    </>
  );
}
