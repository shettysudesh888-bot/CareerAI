import { ArrowLeft, Sparkles } from "lucide-react";
import { STAGES } from "../lib/format";
import { useApp } from "../lib/store";
import type { Preferences as P } from "../lib/types";

export function Preferences() {
  const prefs = useApp((s) => s.prefs);
  const setPrefs = useApp((s) => s.setPrefs);
  const setStep = useApp((s) => s.setStep);
  return (
    <div className="flow-page narrow">
      <div className="pagehead">
        <div>
          <div className="crumb">Step 3 of 4 · optional</div>
          <h1>A few preferences</h1>
          <p className="sub">These tailor the roadmap and job searches. They never change which occupations rank highest, unless you switch on interest-based ranking below.</p>
        </div>
      </div>

      <form
        className="panel pad-l"
        onSubmit={(e) => {
          e.preventDefault();
          setStep("analyzing");
        }}
      >
        <fieldset>
          <legend className="label">Where are you in your career?</legend>
          <div className="stage-grid mt8">
            {STAGES.map((s) => (
              <button
                type="button"
                key={s.v}
                className="stage"
                aria-pressed={prefs.experience_stage === s.v}
                onClick={() => setPrefs({ experience_stage: prefs.experience_stage === s.v ? "" : (s.v as P["experience_stage"]) })}
              >
                <b>{s.label}</b>
                <span>{s.hint}</span>
              </button>
            ))}
          </div>
        </fieldset>

        <div className="two mt24">
          <div className="field">
            <label htmlFor="loc">Preferred city</label>
            <input id="loc" className="input" value={prefs.location} placeholder="e.g. Bengaluru, Pune or Remote" onChange={(e) => setPrefs({ location: e.target.value })} maxLength={120} />
            <span className="hint">Used only for job-search links.</span>
          </div>
          <div className="field">
            <span className="label">Country</span>
            <div className="input row gap8" aria-readonly="true" style={{ background: "var(--hover)" }}>
              India
            </div>
            <span className="hint">Job searches are tailored to India.</span>
          </div>
        </div>

        <div className="field mt24">
          <label htmlFor="interests">Interests</label>
          <input id="interests" className="input" value={prefs.interests} placeholder="e.g. healthcare data, sustainability, teaching" onChange={(e) => setPrefs({ interests: e.target.value })} maxLength={400} />
        </div>
        <label className="toggle mt12">
          <input type="checkbox" role="switch" checked={prefs.use_interests_for_ranking} disabled={!prefs.interests.trim()} onChange={(e) => setPrefs({ use_interests_for_ranking: e.target.checked })} />
          <span>
            Use my interests to adjust the ranking
            <span className="hint" style={{ display: "block" }}>
              Off by default. When on, results are labelled as interest-adjusted.
            </span>
          </span>
        </label>

        <hr className="hr mt24" />
        <div className="row spread mt16 gap12 wrap">
          <button type="button" className="btn" onClick={() => setStep("check")}>
            <ArrowLeft size={16} aria-hidden="true" /> Back
          </button>
          <button type="submit" className="btn primary lg">
            <Sparkles size={16} aria-hidden="true" /> Analyse my resume
          </button>
        </div>
      </form>
    </div>
  );
}
