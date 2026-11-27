import {
  BookOpen, Briefcase, ClipboardCheck, Clock, PenLine, Columns3, Download, FileCheck, FileText, Layers, LayoutGrid, Menu, MessageCircle, Plus, Route, Target, Trash2, X,
} from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { AccountMenu } from "../account/AccountMenu";
import { Brand, Spinner } from "../components/ui";
import { api, saveBlob } from "../lib/api";
import { careerBadge, isTarget, shortTitle, STAGE_LABEL } from "../lib/format";
import { percentDone, useProgress } from "../lib/progress";
import { activeRoadmap, allCareers, useApp, useSelectedCareer, type View, workspaceSession } from "../lib/store";

const NAV: { grp: string; items: { v: View; label: string; icon: typeof LayoutGrid }[] }[] = [
  {
    grp: "Analysis",
    items: [
      { v: "overview", label: "Overview", icon: LayoutGrid },
      { v: "skills", label: "Skills & evidence", icon: Layers },
      { v: "review", label: "Resume review", icon: FileCheck },
      { v: "roadmap", label: "Roadmap", icon: Route },
      { v: "compare", label: "Compare careers", icon: Columns3 },
      { v: "jobs", label: "Job search", icon: Briefcase },
    ],
  },
  {
    grp: "Explore",
    items: [
      { v: "jdmatch", label: "Job description match", icon: ClipboardCheck },
      { v: "target", label: "Target career", icon: Target },
    ],
  },
  { grp: "Reference", items: [{ v: "methodology", label: "Methodology", icon: BookOpen }] },
];

function useMinutesLeft() {
  const at = useApp((s) => s.analysisAt);
  const ttl = useApp((s) => s.meta?.limits.session_ttl_minutes ?? 60);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 30_000);
    return () => clearInterval(t);
  }, []);
  if (!at) return ttl;
  return Math.max(0, Math.round(ttl - (now - at) / 60_000));
}

export function Shell({ children }: { children: ReactNode }) {
  const s = useApp();
  const sid = workspaceSession(s);
  const career = useSelectedCareer();
  const careers = allCareers(s);
  const [open, setOpen] = useState(false);
  const [dl, setDl] = useState<null | "full" | "summary">(null);
  const minutes = useMinutesLeft();
  const sideRef = useRef<HTMLElement>(null);
  const menuBtn = useRef<HTMLButtonElement>(null);

  // Phone/tablet menu: move focus in, keep Tab inside, close on Escape and return focus to the menu button.
  useEffect(() => {
    if (!open) return;
    const side = sideRef.current;
    const focusables = () =>
      Array.from(side?.querySelectorAll<HTMLElement>('button:not([disabled]), a[href], [tabindex]:not([tabindex="-1"])') ?? []).filter((el) => el.offsetParent !== null);
    focusables()[0]?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        setOpen(false);
        return;
      }
      if (e.key !== "Tab") return;
      const list = focusables();
      if (!list.length) return;
      const first = list[0];
      const last = list[list.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      menuBtn.current?.focus();
    };
  }, [open]);

  const progress = useProgress((p) => p.done);
  const pct: number | null = career ? percentDone(activeRoadmap(career, s.roadmaps), progress) : null;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement;
      if (e.key === "/" && !["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName) && !el.isContentEditable) {
        e.preventDefault();
        s.openAssistant();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [s]);

  async function download(layout: "full" | "summary") {
    if (!sid || dl) return;
    setDl(layout);
    try {
      saveBlob(await api.report(sid, career?.code, layout), layout === "summary" ? "CareerAI_Summary.pdf" : "CareerAI_Report.pdf");
      s.notify(layout === "summary" ? "One-page summary downloaded" : "Full report downloaded");
    } catch (e) {
      s.notify(s.handleError(e));
    } finally {
      setDl(null);
    }
  }

  const prefs = s.analysis?.preferences;
  const profileLine = [prefs?.experience_stage ? STAGE_LABEL[prefs.experience_stage] : null, prefs?.location || null].filter(Boolean).join(" · ");
  const words = s.analysis?.validation?.stats.words;

  const go = (v: View) => {
    s.go(v);
    setOpen(false);
  };

  return (
    <div className="app">
      <a href="#main" className="skip">
        Skip to content
      </a>
      <aside ref={sideRef} className={`side${open ? " open" : ""}`} aria-label="Workspace navigation" {...(open ? { role: "dialog", "aria-modal": true } : {})}>
        <div className="row spread">
          <Brand />
          <button type="button" className="icon-btn show-m menu-close" aria-label="Close menu" onClick={() => setOpen(false)} style={{ display: open ? undefined : "none" }}>
            <X className="ico" />
          </button>
        </div>
        <div className="profile">
          <div className="t">Your analysis</div>
          <div className="s">{profileLine || "No preferences set"}</div>
          <div className="s">
            {s.source?.type === "pasted" ? "Resume pasted" : s.source?.filename ?? "Resume"}
            {words ? ` · ${words.toLocaleString()} words` : ""}
          </div>
        </div>
        <nav className="nav">
          {NAV.map((g) => (
            <div key={g.grp}>
              <div className="grp">{g.grp}</div>
              {g.items.map((it) => (
                <button key={it.v} type="button" aria-current={s.view === it.v ? "page" : undefined} onClick={() => go(it.v)}>
                  <it.icon className="ico" aria-hidden="true" />
                  {it.label}
                  {it.v === "roadmap" && pct != null && pct > 0 && <span className="cnt">{pct}%</span>}
                  {it.v === "target" && Object.keys(s.targets).length > 0 && <span className="cnt">{Object.keys(s.targets).length}</span>}
                </button>
              ))}
            </div>
          ))}
        </nav>
        <div className="foot">
          <AccountMenu side onNavigate={() => setOpen(false)} />
          <button type="button" className="ask" onClick={() => s.openAssistant()}>
            <MessageCircle className="ico" aria-hidden="true" /> Ask the assistant <span className="kbd" aria-hidden="true">/</span>
          </button>
          <span className="row gap8">
            <Clock className="ico" aria-hidden="true" size={14} /> Session clears after {minutes > 0 ? `${minutes} min` : "a short while"} without activity
          </span>
          <button type="button" className="foot-btn" onClick={() => (setOpen(false), s.startEdit())}>
            <PenLine className="ico" aria-hidden="true" size={14} /> Edit resume &amp; analyse again
          </button>
          <button type="button" className="foot-btn" onClick={() => s.setStartOver(true)}>
            <Trash2 className="ico" aria-hidden="true" size={14} /> Clear session & start over
          </button>
        </div>
      </aside>
      {open && <div className="scrim show-m" style={{ zIndex: 44 }} onClick={() => setOpen(false)} aria-hidden="true" />}

      <div className="main">
        <header className="top">
          <button ref={menuBtn} type="button" className="icon-btn menu-btn" aria-label="Open menu" aria-expanded={open} onClick={() => setOpen(true)}>
            <Menu className="ico" />
          </button>
          <div className="switch" role="tablist" aria-label="Career being viewed">
            <span className="lbl" aria-hidden="true">
              Viewing
            </span>
            {careers.map((c) => (
              <button
                key={c.code}
                type="button"
                role="tab"
                aria-selected={career?.code === c.code}
                className={`sw${isTarget(c) ? " tgt" : ""}`}
                onClick={() => s.select(c.code)}
                title={c.title}
              >
                <span className="t">
                  <span className="rk" aria-hidden="true">
                    {isTarget(c) ? <Target size={14} /> : c.rank}
                  </span>
                  <span className="ttl">{shortTitle(c.title)}</span>
                </span>
                <span className="c">{careerBadge(c)}</span>
              </button>
            ))}
            <button type="button" className="sw add" onClick={() => go("target")}>
              <span className="t">
                <Plus size={15} aria-hidden="true" /> {Object.keys(s.targets).length ? "Add another" : "Add target career"}
              </span>
            </button>
          </div>
          <div className="right">
            <button
              type="button"
              className="btn primary"
              onClick={() => download("summary")}
              disabled={dl !== null}
              aria-label="Download one-page PDF summary"
              title="One page: match score, top careers and skill gaps"
            >
              {dl === "summary" ? <Spinner label="Preparing summary" /> : <FileText size={16} aria-hidden="true" />}
              <span className="lbl-d">Summary PDF</span>
            </button>
            <button
              type="button"
              className="btn"
              onClick={() => download("full")}
              disabled={dl !== null}
              aria-label="Download full PDF report"
              title="Full report with evidence, skills, roadmap and comparison"
            >
              {dl === "full" ? <Spinner label="Preparing report" /> : <Download size={16} aria-hidden="true" />}
              <span className="lbl-d">Full report</span>
            </button>
          </div>
        </header>
        {s.analysis?.notices.fixture && (
          <div className="banner warn" role="status">
            Test data: the loaded catalog is the TEST FIXTURE, not O*NET. Run the O*NET setup to build the real index.
          </div>
        )}
        <main id="main" className="content" tabIndex={-1}>
          {children}
        </main>
      </div>

      <nav className="tabbar" aria-label="Sections">
        {[
          { v: "overview" as View, label: "Overview", icon: LayoutGrid },
          { v: "skills" as View, label: "Skills", icon: Layers },
          { v: "roadmap" as View, label: "Roadmap", icon: Route },
          { v: "jobs" as View, label: "Jobs", icon: Briefcase },
        ].map((t) => (
          <button key={t.v} type="button" aria-current={s.view === t.v ? "page" : undefined} onClick={() => go(t.v)}>
            <t.icon className="ico" aria-hidden="true" />
            {t.label}
          </button>
        ))}
        <button type="button" onClick={() => s.openAssistant()}>
          <MessageCircle className="ico" aria-hidden="true" />
          Assistant
        </button>
      </nav>
    </div>
  );
}
