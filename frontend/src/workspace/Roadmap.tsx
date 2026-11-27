import { CalendarClock, ExternalLink, Layers, ListChecks, RefreshCw, Search, Sparkles, Timer, TriangleAlert } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Note, PageHead, Seg, Spinner, Stat, StatGrid, Summary } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { itemKey, phaseItems as itemsOf, roadmapItemKeys, useDone, useProgress } from "../lib/progress";
import { useAuth } from "../lib/auth";
import { activeRoadmap, useApp, useSelectedCareer, workspaceSession } from "../lib/store";
import type { Roadmap as RM, RoadmapPace, RoadmapPhase } from "../lib/types";

const phaseItems = (p: RoadmapPhase) => itemsOf(p).map((i) => i.key);

function Check({ id, done, toggle, children, ev }: { id: string; done: Set<string>; toggle: (id: string) => void; children: React.ReactNode; ev?: boolean }) {
  return (
    <label className={`check${ev ? " ev" : ""}${done.has(id) ? " done" : ""}`}>
      <input type="checkbox" checked={done.has(id)} onChange={() => toggle(id)} />
      <span>{children}</span>
    </label>
  );
}

export function Roadmap() {
  const c = useSelectedCareer()!;
  const s = useApp();
  const sid = workspaceSession(s);
  const external = s.meta?.assistant.external_available ?? false;
  const resp = s.roadmaps[c.code];
  const rm: RM = activeRoadmap(c, s.roadmaps);
  const done = useDone(rm);
  const toggleItem = useProgress((p) => p.toggle);
  const migrateV1 = useProgress((p) => p.migrateV1);
  const syncError = useProgress((p) => p.error);
  const signedIn = useAuth((a) => Boolean(a.user));
  const [phaseId, setPhaseId] = useState(rm.phases[0]?.id);
  const [pace, setPace] = useState<RoadmapPace>(rm.preferences.pace);
  const [hours, setHours] = useState(rm.preferences.weekly_hours);
  const [objective, setObjective] = useState(rm.preferences.using_defaults ? "" : rm.preferences.career_objective);
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState<"std" | "ai" | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    migrateV1(rm);
    setPhaseId((p) => (rm.phases.some((x) => x.id === p) ? p : rm.phases[0]?.id));
  }, [rm, migrateV1]);
  useEffect(() => {
    setPace(rm.preferences.pace);
    setHours(rm.preferences.weekly_hours);
  }, [c.code, rm.preferences.pace, rm.preferences.weekly_hours]);

  const all = useMemo(() => roadmapItemKeys(rm), [rm]);
  const doneN = all.filter((i) => done.has(i)).length;
  const pct = all.length ? Math.round((doneN / all.length) * 100) : 0;
  const phase = rm.phases.find((p) => p.id === phaseId) ?? rm.phases[0];
  const nextPhase = rm.phases.find((p) => phaseItems(p).some((i) => !done.has(i)));

  function toggle(id: string) {
    toggleItem(rm, id);
    s.bumpProgress();
  }

  async function update(kind: "std" | "ai") {
    if (!sid) return;
    setBusy(kind);
    setError(null);
    try {
      const opts = { pace, weekly_hours: hours, career_objective: objective.trim() };
      const r = kind === "std" ? await api.standardRoadmap(sid, c.code, opts) : await api.aiRoadmap(sid, c.code, consent, opts);
      s.setRoadmap(c.code, r);
      s.notify(r.mode === "gemini" ? "AI-personalised roadmap ready" : r.mode === "fallback" ? "Showing the standard roadmap" : "Roadmap updated");
    } catch (e) {
      if (e instanceof ApiError && e.code === "external_not_configured") setError("AI personalisation isn't configured on this server. The standard O*NET roadmap is available.");
      else setError(s.handleError(e));
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      <Summary
        kicker={`Roadmap · ${c.title}`}
        main={
          <>
            {pct}% complete · {doneN} of {all.length} items
          </>
        }
        meaning={
          <>
            {rm.phase_count} phases, {rm.estimated_duration.replace(" (estimate)", "")} at {rm.weekly_effort.replace(" (default)", "")}. {rm.mode === "gemini" ? "Personalised by Gemini from your redacted summary." : "Built from the O*NET requirements your resume doesn't show yet."}
          </>
        }
        actions={
          nextPhase ? (
            <button type="button" className="btn primary" onClick={() => setPhaseId(nextPhase.id)}>
              Continue phase {nextPhase.phase_number}
            </button>
          ) : (
            <span className="chip ev">All phases complete</span>
          )
        }
      />

      <p className="xs muted mt12 row gap6" role="status">
        <ListChecks size={13} aria-hidden="true" />
        {signedIn
          ? "Your ticks are saved to your account, so they come back when you reopen this career from My analyses."
          : "Your ticks are kept in this browser until you start over. Log in to keep them in your account."}
      </p>
      {syncError && (
        <div className="mt8">
          <Note tone="warn">{syncError}</Note>
        </div>
      )}
      <StatGrid label="Roadmap at a glance">
        <Stat icon={<ListChecks />} tone="ev" label="Progress" value={pct} unit="%" meter={{ value: doneN, max: all.length }} sub={`${doneN} of ${all.length} items done`} />
        <Stat icon={<Layers />} tone="accent" label="Phases" value={rm.phase_count} sub={rm.mode_label} />
        <Stat icon={<CalendarClock />} tone="sky" label="Estimated duration" value={rm.estimated_duration.replace(/\s*\((estimate|default)\)/, "")} text sub="Estimate at your chosen pace" />
        <Stat icon={<Timer />} tone="violet" label="Weekly effort" value={rm.weekly_effort.replace(/\s*\((estimate|default)\)/, "")} text sub="Adjust below" />
      </StatGrid>

      <div className="mt32">
        <PageHead
          crumb={
            <>
              {c.title} <span className="code">{c.code}</span>
            </>
          }
          title="Your roadmap"
          sub={rm.objective}
        />
      </div>

      <section className="prefs" aria-label="Roadmap preferences">
        <div className="field">
          <span className="label" id="pace-l">
            Pace
          </span>
          <Seg
            label="Pace"
            value={pace}
            onChange={setPace}
            options={[
              { v: "relaxed", label: "Relaxed" },
              { v: "balanced", label: "Balanced" },
              { v: "intensive", label: "Intensive" },
            ]}
          />
        </div>
        <div className="field">
          <label htmlFor="hours" className="row spread">
            <span>Hours per week</span>
            <span className="num">{hours} h</span>
          </label>
          <input id="hours" type="range" min={2} max={40} step={1} value={hours} onChange={(e) => setHours(Number(e.target.value))} />
        </div>
        <div className="field">
          <label htmlFor="obj">Career objective</label>
          <input id="obj" className="input" value={objective} maxLength={140} placeholder={`e.g. Move into a ${c.title.replace(/s$/, "")} role within 6 months`} onChange={(e) => setObjective(e.target.value)} />
        </div>
        <div className="row gap8 wrap">
          <button type="button" className="btn" onClick={() => update("std")} disabled={!!busy}>
            {busy === "std" ? <Spinner label="Updating" /> : <RefreshCw size={15} aria-hidden="true" />} Update standard roadmap
          </button>
          <button type="button" className="btn primary" onClick={() => update("ai")} disabled={!!busy || !consent || !external} title={!external ? "AI personalisation isn't configured on this server" : undefined}>
            {busy === "ai" ? <Spinner label="Personalising" /> : <Sparkles size={15} aria-hidden="true" />} Personalise with Gemini
          </button>
        </div>
      </section>
      <div className="mt12">
        {external ? (
          <label className="check">
            <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
            <span>I consent to sending a redacted analysis summary (skills and career goals, excluding contact details) to Google Gemini for AI personalisation.</span>
          </label>
        ) : (
          <p className="xs muted">AI personalisation is not configured on this server, so the standard O*NET-based roadmap is used.</p>
        )}
      </div>
      {resp?.mode === "fallback" && (
        <div className="mt12">
          <Note tone="warn">{resp.notice}</Note>
        </div>
      )}
      {error && (
        <div className="mt12">
          <Note tone="err">{error}</Note>
        </div>
      )}
      {rm.data_note && (
        <div className="mt12">
          <Note tone="plain">{rm.data_note}</Note>
        </div>
      )}

      <div className="phase-tabs" role="tablist" aria-label="Roadmap phases">
        {rm.phases.map((p) => {
          const ids = phaseItems(p);
          const d = ids.filter((i) => done.has(i)).length;
          return (
            <button key={p.id} type="button" role="tab" aria-selected={p.id === phase.id} className="phase-tab" onClick={() => setPhaseId(p.id)}>
              <span className="k">
                <span>
                  Phase {p.phase_number} · {p.estimated_effort.split(" · ")[0].replace(" (est.)", "")}
                </span>
                <span>
                  {d}/{ids.length}
                </span>
              </span>
              <span className="t">{p.title}</span>
              <span className="bar ev mt4" aria-hidden="true">
                <i style={{ width: `${(d / ids.length) * 100}%` }} />
              </span>
            </button>
          );
        })}
      </div>

      {phase && (
        <div className="phase-body" role="tabpanel" aria-label={`Phase ${phase.phase_number}`}>
          <section>
            <h2>
              Phase {phase.phase_number} · {phase.title}
            </h2>
            <p className="small mt8">{phase.objective}</p>
            <p className="small mt8 muted">
              <b style={{ color: "var(--ink2)" }}>Why it matters:</b> {phase.why_it_matters}
            </p>
            <h4 className="mt24">Topics</h4>
            <div className="col gap12 mt8">
              {phase.topics.map((t) => (
                <Check key={t.id} id={itemKey(phase, "topic", t.title)} done={done} toggle={toggle} ev>
                  <span className="row gap8 wrap">
                    {t.title} <span className={`prio ${t.priority}`}>{t.priority === "core" ? "Core" : "Supporting"}</span>
                  </span>
                  <span className="xs muted" style={{ display: "block", textDecoration: "none" }}>
                    {t.rationale}
                  </span>
                </Check>
              ))}
            </div>
            {phase.tools.length > 0 && (
              <>
                <h4 className="mt24">Tools to practise</h4>
                <div className="row gap8 wrap mt8">
                  {phase.tools.map((t) => (
                    <span key={t} className="tag">
                      {t}
                    </span>
                  ))}
                </div>
              </>
            )}
          </section>

          <section>
            <h4>Actions</h4>
            <div className="col gap12 mt8">
              {phase.actions.map((t) => (
                <Check key={t.id} id={itemKey(phase, "action", t.text)} done={done} toggle={toggle} ev>
                  {t.text}
                </Check>
              ))}
            </div>
            {phase.resources.length > 0 && (
              <>
                <h4 className="mt24">Resources</h4>
                <ul className="col gap8 mt8 small">
                  {phase.resources.map((r) => (
                    <li key={r.title + r.search_term} className="row gap8">
                      {r.url ? (
                        <a href={r.url} target="_blank" rel="noopener noreferrer" className="link">
                          {r.title} <ExternalLink size={13} aria-hidden="true" />
                        </a>
                      ) : (
                        <>
                          <Search size={13} aria-hidden="true" className="faint" />
                          <span>
                            Search: “{r.search_term}”
                          </span>
                        </>
                      )}
                    </li>
                  ))}
                </ul>
              </>
            )}
          </section>

          <aside>
            {phase.practical_exercises.map((e) => (
              <div key={e.id} className="ex-card">
                <div className="row spread gap12" style={{ alignItems: "flex-start" }}>
                  <span className="xs b muted">Practical exercise</span>
                  <label className="check ev">
                    <input type="checkbox" checked={done.has(itemKey(phase, "exercise", e.title))} onChange={() => toggle(itemKey(phase, "exercise", e.title))} aria-label={`Mark exercise “${e.title}” complete`} />
                  </label>
                </div>
                <h3 className="mt4">{e.title}</h3>
                <p className="small mt8">{e.description}</p>
                {e.safety_note && (
                  <div className="mt12">
                    <Note tone="warn" icon={<TriangleAlert className="ico" aria-hidden="true" />}>
                      {e.safety_note}
                    </Note>
                  </div>
                )}
                <hr className="hr mt12" />
                <h4 className="mt12 small">Deliverable</h4>
                <p className="small mt4">{phase.deliverable}</p>
              </div>
            ))}
            <div className="ms-card">
              <Check id={itemKey(phase, "milestone", phase.milestone || phase.title)} done={done} toggle={toggle} ev>
                <span className="xs b muted" style={{ display: "block" }}>
                  Milestone
                </span>
                {phase.milestone}
              </Check>
            </div>
            <p className="xs faint mt12">
              {rm.qualification_notice} {rm.disclaimer}
            </p>
          </aside>
        </div>
      )}
    </>
  );
}
