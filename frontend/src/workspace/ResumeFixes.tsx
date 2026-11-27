import { Check, Copy, Flame, KeyRound, ListChecks, PenLine, Target, Wrench } from "lucide-react";
import { useMemo, useState } from "react";
import { Note, Stat, StatGrid, WithPlaceholders } from "../components/ui";
import { CATEGORY, cos, shortTitle } from "../lib/format";
import { careerFixes, type KeywordFix, type LineReason } from "../lib/fixes";
import { useApp, useSelectedCareer } from "../lib/store";
import "../styles/fixes.css";

function Reason({ r, career }: { r: LineReason; career: string }) {
  if (r.kind === "wording")
    return (
      <div className="fx-reason">
        <span className="fx-tag t-violet">
          <PenLine size={13} aria-hidden="true" /> Stronger wording
        </span>
        <div className="fx-sugg">
          <WithPlaceholders text={r.rewrite.suggestion} />
        </div>
        <p className="xs muted">{r.rewrite.why.join(" ")}</p>
      </div>
    );
  if (r.kind === "task")
    return (
      <div className="fx-reason">
        <span className="fx-tag t-accent">
          <Target size={13} aria-hidden="true" /> Loose task match <span className="num">{cos(r.similarity)}</span>
        </span>
        <p className="small">
          Closest {career} task: <i>“{r.task}”</i>
        </p>
        <p className="xs muted">If this work involved that task, describe it in those terms: what you did, with which tools, and the result.</p>
      </div>
    );
  return (
    <div className="fx-reason">
      <span className="fx-tag t-nc">
        <KeyRound size={13} aria-hidden="true" /> Almost shows {r.skill}
        {r.similarity != null && <span className="num">{cos(r.similarity)}</span>}
      </span>
      <p className="xs muted">
        This line is close to the {CATEGORY[r.category as keyof typeof CATEGORY]?.toLowerCase() ?? "skill"} “{r.skill}” but not close enough to confirm it. If it is true, name it or show it more directly here.
      </p>
    </div>
  );
}

function Keywords({ items, empty }: { items: KeywordFix[]; empty: string }) {
  if (!items.length) return <p className="small muted">{empty}</p>;
  return (
    <ul className="fx-kws">
      {items.map((k) => (
        <li key={k.name} className="fx-kw">
          <span>{k.name}</span>
          {k.in_demand && <span className="fx-badge dem">In demand</span>}
          {k.hot && !k.in_demand && (
            <span className="fx-badge hot">
              <Flame size={11} aria-hidden="true" /> Hot
            </span>
          )}
          {k.importance != null && (
            <span className="fx-imp" title="O*NET importance, 1 to 5">
              {k.importance.toFixed(1)}
            </span>
          )}
        </li>
      ))}
    </ul>
  );
}

export function ResumeFixes() {
  const a = useApp((s) => s.analysis)!;
  const notify = useApp((s) => s.notify);
  const c = useSelectedCareer();
  const [copied, setCopied] = useState<string | null>(null);
  const fx = useMemo(() => (c ? careerFixes(c, a) : null), [c, a]);
  if (!c || !fx) return null;

  async function copy(list: KeywordFix[], key: string) {
    try {
      await navigator.clipboard.writeText(list.map((k) => k.name).join(", "));
      setCopied(key);
      notify("Copied. Add only the ones that are true for you.");
      setTimeout(() => setCopied(null), 2000);
    } catch {
      notify("Copy isn't available in this browser. Select the text instead.");
    }
  }

  const title = shortTitle(c.title);

  return (
    <section id="career-fixes" className="sec" aria-labelledby="fx-title">
      <div className="sec-title">
        <h2 id="fx-title">Fixes for each career</h2>
        <span className="small muted">For the career selected at the top. Switch careers there to see their fixes.</span>
      </div>

      <StatGrid label={`Resume fixes for ${title}`}>
        <Stat icon={<ListChecks />} tone="violet" label="Lines to rewrite" value={fx.lines.length} sub="Lines this match relies on" />
        <Stat icon={<Wrench />} tone="nf" label="Tools not named" value={fx.tools.length} sub="Software listed for this career" />
        <Stat icon={<KeyRound />} tone="nc" label="Skills not shown" value={fx.skills.length} sub={fx.fromAi ? "From the role analysis" : "O*NET skills and knowledge"} />
      </StatGrid>

      <div className="fx-grid mt24">
        <div className="panel pad">
          <h3>Lines to rewrite</h3>
          <p className="small muted mt4">Sentences from your resume that {title} leans on but that only partly show it.</p>
          {fx.lines.length === 0 ? (
            <Note tone="ok">No weak lines for this career. Its matches already rest on clear statements.</Note>
          ) : (
            <ol className="fx-lines">
              {fx.lines.map((l) => (
                <li key={l.line} className="fx-line">
                  <div className="fx-orig">
                    <span className="xs b muted">Your line</span>
                    {l.line}
                  </div>
                  {l.reasons.map((r, i) => (
                    <Reason key={i} r={r} career={title} />
                  ))}
                </li>
              ))}
            </ol>
          )}
        </div>

        <div className="panel pad">
          <h3>Missing keywords</h3>
          <p className="small muted mt4">Add a keyword only where it is true. Not found means it isn't in your resume, not that you lack it.</p>

          {!fx.fromAi && (
            <div className="mt16">
              <div className="row spread gap8">
                <h4 className="small b">Tools and software to name</h4>
                {fx.tools.length > 0 && (
                  <button type="button" className="btn sm" onClick={() => copy(fx.tools, "tools")}>
                    {copied === "tools" ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />}
                    {copied === "tools" ? "Copied" : "Copy"}
                  </button>
                )}
              </div>
              <div className="mt8">
                <Keywords items={fx.tools} empty="Every listed tool for this career already appears in your resume." />
              </div>
            </div>
          )}

          <div className="mt16">
            <div className="row spread gap8">
              <h4 className="small b">{fx.fromAi ? "Skills to develop or show" : "Skills and knowledge to show"}</h4>
              {fx.skills.length > 0 && (
                <button type="button" className="btn sm" onClick={() => copy(fx.skills, "skills")}>
                  {copied === "skills" ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />}
                  {copied === "skills" ? "Copied" : "Copy"}
                </button>
              )}
            </div>
            <p className="xs muted mt4">
              {fx.fromAi
                ? "From the analysis of this emerging role. Show them through what you did, not as a bare list."
                : "Show these through what you did, for example a bullet that demonstrates the skill. Numbers are O*NET importance (1 to 5)."}
            </p>
            <div className="mt8">
              <Keywords items={fx.skills} empty="Your wording already shows the skills listed for this career." />
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
