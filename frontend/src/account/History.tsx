import { ArrowLeft, CalendarClock, TrendingUp, FileText, FolderOpen, History as HistoryIcon, MapPin, Plus, Sparkles, Trash2, Trophy } from "lucide-react";
import { useEffect, useState } from "react";
import { Brand, Empty, Note, Spinner, Stat, StatGrid } from "../components/ui";
import { ApiError } from "../lib/api";
import { authApi, useAuth, type SavedAnalysis } from "../lib/auth";
import { sd, shortTitle } from "../lib/format";
import { useProgress } from "../lib/progress";
import { useApp } from "../lib/store";

const when = (t: number) =>
  new Date(t * 1000).toLocaleString("en-IN", { day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" });

/** "My analyses": every analysis a signed-in user has run, newest first, with open and delete. */
export function HistoryPage() {
  const user = useAuth((s) => s.user);
  const showHistory = useAuth((s) => s.showHistory);
  const app = useApp();
  const [items, setItems] = useState<SavedAnalysis[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const [confirmDel, setConfirmDel] = useState<number | null>(null);

  useEffect(() => {
    authApi
      .history()
      .then((r) => setItems(r.analyses))
      .catch((e) => setError(e instanceof ApiError ? e.message : "Could not load your analyses."));
  }, []);

  async function open(id: number) {
    setBusy(id);
    setError(null);
    try {
      const a = await authApi.open(id);
      app.setAnalysis(a);
      // the saved resume text lets you edit it and analyse again
      useApp.setState({ source: a.source, text: a.text ?? "" });
      showHistory(false);
      app.notify("Saved analysis opened");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not open this analysis.");
    } finally {
      setBusy(null);
    }
  }

  async function remove(id: number) {
    setBusy(id);
    try {
      await authApi.remove(id);
      setItems((xs) => (xs ?? []).filter((x) => x.id !== id));
      app.notify("Analysis deleted");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not delete this analysis.");
    } finally {
      setBusy(null);
      setConfirmDel(null);
    }
  }

  function startNew() {
    showHistory(false);
    if (app.analysis) app.reset();
    useApp.getState().setStarted(true);
  }

  // Progress over time: first saved analysis vs the latest one.
  const oldest = items && items.length > 1 ? items[items.length - 1] : null;
  const latest = items && items.length > 1 ? items[0] : null;
  const qDelta = oldest && latest && oldest.quality_score != null && latest.quality_score != null ? Math.round(latest.quality_score - oldest.quality_score) : null;
  const best = (items ?? []).reduce<SavedAnalysis | null>((b, x) => (x.top_score != null && (b?.top_score == null || x.top_score > b.top_score) ? x : b), null);
  const careersSeen = new Set((items ?? []).flatMap((x) => x.careers.map((c) => c.title))).size;

  return (
    <div className="flow">
      <header className="fhead">
        <Brand onClick={() => showHistory(false)} />
        <div className="right">
          <button type="button" className="btn sm" onClick={() => showHistory(false)}>
            <ArrowLeft size={14} aria-hidden="true" /> {app.analysis ? "Back to analysis" : "Back"}
          </button>
        </div>
      </header>
      <main id="main" className="fbody">
        <div className="acct-page">
          <div className="row spread gap12 wrap">
            <div>
              <span className="eyebrow">
                <HistoryIcon size={14} aria-hidden="true" /> Saved on this computer
              </span>
              <h1 className="acct-title">My analyses</h1>
              <p className="lede acct-lede">Hi {user?.name ?? "there"}. Every analysis you run while logged in is saved here.</p>
            </div>
            <button type="button" className="btn primary lg" onClick={startNew}>
              <Plus size={16} aria-hidden="true" /> New analysis
            </button>
          </div>

          {error && (
            <div className="mt16">
              <Note tone="err">{error}</Note>
            </div>
          )}

          {items === null && !error ? (
            <div className="center-state">
              <Spinner large label="Loading your analyses" />
            </div>
          ) : items && items.length === 0 ? (
            <Empty icon={<FolderOpen className="ico" />} title="No saved analyses yet">
              <p className="muted">Upload your resume while logged in and the results are saved here automatically.</p>
              <button type="button" className="btn primary mt8" onClick={startNew}>
                Start an analysis
              </button>
            </Empty>
          ) : items ? (
            <>
              <StatGrid label="History summary">
                <Stat icon={<FileText />} tone="accent" label="Saved analyses" value={items.length} sub="Newest first" />
                <Stat
                  icon={<Trophy />}
                  tone="ev"
                  label="Best match so far"
                  value={best?.top_title ? shortTitle(best.top_title) : "–"}
                  text
                  sub={best ? `${sd(best.top_score)} · ${when(best.created)}` : undefined}
                />
                <Stat icon={<Sparkles />} tone="violet" label="Careers suggested" value={careersSeen} sub="Across all your analyses" />
                <Stat icon={<CalendarClock />} tone="sky" label="Last analysis" value={when(items[0].created).split(",")[0]} text sub={items[0].source_label} />
              </StatGrid>

              {oldest && latest && (
                <p className="small muted mt12 row gap6 wrap" role="status">
                  <TrendingUp size={15} aria-hidden="true" />
                  Since your first saved analysis ({when(oldest.created).split(",")[0]}):
                  {qDelta != null && (
                    <b className={qDelta > 0 ? "ev" : qDelta < 0 ? "nc" : ""}>
                      resume quality {qDelta > 0 ? "+" : ""}
                      {qDelta} points
                    </b>
                  )}
                  {latest.top_title && <span>· top match now {shortTitle(latest.top_title)}</span>}
                </p>
              )}
              <ul className="acct-list" aria-label="Saved analyses">
                {items.map((x) => (
                  <li key={x.id} className="acct-item">
                    <div className="acct-item-head">
                      <span className="acct-file">
                        <FileText size={16} aria-hidden="true" /> {x.source_label}
                      </span>
                      <span className="xs muted">{when(x.created)}</span>
                    </div>
                    <ol className="acct-careers">
                      {x.careers.map((c, i) => (
                        <li key={i}>
                          <span className="acct-rank" aria-hidden="true">
                            {i + 1}
                          </span>
                          <span className="grow">{shortTitle(c.title)}</span>
                          <span className="acct-score">{sd(c.score)}</span>
                        </li>
                      ))}
                    </ol>
                    <div className="acct-meta">
                      {x.quality_score != null && (
                        <span className="tag">
                          Resume quality {Math.round(x.quality_score)}/{x.quality_max ?? 100}
                        </span>
                      )}
                      {x.location && (
                        <span className="tag">
                          <MapPin size={12} aria-hidden="true" /> {x.location}
                        </span>
                      )}
                    </div>
                    <div className="acct-acts">
                      {confirmDel === x.id ? (
                        <>
                          <span className="small muted grow">Delete this analysis for good?</span>
                          <button type="button" className="btn sm" onClick={() => setConfirmDel(null)}>
                            Keep
                          </button>
                          <button type="button" className="btn sm danger" disabled={busy === x.id} onClick={() => remove(x.id)}>
                            Delete
                          </button>
                        </>
                      ) : (
                        <>
                          <button type="button" className="btn sm ghost" onClick={() => setConfirmDel(x.id)} aria-label={`Delete analysis of ${x.source_label}`}>
                            <Trash2 size={14} aria-hidden="true" />
                          </button>
                          <button type="button" className="btn sm primary" disabled={busy !== null} onClick={() => open(x.id)}>
                            {busy === x.id ? <Spinner label="Opening" /> : <FolderOpen size={14} aria-hidden="true" />} Open
                          </button>
                        </>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            </>
          ) : null}
        </div>
      </main>
    </div>
  );
}

/** Restores the signed-in user on load, loads their roadmap progress, and saves each new analysis to their history.
 *  Renders nothing. */
export function AccountSync() {
  const restore = useAuth((s) => s.restore);
  const user = useAuth((s) => s.user);
  const userId = user?.id ?? null;
  const sessionId = useApp((s) => s.analysis?.session_id ?? null);
  const analysisAt = useApp((s) => s.analysisAt);
  const notify = useApp((s) => s.notify);

  useEffect(() => {
    void restore();
  }, [restore]);

  // Roadmap ticks belong to the account: switch the progress store whenever the signed-in user changes.
  useEffect(() => {
    void useProgress.getState().setOwner(userId, { mergeGuest: Boolean(userId && useApp.getState().analysis) });
  }, [userId]);

  useEffect(() => {
    if (!userId || !sessionId) return;
    authApi
      .save(sessionId)
      .then((r) => r.saved && notify("Saved to My analyses"))
      .catch(() => undefined);
    // analysisAt: a re-analysis in the same session is a new entry
  }, [userId, sessionId, analysisAt, notify]);

  return null;
}
