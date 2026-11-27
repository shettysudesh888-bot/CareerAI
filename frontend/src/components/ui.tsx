import * as RDialog from "@radix-ui/react-dialog";
import { CircleAlert, CircleCheck, Info, TriangleAlert, X } from "lucide-react";
import type { ReactNode } from "react";
import { cos, STATUS, STRENGTH } from "../lib/format";
import type { Requirement, TaskMatch } from "../lib/types";

export function Brand({ onClick }: { onClick?: () => void }) {
  const inner = (
    <>
      <span className="mark" aria-hidden="true" />
      <span className="wordmark">CareerAI</span>
    </>
  );
  return onClick ? (
    <button type="button" className="brand" onClick={onClick} aria-label="CareerAI home">
      {inner}
    </button>
  ) : (
    <span className="brand">{inner}</span>
  );
}

export function Spinner({ large, label }: { large?: boolean; label?: string }) {
  return <span className={`spinner${large ? " lg" : ""}`} role="status" aria-label={label ?? "Loading"} />;
}

export function Chip({ tone, children, dot }: { tone: "ev" | "nc" | "nf" | "err" | "ac" | "out"; children: ReactNode; dot?: boolean }) {
  return (
    <span className={`chip ${tone}`}>
      {dot && <span className="dot" aria-hidden="true" />}
      {children}
    </span>
  );
}

export function StatusChip({ status }: { status: Requirement["status"] }) {
  const s = STATUS[status];
  return (
    <Chip tone={s.tone} dot>
      {s.label}
    </Chip>
  );
}

export function StrengthChip({ strength }: { strength: string }) {
  const s = STRENGTH[strength] ?? STRENGTH.unknown;
  return (
    <Chip tone={s.tone} dot>
      {s.label}
    </Chip>
  );
}

export function Note({ tone = "info", children, icon }: { tone?: "info" | "warn" | "err" | "ok" | "plain"; children: ReactNode; icon?: ReactNode }) {
  const I = tone === "err" ? CircleAlert : tone === "warn" ? TriangleAlert : tone === "ok" ? CircleCheck : Info;
  return (
    <div className={`note ${tone}`} role={tone === "err" ? "alert" : undefined}>
      {icon ?? <I className="ico" aria-hidden="true" />}
      <div className="grow">{children}</div>
    </div>
  );
}

export function Bar({ value, max = 1, tone, label }: { value: number; max?: number; tone?: "ev"; label?: string }) {
  const pct = max > 0 ? Math.max(0, Math.min(100, (value / max) * 100)) : 0;
  return (
    <div className={`bar${tone ? " " + tone : ""}`} role="progressbar" aria-valuemin={0} aria-valuemax={max} aria-valuenow={value} aria-label={label}>
      <i style={{ width: `${pct}%` }} />
    </div>
  );
}

/** The signature "evidence bridge": resume sentence <-> O*NET task, cosine in the middle. */
export function Bridge({ m, occupation, compact, rightLabel }: { m: TaskMatch; occupation?: string; compact?: boolean; rightLabel?: string }) {
  const related = (m.strength ?? (m.similarity >= 0.5 ? "close" : "related")) === "related";
  return (
    <div className={`bridge${compact ? " compact" : ""}${related ? " related" : ""}`}>
      <div className="res">
        <span className="who">Your resume</span>
        {m.resume_text}
      </div>
      <div className="mid">
        <b title="Cosine similarity between the two sentences (MiniLM). Not a probability.">{cos(m.similarity)}</b>
        <span className="kind">{related ? "Related" : "Close match"}</span>
      </div>
      <div className="task">
        <span className="who">{rightLabel ?? `O*NET task${occupation ? ` · ${occupation}` : ""}`}</span>
        {m.onet_task}
      </div>
    </div>
  );
}

export function Seg<T extends string>({ value, options, onChange, label }: { value: T; options: { v: T; label: ReactNode }[]; onChange: (v: T) => void; label: string }) {
  return (
    <div className="seg" role="group" aria-label={label}>
      {options.map((o) => (
        <button key={o.v} type="button" aria-pressed={value === o.v} onClick={() => onChange(o.v)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Modal({ open, onOpenChange, title, children, description }: { open: boolean; onOpenChange: (b: boolean) => void; title: string; description?: ReactNode; children: ReactNode }) {
  return (
    <RDialog.Root open={open} onOpenChange={onOpenChange}>
      <RDialog.Portal>
        <RDialog.Overlay className="scrim" />
        <RDialog.Content className="dialog" aria-describedby={description ? "dlg-desc" : undefined}>
          <div className="row spread gap12" style={{ alignItems: "flex-start" }}>
            <RDialog.Title asChild>
              <h2>{title}</h2>
            </RDialog.Title>
            <RDialog.Close className="icon-btn" aria-label="Close dialog">
              <X className="ico" />
            </RDialog.Close>
          </div>
          {description && (
            <RDialog.Description asChild>
              <p id="dlg-desc" className="mt8">
                {description}
              </p>
            </RDialog.Description>
          )}
          {children}
        </RDialog.Content>
      </RDialog.Portal>
    </RDialog.Root>
  );
}

export function Empty({ icon, title, children, err }: { icon: ReactNode; title: string; children?: ReactNode; err?: boolean }) {
  return (
    <div className="center-state">
      <div className="state-card">
        <div className={`state-icon${err ? " err" : ""}`}>{icon}</div>
        <h2>{title}</h2>
        {children}
      </div>
    </div>
  );
}

export function PageHead({ crumb, title, sub, right }: { crumb?: ReactNode; title: string; sub?: ReactNode; right?: ReactNode }) {
  return (
    <div className="pagehead">
      <div className="grow">
        {crumb && <div className="crumb">{crumb}</div>}
        <h1>{title}</h1>
        {sub && <p className="sub">{sub}</p>}
      </div>
      {right}
    </div>
  );
}

/** Every page leads with a summary strip: main result, what it means, one next action. */
export function Summary({ kicker, main, meaning, actions }: { kicker: string; main: ReactNode; meaning: ReactNode; actions?: ReactNode }) {
  return (
    <section className="summary" aria-label="Summary">
      <div>
        <div className="s-k">{kicker}</div>
        <div className="s-main">{main}</div>
      </div>
      <div className="s-mean">{meaning}</div>
      <div className="s-act">{actions}</div>
    </section>
  );
}

/** Renders roadmap/rewrite text with bracketed placeholders highlighted. */
export function WithPlaceholders({ text }: { text: string }) {
  const parts = text.split(/(\[(?:[^[\]]|\[[^\]]*\])*\])/g);
  return (
    <>
      {parts.map((p, i) =>
        p.startsWith("[") ? (
          <mark key={i} className="ph">
            {p}
          </mark>
        ) : (
          <span key={i}>{p}</span>
        ),
      )}
    </>
  );
}

export type Tone = "accent" | "ev" | "nc" | "nf" | "violet" | "sky";

/** KPI tile: coloured icon + label, the headline value in large type, optional meter and caption. */
export function Stat({ icon, tone = "accent", label, value, unit, sub, meter, text }: {
  icon: ReactNode; tone?: Tone; label: string; value: ReactNode; unit?: ReactNode; sub?: ReactNode;
  meter?: { value: number; max: number }; text?: boolean;
}) {
  return (
    <div className={`stat t-${tone}`}>
      <div className="stat-top">
        <span className="stat-ico" aria-hidden="true">{icon}</span>
        <span className="stat-label">{label}</span>
      </div>
      <div className={`stat-value${text ? " text" : ""}`}>
        {value}
        {unit != null && <small>{unit}</small>}
      </div>
      {meter && <Bar tone={tone === "ev" ? "ev" : undefined} value={meter.value} max={meter.max || 1} label={`${label}: ${meter.value} of ${meter.max}`} />}
      {sub && <div className="stat-sub">{sub}</div>}
    </div>
  );
}

export function StatGrid({ label, caption, children }: { label: string; caption?: ReactNode; children: ReactNode }) {
  return (
    <>
      {caption && <div className="stat-cap">{caption}</div>}
      <section className="stat-grid" aria-label={label}>
        {children}
      </section>
    </>
  );
}
