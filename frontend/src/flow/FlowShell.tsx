import { ArrowLeft, Check, Lock, PenLine } from "lucide-react";
import type { ReactNode } from "react";
import { AccountMenu } from "../account/AccountMenu";
import { Brand } from "../components/ui";
import { useAuth } from "../lib/auth";
import { useApp, type FlowStep } from "../lib/store";

const STEPS: { k: FlowStep; label: string }[] = [
  { k: "resume", label: "Resume" },
  { k: "check", label: "Check text" },
  { k: "prefs", label: "Preferences" },
  { k: "analyzing", label: "Analysis" },
];

export function FlowShell({ children, onMethodology }: { children: ReactNode; onMethodology: () => void }) {
  const step = useApp((s) => s.step);
  const setStarted = useApp((s) => s.setStarted);
  const hasResults = useApp((s) => Boolean(s.analysis));
  const editing = useApp((s) => s.editing);
  const backToResults = useApp((s) => s.backToResults);
  const idx = STEPS.findIndex((s) => s.k === step);
  const signedIn = useAuth((a) => Boolean(a.user));
  return (
    <div className="flow">
      <header className="fhead">
        <Brand onClick={step === "analyzing" ? undefined : () => setStarted(false)} />
        <nav aria-label="Progress">
          <ol className="steps">
            {STEPS.map((s, i) => (
              <li key={s.k} className="row" style={{ gap: 6 }}>
                {i > 0 && <span className="step-sep" aria-hidden="true" />}
                <span className={`step${i < idx ? " done" : i === idx ? " on" : ""}`} aria-current={i === idx ? "step" : undefined}>
                  <i aria-hidden="true">{i < idx ? <Check size={13} strokeWidth={3} /> : i + 1}</i>
                  <span>{s.label}</span>
                  {i < idx && <span className="sr-only">(completed)</span>}
                </span>
              </li>
            ))}
          </ol>
        </nav>
        <div className="right">
          {!signedIn && (
            <span className="row gap6 hide-m">
              <Lock className="ico" aria-hidden="true" size={14} /> Private session · nothing is saved to disk
            </span>
          )}
          <button type="button" className="link" onClick={onMethodology}>
            Methodology
          </button>
          <AccountMenu />
        </div>
      </header>
      <main id="main" className="fbody">
        {hasResults && step !== "analyzing" && (
          <div className="edit-banner" role="status">
            <PenLine size={16} aria-hidden="true" />
            <span className="grow">
              {editing && step !== "resume"
                ? "You're editing your resume to analyse it again. Your current results stay until the new analysis is ready."
                : "Your current results are still open."}
            </span>
            <button type="button" className="btn sm" onClick={backToResults}>
              <ArrowLeft size={14} aria-hidden="true" /> Back to results
            </button>
          </div>
        )}
        {children}
      </main>
      <footer className="ffoot">
        <span>Occupational data: O*NET 31.0 Database, U.S. Department of Labor, Employment and Training Administration (USDOL/ETA), CC BY 4.0.</span>
        <span>Scores describe text similarity to occupation definitions. They are not hiring predictions.</span>
      </footer>
    </div>
  );
}
