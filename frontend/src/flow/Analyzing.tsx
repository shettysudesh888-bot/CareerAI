import { ArrowLeft, Check } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Note, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { useApp } from "../lib/store";

const STEPS = [
  "Removing contact details from the text",
  "Comparing your resume with 1,016 O*NET occupations",
  "Pairing your sentences with O*NET task statements",
  "Checking skills, software and knowledge areas",
  "Building your roadmap and comparison",
];

export function Analyzing() {
  const { sessionId, text, confirmReview, prefs } = useApp();
  const setAnalysis = useApp((s) => s.setAnalysis);
  const setStep = useApp((s) => s.setStep);
  const handleError = useApp((s) => s.handleError);
  const [shown, setShown] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [warming, setWarming] = useState(false);
  const started = useRef(false);

  useEffect(() => {
    const t = setInterval(() => setShown((n) => Math.min(n + 1, STEPS.length - 1)), 650);
    return () => clearInterval(t);
  }, []);

  useEffect(() => {
    if (started.current || !sessionId) return;
    started.current = true;
    (async () => {
      try {
        const h = await api.health().catch(() => null);
        if (h && h.ready === false) setWarming(true);
        const a = await api.analyze(sessionId, text, confirmReview, prefs);
        setAnalysis(a);
      } catch (e) {
        setError(handleError(e));
      }
    })();
  }, [sessionId, text, confirmReview, prefs, setAnalysis, handleError]);

  if (error)
    return (
      <div className="flow-page narrow">
        <h1>The analysis could not finish</h1>
        <div className="mt16">
          <Note tone="err">{error}</Note>
        </div>
        <div className="row gap12 mt24">
          <button type="button" className="btn" onClick={() => setStep("prefs")}>
            <ArrowLeft size={16} aria-hidden="true" /> Back to preferences
          </button>
          <button type="button" className="btn primary" onClick={() => setStep("check")}>
            Review the text
          </button>
        </div>
      </div>
    );

  return (
    <div className="flow-page narrow" aria-live="polite" aria-busy="true">
      <div className="panel pad-l">
        <div className="row gap16">
          <Spinner large label="Analysing" />
          <div>
            <h1 style={{ fontSize: 26 }}>Analysing your resume</h1>
            <p className="muted mt4">This usually takes a few seconds.</p>
          </div>
        </div>
        {warming && (
          <div className="mt16">
            <Note tone="info">Preparing the language model for the first analysis. This can take up to a minute after CareerAI starts.</Note>
          </div>
        )}
        <ol className="loading-steps mt24">
          {STEPS.map((s, i) => (
            <li key={s} className={i < shown ? "done" : i === shown ? "on" : ""}>
              {i < shown ? <Check className="ico" aria-hidden="true" /> : i === shown ? <Spinner label="In progress" /> : <span className="ico" aria-hidden="true" />}
              {s}
            </li>
          ))}
        </ol>
        <p className="xs faint mt16">Your resume stays in this session's memory only. Scores are similarity measures, not hiring predictions.</p>
      </div>
    </div>
  );
}
