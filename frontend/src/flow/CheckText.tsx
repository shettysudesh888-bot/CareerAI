import { ArrowLeft, ArrowRight, Check, CircleAlert, CircleCheck, CircleMinus, CircleX, RefreshCw, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { Note, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { useApp } from "../lib/store";
import type { Validation } from "../lib/types";

const HEAD: Record<Validation["decision"], { title: string; sub: string }> = {
  ACCEPT: { title: "This looks like a resume", sub: "Check that the text was read correctly, then continue." },
  REVIEW: { title: "Please review before continuing", sub: "Some signals are weak. Confirm the text is your resume, or improve it and check again." },
  REJECT: { title: "This doesn't look like a resume", sub: "Analysis is blocked for this text. Edit it below or upload a different file." },
};

export function CheckText() {
  const { text, validation, source, warnings, sessionId, confirmReview, analysis } = useApp();
  const setExtract = useApp((s) => s.setExtract);
  const setValidation = useApp((s) => s.setValidation);
  const setConfirm = useApp((s) => s.setConfirmReview);
  const setStep = useApp((s) => s.setStep);
  const reset = useApp((s) => s.reset);
  const handleError = useApp((s) => s.handleError);
  const [draft, setDraft] = useState(text);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!validation) return null;
  const dirty = draft !== text;
  const d = validation.decision;
  const canContinue = !dirty && (d === "ACCEPT" || (d === "REVIEW" && confirmReview));
  const words = draft.trim() ? draft.trim().split(/\s+/).length : 0;

  async function recheck() {
    if (!sessionId || !draft.trim()) return;
    setBusy(true);
    setError(null);
    try {
      if (analysis && sessionId === analysis.session_id) {
        // Editing a finished analysis: check the edited text in a new session, so the open results keep working.
        const r = await api.paste(draft);
        setExtract({ ...r, source: { ...r.source, filename: source?.filename, edited: true } });
        setDraft(r.text);
      } else {
        const r = await api.revalidate(sessionId, draft);
        setValidation(r.validation, r.text, r.warnings);
        setDraft(r.text);
      }
    } catch (e) {
      setError(handleError(e));
    } finally {
      setBusy(false);
    }
  }

  const Big = d === "ACCEPT" ? CircleCheck : d === "REVIEW" ? TriangleAlert : CircleX;
  return (
    <div className="flow-page">
      <div className="pagehead">
        <div>
          <div className="crumb">Step 2 of 4</div>
          <h1>Check the extracted text</h1>
          <p className="sub">CareerAI only analyses what you see here. Fix anything that was read incorrectly; your edits are re-checked before analysis.</p>
        </div>
      </div>

      <div className="split">
        <section aria-labelledby="txt-label">
          <div className="row spread gap12 wrap">
            <label id="txt-label" htmlFor="resume-text" className="label">
              Resume text{source?.filename ? ` · ${source.filename}` : source?.type === "pasted" ? " · pasted" : ""}
            </label>
            <span className="small muted">
              {words.toLocaleString()} words{source?.pages ? ` · ${source.pages_read ?? source.pages} page${(source.pages_read ?? source.pages) === 1 ? "" : "s"} read` : ""}
              {source?.edited ? " · edited" : ""}
            </span>
          </div>
          <textarea id="resume-text" className="textarea editor mt8" value={draft} onChange={(e) => setDraft(e.target.value)} spellCheck={false} />
          <div className="row gap12 mt12 wrap">
            <button type="button" className={`btn${dirty ? " primary" : ""}`} onClick={recheck} disabled={!dirty || busy || !draft.trim()}>
              {busy ? <Spinner label="Re-checking" /> : <RefreshCw size={16} aria-hidden="true" />} Re-check edited text
            </button>
            {dirty && <span className="small muted">You have unsaved edits. Re-check them to continue.</span>}
          </div>
          {warnings.length > 0 && (
            <div className="mt16">
              <Note tone="plain">
                {warnings.map((w) => (
                  <p key={w}>{w}</p>
                ))}
              </Note>
            </div>
          )}
        </section>

        <aside aria-label="Validation result" aria-live="polite">
          <div className={`decision ${d}`}>
            <span className="big" aria-hidden="true">
              <Big size={20} />
            </span>
            <div>
              <div className="xs b" style={{ letterSpacing: ".04em" }}>
                {d}
              </div>
              <h3>{HEAD[d].title}</h3>
              <p className="small mt4">{HEAD[d].sub}</p>
            </div>
          </div>

          <div className="panel pad mt16">
            <div className="row spread">
              <h4>What CareerAI checked</h4>
              <span className="pts">{validation.points} points</span>
            </div>
            <ul className="mt8">
              {validation.reasons.map((r) => {
                const I = r.effect === "supports" ? CircleCheck : r.effect === "reject" ? CircleX : r.points < 0 ? CircleAlert : CircleMinus;
                return (
                  <li key={r.code + r.message} className={`reason ${r.effect}`}>
                    <I className="ico" aria-hidden="true" />
                    <span>{r.message}</span>
                    {r.points !== 0 && <span className="pts">{r.points > 0 ? `+${r.points}` : r.points}</span>}
                  </li>
                );
              })}
            </ul>
            {validation.stats.sections.length > 0 && (
              <div className="row gap6 wrap mt12">
                <span className="xs muted">Sections found:</span>
                {validation.stats.sections.map((s) => (
                  <span key={s} className="tag" style={{ textTransform: "capitalize" }}>
                    {s}
                  </span>
                ))}
              </div>
            )}
            <p className="xs faint mt12">Accept at 5+ points, review at 2–4, reject below 2 or on a hard rule. These checks look at resume structure, not quality.</p>
          </div>

          {d === "REVIEW" && (
            <label className="check mt16 panel pad" style={{ display: "flex" }}>
              <input type="checkbox" checked={confirmReview} disabled={dirty} onChange={(e) => setConfirm(e.target.checked)} />
              <span>This is my resume and the text above is correct. Analyse it anyway.</span>
            </label>
          )}
          {error && (
            <div className="mt16">
              <Note tone="err">{error}</Note>
            </div>
          )}

          <div className="row gap12 mt24 wrap">
            {analysis ? (
              <button type="button" className="btn" onClick={() => useApp.getState().backToResults()}>
                <ArrowLeft size={16} aria-hidden="true" /> Back to results
              </button>
            ) : (
              <button type="button" className="btn" onClick={() => (reset(), useApp.getState().setStarted(true))}>
                <ArrowLeft size={16} aria-hidden="true" /> {d === "REJECT" ? "Upload a different file" : "Start again"}
              </button>
            )}
            <button type="button" className="btn primary grow" disabled={!canContinue} onClick={() => setStep("prefs")}>
              {d === "REVIEW" && confirmReview ? <Check size={16} aria-hidden="true" /> : null}
              Continue to preferences <ArrowRight size={16} aria-hidden="true" />
            </button>
          </div>
          {d === "REJECT" && <p className="small muted mt8">Analysis stays disabled until the text passes the check.</p>}
        </aside>
      </div>
    </div>
  );
}
