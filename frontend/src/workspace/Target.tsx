import { ExternalLink, Route, Search, Sparkles, Target as TargetIcon, Trash2 } from "lucide-react";
import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { Chip, Modal, Note, PageHead, Spinner, Summary } from "../components/ui";
import { api } from "../lib/api";
import { careerBadge, shortTitle } from "../lib/format";
import { useApp, workspaceSession } from "../lib/store";
import type { Career, OccupationSearch } from "../lib/types";

const EXAMPLES = ["Data Analyst", "Registered Nurse", "UX Designer", "Prompt Engineer", "Financial Analyst", "Sustainability Consultant"];

function CustomAnalysis({ c }: { c: Career }) {
  const ca = c.custom_analysis;
  if (!ca) return null;
  const lists: [string, string[]][] = [
    ["Responsibilities", ca.responsibilities],
    ["Skills your resume already shows", ca.evidenced_skills],
    ["Transferable skills", ca.transferable_skills],
    ["Skills to develop", ca.skills_to_develop],
    ["Typical tools", ca.typical_tools],
    ["Preparation priorities", ca.preparation_priorities],
    ["Next actions", ca.next_actions],
  ];
  return (
    <div className="mt16">
      <Note tone="info" icon={<Sparkles className="ico" aria-hidden="true" />}>
        AI-generated guidance from a redacted summary of your analysis. Check important points against O*NET and trusted sources.
      </Note>
      {ca.overview && <p className="mt12">{ca.overview}</p>}
      {ca.regulated_notice && (
        <div className="mt12">
          <Note tone="warn">{ca.regulated_notice}</Note>
        </div>
      )}
      <div className="two mt16">
        {lists
          .filter(([, l]) => l?.length)
          .map(([t, l]) => (
            <div key={t}>
              <h4 className="small muted">{t}</h4>
              <ul className="bullets mt4">
                {l.slice(0, 8).map((x) => (
                  <li key={x}>{x}</li>
                ))}
              </ul>
            </div>
          ))}
      </div>
      {ca.education_experience && (
        <p className="small mt12">
          <b>Education and experience:</b> {ca.education_experience}
        </p>
      )}
      {ca.related_onet_note && <p className="xs muted mt8">{ca.related_onet_note}</p>}
    </div>
  );
}

export function Target() {
  const s = useApp();
  const sid = workspaceSession(s);
  const listId = useId();
  const [q, setQ] = useState("");
  const [opts, setOpts] = useState<OccupationSearch[]>([]);
  const [openList, setOpenList] = useState(false);
  const [active, setActive] = useState(-1);
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [clar, setClar] = useState<{ prompt: string; options: string[]; query: string } | null>(null);
  const [clarText, setClarText] = useState("");
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const external = s.meta?.assistant.external_available ?? false;
  const targets = Object.values(s.targets);
  const latest = targets[targets.length - 1];

  useEffect(() => {
    clearTimeout(timer.current);
    const t = q.trim();
    if (t.length < 2) {
      setOpts([]);
      return;
    }
    timer.current = setTimeout(async () => {
      try {
        const r = await api.occupations(t);
        setOpts(r.occupations.slice(0, 8));
        setActive(-1);
      } catch {
        setOpts([]);
      }
    }, 200);
    return () => clearTimeout(timer.current);
  }, [q]);

  async function run(opts: { query?: string; code?: string; clarification?: string }) {
    if (!sid || !s.analysis) return;
    setBusy(true);
    setErr(null);
    setOpenList(false);
    try {
      const r = await api.targetCareer(sid, { ...opts, consent_external: consent && external, preferences: s.analysis.preferences });
      if (r.status === "needs_clarification") {
        setClar({ prompt: r.clarification_prompt ?? "Which of these do you mean?", options: r.clarification_options ?? [], query: opts.query ?? q });
        setClarText("");
      } else if (r.career) {
        s.addTarget(r.career);
        setClar(null);
        setQ("");
        s.notify(`${shortTitle(r.career.title)} added. Switch careers from the bar at the top.`);
      }
    } catch (e) {
      setErr(s.handleError(e));
    } finally {
      setBusy(false);
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    if (active >= 0 && opts[active]) return run({ code: opts[active].code });
    const t = q.trim();
    if (!t) {
      setErr("Enter a career title, for example Data Analyst.");
      return;
    }
    run({ query: t });
  }

  function onKey(e: React.KeyboardEvent<HTMLInputElement>) {
    if (!openList || !opts.length) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((a) => Math.min(opts.length - 1, a + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => Math.max(-1, a - 1));
    } else if (e.key === "Escape") {
      setOpenList(false);
    }
  }

  const showList = openList && opts.length > 0 && !busy;

  return (
    <>
      <Summary
        kicker="Target career"
        main={targets.length ? <>{targets.length} target career{targets.length === 1 ? "" : "s"} added</> : <>Check any role against your resume</>}
        meaning={
          latest ? (
            <>
              Latest: <b>{shortTitle(latest.title)}</b>. Your resume shows {latest.requirements.evidenced} of {latest.requirements.listed} of its requirements. It now appears in the career bar with its own skills view and roadmap.
            </>
          ) : (
            <>Pick any O*NET occupation, or type a new or emerging role. CareerAI checks the same requirements against your resume and builds a roadmap for it.</>
          )
        }
        actions={
          latest ? (
            <button type="button" className="btn primary" onClick={() => (s.select(latest.code), s.go("roadmap"))}>
              <Route size={16} aria-hidden="true" /> Open its roadmap
            </button>
          ) : undefined
        }
      />

      <div className="mt32">
        <PageHead title="Explore a target career" sub="Targets are not ranked. They show how your resume lines up with a role you choose." />
      </div>

      <form onSubmit={submit} className="panel pad" style={{ maxWidth: 760 }} aria-busy={busy}>
        <label className="label" htmlFor="tgt-q">
          Career title
        </label>
        <div className="search-box mt4">
          <div className="row gap8">
            <input
              id="tgt-q"
              className="input grow"
              value={q}
              autoComplete="off"
              role="combobox"
              aria-expanded={showList}
              aria-controls={listId}
              aria-autocomplete="list"
              aria-activedescendant={active >= 0 ? `${listId}-${active}` : undefined}
              placeholder="For example, Data Analyst"
              maxLength={120}
              onChange={(e) => {
                setQ(e.target.value);
                setOpenList(true);
                setErr(null);
              }}
              onFocus={() => setOpenList(true)}
              onBlur={() => setTimeout(() => setOpenList(false), 150)}
              onKeyDown={onKey}
            />
            <button type="submit" className="btn primary" disabled={busy}>
              {busy ? <Spinner label="Analysing career" /> : <Search size={16} aria-hidden="true" />} Analyse
            </button>
          </div>
          {showList && (
            <div className="suggest" role="listbox" id={listId} aria-label="Matching O*NET occupations">
              {opts.map((o, i) => (
                <div
                  key={o.code}
                  id={`${listId}-${i}`}
                  role="option"
                  aria-selected={i === active}
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => run({ code: o.code })}
                >
                  <span className="b">
                    {o.title} <span className="code xs">{o.code}</span>
                  </span>
                  <span className="xs muted clamp2">{o.description}</span>
                </div>
              ))}
              <div role="option" aria-selected={false} onMouseDown={(e) => e.preventDefault()} onClick={() => run({ query: q.trim() })}>
                <span className="small">
                  Search “{q.trim()}” as a custom career
                </span>
              </div>
            </div>
          )}
        </div>

        <div className="examples mt12" aria-label="Examples">
          {EXAMPLES.map((x) => (
            <button key={x} type="button" onClick={() => setQ(x)}>
              {x}
            </button>
          ))}
        </div>

        <hr className="hr mt16" />
        {external ? (
          <label className="check mt12">
            <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
            <span>
              <b>Use Gemini for roles O*NET does not cover.</b>{" "}
              <span className="small muted">Sends a redacted summary of your analysis (no resume text, names or contact details) to Google Gemini. Off by default.</span>
            </span>
          </label>
        ) : (
          <p className="small muted mt12">
            External AI is not configured on this server, so roles without an O*NET match use the closest O*NET occupation instead.
          </p>
        )}

        {err && (
          <div className="mt12">
            <Note tone="err">{err}</Note>
          </div>
        )}
      </form>

      {targets.length > 0 && (
        <section className="sec" aria-labelledby="tgt-list">
          <div className="sec-title">
            <h2 id="tgt-list">Your target careers</h2>
          </div>
          <div className="col gap16">
            {targets.map((c) => (
              <article key={c.code} className="panel pad">
                <div className="row spread gap12 wrap" style={{ alignItems: "flex-start" }}>
                  <div>
                    <h3>{c.title}</h3>
                    <div className="row gap8 wrap mt4">
                      <Chip tone={c.match_type === "custom_ai" ? "ac" : "out"}>{careerBadge(c)}</Chip>
                      {c.source_label && <span className="xs muted">{c.source_label}</span>}
                    </div>
                  </div>
                  <div className="row gap8">
                    <button type="button" className="btn sm" onClick={() => (s.select(c.code), s.go("skills"))}>
                      Skills
                    </button>
                    <button type="button" className="btn sm" onClick={() => (s.select(c.code), s.go("roadmap"))}>
                      <Route size={14} aria-hidden="true" /> Roadmap
                    </button>
                    <button type="button" className="icon-btn" aria-label={`Remove ${c.title}`} onClick={() => s.removeTarget(c.code)}>
                      <Trash2 className="ico" />
                    </button>
                  </div>
                </div>
                <p className="mt8 clamp2">{c.description}</p>
                <p className="small mt8">
                  <b>{c.requirements.evidenced}</b> of {c.requirements.listed} requirements shown in your resume
                  {c.job_zone ? ` · Job Zone ${c.job_zone.zone} of 5` : ""}
                </p>
                {c.related_onet && (
                  <p className="small mt8">
                    Closest O*NET occupation:{" "}
                    <a className="link" href={c.related_onet.onet_url} target="_blank" rel="noopener noreferrer">
                      {c.related_onet.title} <ExternalLink size={12} aria-hidden="true" />
                    </a>
                  </p>
                )}
                {c.ai_notice && (
                  <div className="mt12">
                    <Note tone="warn">{c.ai_notice}</Note>
                  </div>
                )}
                <CustomAnalysis c={c} />
              </article>
            ))}
          </div>
        </section>
      )}

      {targets.length === 0 && !busy && (
        <div className="row gap8 mt24 small muted">
          <TargetIcon size={16} aria-hidden="true" /> Added careers appear here and in the career bar at the top.
        </div>
      )}

      <Modal open={!!clar} onOpenChange={(b) => !b && setClar(null)} title="Which role do you mean?" description={clar?.prompt}>
        {clar && (
          <div className="mt16">
            <div className="col gap8">
              {clar.options.map((o) => (
                <button key={o} type="button" className="btn" style={{ justifyContent: "flex-start" }} disabled={busy} onClick={() => run({ query: clar.query, clarification: o })}>
                  {o}
                </button>
              ))}
            </div>
            <form
              className="mt16"
              onSubmit={(e) => {
                e.preventDefault();
                if (clarText.trim()) run({ query: clar.query, clarification: clarText.trim() });
              }}
            >
              <label className="label" htmlFor="clar-text">
                Or describe it in your own words
              </label>
              <div className="row gap8 mt4">
                <input id="clar-text" className="input grow" value={clarText} onChange={(e) => setClarText(e.target.value)} maxLength={160} />
                <button type="submit" className="btn primary" disabled={busy || !clarText.trim()}>
                  {busy ? <Spinner label="Analysing" /> : "Continue"}
                </button>
              </div>
            </form>
          </div>
        )}
      </Modal>
    </>
  );
}
