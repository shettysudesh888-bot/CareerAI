import { create } from "zustand";
import { ApiError } from "./api";
import { clearGuestProgress } from "./progress";
import type { JdMatch } from "./jd";
import type { Analysis, Career, ExtractResponse, Meta, Preferences, RoadmapResponse, Validation } from "./types";

export type FlowStep = "resume" | "check" | "prefs" | "analyzing";
export type View = "overview" | "skills" | "review" | "roadmap" | "compare" | "jobs" | "jdmatch" | "target" | "methodology";
export const VIEWS: View[] = ["overview", "skills", "review", "roadmap", "compare", "jobs", "jdmatch", "target", "methodology"];
/** "flow" = home / upload / check / preferences / analysing; "results" = the workspace. */
export type Screen = "flow" | "results";

export const DEFAULT_PREFS: Preferences = {
  location: "",
  country: "in",
  experience_stage: "",
  interests: "",
  use_interests_for_ranking: false,
};

const SESSION_KEY = "careerai.session";

export function rememberSession(id: string | null) {
  try {
    if (id) sessionStorage.setItem(SESSION_KEY, id);
    else sessionStorage.removeItem(SESSION_KEY);
  } catch {
    /* sessionStorage unavailable: a reload starts over, which is safe */
  }
}
export function rememberedSession(): string | null {
  try {
    return sessionStorage.getItem(SESSION_KEY);
  } catch {
    return null;
  }
}

interface State {
  step: FlowStep;
  /** Past the home page (the upload/paste screen is showing). */
  started: boolean;
  screen: Screen;
  /** Editing the resume of a finished analysis to analyse it again; the results stay until the new analysis lands. */
  editing: boolean;
  /** Pasted job description and its comparison. Memory only, cleared on start over and log out. */
  jdText: string;
  jdResult: JdMatch | null;
  sessionId: string | null;
  text: string;
  source: ExtractResponse["source"] | null;
  warnings: string[];
  validation: Validation | null;
  confirmReview: boolean;
  prefs: Preferences;
  analysis: Analysis | null;
  analysisAt: number | null;
  selected: string | null;
  targets: Record<string, Career>;
  roadmaps: Record<string, RoadmapResponse>;
  view: View;
  assistantOpen: boolean;
  assistantSeed: string | null;
  startOverOpen: boolean;
  sessionExpired: boolean;
  serverDown: boolean;
  meta: Meta | null;
  toast: string | null;
  progressTick: number;

  bumpProgress: () => void;
  setStep: (s: FlowStep) => void;
  setStarted: (b: boolean) => void;
  setScreen: (s: Screen) => void;
  startEdit: () => void;
  backToResults: () => void;
  setJd: (text: string, result?: JdMatch | null) => void;
  restoreWorkspace: (targets: Record<string, Career>, roadmaps: Record<string, RoadmapResponse>) => void;
  setExtract: (r: ExtractResponse) => void;
  setText: (t: string) => void;
  setValidation: (v: Validation, text?: string, warnings?: string[]) => void;
  setConfirmReview: (b: boolean) => void;
  setPrefs: (p: Partial<Preferences>) => void;
  setAnalysis: (a: Analysis) => void;
  select: (code: string) => void;
  addTarget: (c: Career) => void;
  removeTarget: (code: string) => void;
  setRoadmap: (code: string, r: RoadmapResponse) => void;
  go: (v: View) => void;
  openAssistant: (seed?: string) => void;
  closeAssistant: () => void;
  setStartOver: (b: boolean) => void;
  handleError: (e: unknown) => string;
  setServerDown: (b: boolean) => void;
  setMeta: (m: Meta) => void;
  notify: (t: string) => void;
  reset: () => void;
}

const blank = {
  step: "resume" as FlowStep,
  started: false,
  screen: "flow" as Screen,
  editing: false,
  jdText: "",
  jdResult: null as JdMatch | null,
  sessionId: null,
  text: "",
  source: null,
  warnings: [],
  validation: null,
  confirmReview: false,
  prefs: DEFAULT_PREFS,
  analysis: null,
  analysisAt: null,
  selected: null,
  targets: {},
  roadmaps: {},
  view: "overview" as View,
  assistantOpen: false,
  assistantSeed: null,
  startOverOpen: false,
  sessionExpired: false,
  toast: null,
  progressTick: 0,
};

let toastTimer: ReturnType<typeof setTimeout> | undefined;

export const useApp = create<State>((set, get) => ({
  ...blank,
  serverDown: false,
  meta: null,

  bumpProgress: () => set((s) => ({ progressTick: s.progressTick + 1 })),
  setStep: (step) => set({ step, screen: "flow", started: true }),
  setStarted: (started) => set({ started, step: "resume", screen: "flow" }),
  setScreen: (screen) => set({ screen }),
  startEdit: () => {
    const a = get().analysis;
    if (!a) return;
    // The draft keeps the analysed text and preferences; the analysis session stays untouched until "Analyse" is pressed.
    set({ editing: true, screen: "flow", step: "check", started: true, sessionId: a.session_id, validation: a.validation ?? get().validation,
          confirmReview: false, prefs: { ...DEFAULT_PREFS, ...a.preferences, country: "in" } });
  },
  backToResults: () => {
    const a = get().analysis;
    if (!a) return;
    set({ editing: false, screen: "results", sessionId: a.session_id, step: "resume" });
  },
  setJd: (jdText, result) => set((s) => ({ jdText, jdResult: result === undefined ? s.jdResult : result })),
  restoreWorkspace: (targets, roadmaps) => set((s) => ({ targets: { ...targets, ...s.targets }, roadmaps: { ...roadmaps, ...s.roadmaps } })),
  setExtract: (r) => {
    // While re-analysing, the finished analysis stays the one a reload restores.
    if (!get().analysis) rememberSession(r.session_id);
    set({ sessionId: r.session_id, text: r.text, source: r.source, warnings: r.warnings, validation: r.validation, confirmReview: false, step: "check",
          started: true, screen: "flow" });
  },
  setText: (text) => set({ text }),
  setValidation: (validation, text, warnings) =>
    set((s) => ({ validation, text: text ?? s.text, warnings: warnings ?? s.warnings, confirmReview: false })),
  setConfirmReview: (confirmReview) => set({ confirmReview }),
  setPrefs: (p) => set((s) => ({ prefs: { ...s.prefs, ...p } })),
  setAnalysis: (a) => {
    rememberSession(a.session_id);
    const prev = get().analysis;
    set({
      analysis: a, analysisAt: Date.now(), selected: a.careers[0]?.code ?? null, targets: {}, roadmaps: {}, view: "overview", sessionId: a.session_id,
      validation: a.validation ?? get().validation, screen: "results", editing: false, step: "resume", started: true,
      prefs: { ...DEFAULT_PREFS, ...a.preferences, country: "in" },
      // a different resume makes an earlier job-description comparison stale
      ...(prev && prev.session_id !== a.session_id ? { jdResult: null } : {}),
    });
  },
  select: (selected) => set({ selected }),
  addTarget: (c) => set((s) => ({ targets: { ...s.targets, [c.code]: c }, selected: c.code })),
  removeTarget: (code) =>
    set((s) => {
      const t = { ...s.targets };
      delete t[code];
      return { targets: t, selected: s.selected === code ? s.analysis?.careers[0]?.code ?? null : s.selected };
    }),
  setRoadmap: (code, r) => set((s) => ({ roadmaps: { ...s.roadmaps, [code]: r } })),
  go: (view) => {
    set({ view });
    if (typeof window !== "undefined") window.scrollTo({ top: 0 });
  },
  openAssistant: (seed) => set({ assistantOpen: true, assistantSeed: seed ?? null }),
  closeAssistant: () => set({ assistantOpen: false, assistantSeed: null }),
  setStartOver: (startOverOpen) => set({ startOverOpen }),
  handleError: (e) => {
    if (e instanceof ApiError) {
      if (e.code === "network") set({ serverDown: true });
      if (e.code === "session_not_found") set({ sessionExpired: true });
      return e.message;
    }
    return "Something went wrong. Please try again.";
  },
  setServerDown: (serverDown) => set({ serverDown }),
  setMeta: (meta) => set({ meta }),
  notify: (toast) => {
    clearTimeout(toastTimer);
    set({ toast });
    toastTimer = setTimeout(() => set({ toast: null }), 2600);
  },
  reset: () => {
    rememberSession(null);
    // Guest roadmap ticks are cleared with the session. Signed-in progress lives in the account and is kept.
    clearGuestProgress();
    set({ ...blank });
  },
}));

/** All careers the user can switch between: the top 3 plus any analysed target careers. */
export function allCareers(s: Pick<State, "analysis" | "targets">): Career[] {
  return [...(s.analysis?.careers ?? []), ...Object.values(s.targets)];
}
export function useSelectedCareer(): Career | null {
  return useApp((s) => {
    const list = allCareers(s);
    return list.find((c) => c.code === s.selected) ?? list[0] ?? null;
  });
}
export function activeRoadmap(c: Career, roadmaps: Record<string, RoadmapResponse>) {
  return roadmaps[c.code]?.roadmap ?? c.roadmap;
}

/** The session behind the workspace: the analysed one, even while a re-analysis draft is open. */
export function workspaceSession(s: Pick<State, "analysis" | "sessionId">): string | null {
  return s.analysis?.session_id ?? s.sessionId;
}
