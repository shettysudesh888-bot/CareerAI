// Roadmap progress: which roadmap items the person has ticked.
//
// * Signed-in users: stored in their account on this computer (POST /api/progress), so it follows the account across
//   browsers and saved analyses, and two accounts in one browser never share ticks.
// * Guests: stored in this browser only (localStorage), and cleared by "Start over".
//
// Ticks are keyed by career and roadmap kind ("<O*NET code>|standard" or "|gemini"), and each item by phase number + item
// wording, so changing pace or weekly hours keeps the ticks, re-analysing the same resume keeps them, and a different plan
// never inherits ticks for items it doesn't contain. Only item keys are stored: never resume text or analysis content.
import { create } from "zustand";
import { authApi } from "./auth";
import type { Roadmap, RoadmapPhase } from "./types";

const GUEST_KEY = "careerai.progress.v2.guest";
const V1_KEY = "careerai.progress.v1";

export type Done = Record<string, string[]>;

export const roadmapKey = (rm: Pick<Roadmap, "career_code" | "mode">) => `${rm.career_code}|${rm.mode === "gemini" ? "gemini" : "standard"}`;

const slug = (t: string) =>
  t.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim().split(" ").slice(0, 10).join("-").slice(0, 70) || "item";

export type ItemKind = "topic" | "action" | "exercise" | "milestone";
export const itemKey = (p: RoadmapPhase, kind: ItemKind, text: string) => `${p.phase_number}:${kind}:${slug(text)}`;

/** Every tickable item of a roadmap with its key, in display order. */
export function phaseItems(p: RoadmapPhase): { key: string; legacy: string }[] {
  return [
    ...p.topics.map((t) => ({ key: itemKey(p, "topic", t.title), legacy: `${p.id}:${t.id}` })),
    ...p.actions.map((t) => ({ key: itemKey(p, "action", t.text), legacy: `${p.id}:${t.id}` })),
    ...p.practical_exercises.map((t) => ({ key: itemKey(p, "exercise", t.title), legacy: `${p.id}:${t.id}` })),
    { key: itemKey(p, "milestone", p.milestone || p.title), legacy: `${p.id}:milestone` },
  ];
}
export const roadmapItemKeys = (rm: Roadmap) => rm.phases.flatMap((p) => phaseItems(p).map((i) => i.key));

function readJson<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}
function writeGuest(d: Done) {
  try {
    localStorage.setItem(GUEST_KEY, JSON.stringify(d));
  } catch {
    /* storage unavailable (private mode): ticks last for this page only */
  }
}

/** Clears guest ticks (Start over). Account progress is never touched here. */
export function clearGuestProgress() {
  try {
    localStorage.removeItem(GUEST_KEY);
    localStorage.removeItem(V1_KEY);
  } catch {
    /* ignore */
  }
  const st = useProgress.getState();
  if (st.owner === "guest") useProgress.setState({ done: {} });
}

const timers = new Map<string, ReturnType<typeof setTimeout>>();

interface ProgressState {
  /** "guest" or "user:<id>" */
  owner: string;
  done: Done;
  syncing: boolean;
  error: string | null;
  /** Switch to a signed-in account (loads its ticks) or back to guest (null). */
  setOwner: (userId: number | null, opts?: { mergeGuest?: boolean }) => Promise<void>;
  toggle: (rm: Roadmap, key: string) => void;
  /** Carries ticks saved by the previous version (keyed by roadmap id) over to the new keys, once. Guests only. */
  migrateV1: (rm: Roadmap) => void;
}

export const useProgress = create<ProgressState>((set, get) => ({
  owner: "guest",
  done: readJson<Done>(GUEST_KEY, {}),
  syncing: false,
  error: null,

  setOwner: async (userId, opts) => {
    timers.forEach((t) => clearTimeout(t));
    timers.clear();
    if (userId == null) {
      set({ owner: "guest", done: readJson<Done>(GUEST_KEY, {}), error: null, syncing: false });
      return;
    }
    const owner = `user:${userId}`;
    // Never show the previous owner's ticks while the account's own ticks load.
    set({ owner, done: {}, syncing: true, error: null });
    try {
      const { progress } = await authApi.progress();
      if (get().owner !== owner) return;
      const merged: Done = { ...progress };
      if (opts?.mergeGuest) {
        // Ticks made as a guest in this tab just before logging in belong to this person: keep them.
        const guest = readJson<Done>(GUEST_KEY, {});
        for (const [k, ids] of Object.entries(guest)) {
          const u = Array.from(new Set([...(merged[k] ?? []), ...ids]));
          if (u.length !== (merged[k] ?? []).length) {
            merged[k] = u;
            void authApi.saveProgress(k, u).catch(() => undefined);
          }
        }
        writeGuest({});
      }
      set({ done: merged, syncing: false });
    } catch {
      if (get().owner === owner) set({ syncing: false, error: "Your saved roadmap progress couldn't be loaded. Ticks you make now are kept and saved when the server answers." });
    }
  },

  toggle: (rm, item) => {
    const k = roadmapKey(rm);
    const cur = new Set(get().done[k] ?? []);
    if (cur.has(item)) cur.delete(item);
    else cur.add(item);
    const done = { ...get().done, [k]: [...cur] };
    if (!cur.size) delete done[k];
    set({ done });
    if (get().owner === "guest") {
      writeGuest(done);
      return;
    }
    const owner = get().owner;
    clearTimeout(timers.get(k));
    timers.set(
      k,
      setTimeout(() => {
        timers.delete(k);
        if (useProgress.getState().owner !== owner) return;
        authApi
          .saveProgress(k, useProgress.getState().done[k] ?? [])
          .then(() => useProgress.getState().error && set({ error: null }))
          .catch(() => set({ error: "Couldn't save your latest tick to your account. It will be saved with your next change." }));
      }, 350),
    );
  },

  migrateV1: (rm) => {
    if (get().owner !== "guest") return;
    const v1 = readJson<Record<string, string[]>>(V1_KEY, {});
    const old = v1[rm.id];
    if (!old?.length) return;
    const map = new Map(rm.phases.flatMap((p) => phaseItems(p).map((i) => [i.legacy, i.key] as const)));
    const k = roadmapKey(rm);
    const ids = new Set(get().done[k] ?? []);
    old.forEach((o) => map.has(o) && ids.add(map.get(o)!));
    const done = { ...get().done, [k]: [...ids] };
    set({ done });
    writeGuest(done);
    delete v1[rm.id];
    try {
      if (Object.keys(v1).length) localStorage.setItem(V1_KEY, JSON.stringify(v1));
      else localStorage.removeItem(V1_KEY);
    } catch {
      /* ignore */
    }
  },
}));

/** Ticked item keys for one roadmap. */
export function useDone(rm: Roadmap): Set<string> {
  const list = useProgress((s) => s.done[roadmapKey(rm)]);
  return new Set(list ?? []);
}

/** Percentage of a roadmap's items ticked (only keys that exist in this roadmap count). */
export function percentDone(rm: Roadmap, done: Done): number | null {
  const all = roadmapItemKeys(rm);
  if (!all.length) return null;
  const set_ = new Set(done[roadmapKey(rm)] ?? []);
  return Math.round((all.filter((k) => set_.has(k)).length / all.length) * 100);
}
