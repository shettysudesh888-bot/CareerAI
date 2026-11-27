import { Clock, RefreshCw, WifiOff } from "lucide-react";
import { useEffect, useState } from "react";
import { AccountSettings } from "./account/AccountSettings";
import { AuthDialog } from "./account/AuthDialog";
import { AccountSync, HistoryPage } from "./account/History";
import { Empty, Modal, Spinner } from "./components/ui";
import { Analyzing } from "./flow/Analyzing";
import { CheckText } from "./flow/CheckText";
import { FlowShell } from "./flow/FlowShell";
import { Landing } from "./flow/Landing";
import { Preferences } from "./flow/Preferences";
import { api } from "./lib/api";
import { useAuth } from "./lib/auth";
import { dropPendingRoute, releaseRoute, startRouter } from "./lib/router";
import { startOver } from "./lib/session";
import { rememberedSession, rememberSession, useApp } from "./lib/store";
import type { RoadmapResponse } from "./lib/types";
import { Assistant } from "./workspace/Assistant";
import { Compare } from "./workspace/Compare";
import { JdMatchPage } from "./workspace/JdMatch";
import { Jobs } from "./workspace/Jobs";
import { Methodology } from "./workspace/Methodology";
import { Overview } from "./workspace/Overview";
import { Review } from "./workspace/Review";
import { Roadmap } from "./workspace/Roadmap";
import { Shell } from "./workspace/Shell";
import { Skills } from "./workspace/Skills";
import { Target } from "./workspace/Target";

function Workspace() {
  const view = useApp((s) => s.view);
  const page =
    view === "skills" ? <Skills /> :
    view === "review" ? <Review /> :
    view === "roadmap" ? <Roadmap /> :
    view === "compare" ? <Compare /> :
    view === "jobs" ? <Jobs /> :
    view === "jdmatch" ? <JdMatchPage /> :
    view === "target" ? <Target /> :
    view === "methodology" ? <Methodology /> :
    <Overview />;
  return (
    <Shell>
      <div key={view} className="page">
        {page}
      </div>
      <Assistant />
    </Shell>
  );
}

function StartOverDialog() {
  const s = useApp();
  const [busy, setBusy] = useState(false);
  const signedIn = useAuth((a) => Boolean(a.user));
  async function confirm() {
    setBusy(true);
    try {
      await startOver();
    } finally {
      setBusy(false);
      useApp.getState().notify(signedIn ? "Session cleared. Your saved analyses and roadmap progress are still in your account." : "Session cleared. Your resume and progress were removed.");
    }
  }
  return (
    <Modal
      open={s.startOverOpen}
      onOpenChange={s.setStartOver}
      title="Clear this session and start over?"
      description={
        signedIn
          ? "This removes the open analysis from the CareerAI server's memory. Your saved analyses and roadmap progress stay in your account."
          : "This deletes your resume text and analysis from the CareerAI server and removes roadmap progress saved in this browser. It cannot be undone."
      }
    >
      <div className="acts">
        <button type="button" className="btn" onClick={() => s.setStartOver(false)}>
          Keep my analysis
        </button>
        <button type="button" className="btn danger" onClick={confirm} disabled={busy}>
          {busy && <Spinner label="Clearing session" />} Clear and start over
        </button>
      </div>
    </Modal>
  );
}

function AboutScoring({ open, onOpenChange }: { open: boolean; onOpenChange: (b: boolean) => void }) {
  return (
    <Modal open={open} onOpenChange={onOpenChange} title="How CareerAI scores your resume">
      <ul className="bullets mt12">
        <li>Your resume is compared with the descriptions, tasks and tools of every O*NET occupation using a sentence model and shared wording, both running on this computer.</li>
        <li>Each match shows the exact resume sentences and O*NET tasks behind it, and which listed requirements your resume shows.</li>
        <li>Scores measure similarity of wording. They are not hiring probabilities, ATS ratings or judgements of your ability.</li>
        <li>Nothing is sent to an external AI unless you tick a consent box, and then only a redacted summary.</li>
      </ul>
      <p className="small muted mt12">The full methodology, with weights and thresholds, is in the workspace after your analysis.</p>
    </Modal>
  );
}

/** Polls /api/health while the server is unreachable, and clears the banner when it is back. */
function useServerWatch() {
  const down = useApp((s) => s.serverDown);
  const setDown = useApp((s) => s.setServerDown);
  useEffect(() => {
    if (!down) return;
    const t = setInterval(async () => {
      try {
        await api.health();
        setDown(false);
      } catch {
        /* still down */
      }
    }, 5000);
    return () => clearInterval(t);
  }, [down, setDown]);
}

export function App() {
  const s = useApp();
  const [restoring, setRestoring] = useState(() => Boolean(rememberedSession()) && !useApp.getState().analysis);
  const [about, setAbout] = useState(false);
  const page = useAuth((a) => (a.user ? a.page : null));
  const signedIn = useAuth((a) => Boolean(a.user));
  const showHistory = useAuth((a) => a.showHistory);
  useServerWatch();

  useEffect(() => {
    const id = rememberedSession();
    const stop = startRouter(Boolean(id) && !useApp.getState().analysis);
    api.meta().then(s.setMeta).catch((e) => s.handleError(e));
    if (id && !useApp.getState().analysis) {
      (async () => {
        try {
          const a = await api.analysis(id);
          s.setAnalysis(a);
          // Target careers and changed roadmaps live in the server session: bring them back too.
          try {
            const w = await api.workspace(id);
            const roadmaps: Record<string, RoadmapResponse> = {};
            for (const [code, rm] of Object.entries(w.active_roadmaps)) roadmaps[code] = { mode: rm.mode, roadmap: rm, notice: "", cached: true };
            useApp.getState().restoreWorkspace(w.target_careers, roadmaps);
          } catch {
            /* older server without this endpoint: the top careers still work */
          }
          releaseRoute();
        } catch (e) {
          rememberSession(null);
          dropPendingRoute();
          // An expired session gets the "session has ended" screen instead of a silent restart.
          s.handleError(e);
        } finally {
          setRestoring(false);
        }
      })();
    } else setRestoring(false);
    return stop;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  let body;
  if (restoring) {
    body = (
      <div className="center-state">
        <Spinner large label="Restoring your analysis" />
      </div>
    );
  } else if (page === "history") {
    body = <HistoryPage />;
  } else if (page === "account") {
    body = <AccountSettings />;
  } else if (s.sessionExpired) {
    body = (
      <Empty icon={<Clock className="ico" />} title="This session has ended">
        <p className="muted">Sessions clear after {s.meta?.limits.session_ttl_minutes ?? 60} minutes without activity, so your resume is not kept on the server. Upload it again to see your results.</p>
        <button type="button" className="btn primary mt8" onClick={() => (s.reset(), s.setStarted(true))}>
          Start a new analysis
        </button>
        {signedIn && (
          <button type="button" className="btn mt8" onClick={() => (s.reset(), showHistory(true))}>
            Open My analyses
          </button>
        )}
      </Empty>
    );
  } else if (s.analysis && s.screen === "results") {
    body = <Workspace />;
  } else {
    body = (
      <FlowShell onMethodology={() => setAbout(true)}>
        {s.step === "resume" ? <Landing /> : s.step === "check" ? <CheckText /> : s.step === "prefs" ? <Preferences /> : <Analyzing />}
      </FlowShell>
    );
  }

  return (
    <>
      {s.serverDown && (
        <div className="banner err" role="alert">
          <WifiOff size={16} aria-hidden="true" />
          <span className="grow">Cannot reach the CareerAI server. Make sure START_CAREERAI.bat is still running. Retrying automatically.</span>
          <button type="button" className="btn sm" onClick={() => api.health().then(() => s.setServerDown(false)).catch(() => undefined)}>
            <RefreshCw size={14} aria-hidden="true" /> Retry now
          </button>
        </div>
      )}
      {body}
      <StartOverDialog />
      <AuthDialog />
      <AccountSync />
      <AboutScoring open={about} onOpenChange={setAbout} />
      <div aria-live="polite" className="sr-only-live">
        {s.toast && (
          <div className="toast" role="status">
            {s.toast}
          </div>
        )}
      </div>
    </>
  );
}
