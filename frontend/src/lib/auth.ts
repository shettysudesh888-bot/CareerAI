// Local accounts and saved analysis history. Guests never call any of this.
import { create } from "zustand";
import { ApiError } from "./api";
import type { Analysis, ExtractResponse } from "./types";

export interface User { id: number; email: string; name: string; created: number }
export interface SavedCareer { title: string; score: number | null; strength: string | null }
export interface SavedAnalysis {
  id: number; created: number; source_label: string; top_title: string | null; top_score: number | null;
  careers: SavedCareer[]; quality_score: number | null; quality_max: number | null; location: string | null;
}
export type OpenedAnalysis = Analysis & { source: ExtractResponse["source"] | null; saved_at: number; history_id: number; text?: string };
export interface AccountInfo {
  user: User; saved_analyses: number; first_saved: number | null; last_saved: number | null; roadmaps_with_progress: number;
  active_sign_ins: number; max_saved: number; storage: string;
}
export type AccountPage = "history" | "account" | null;

const TOKEN_KEY = "careerai.auth";

function readToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}
function writeToken(t: string | null) {
  try {
    if (t) localStorage.setItem(TOKEN_KEY, t);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* storage blocked: the user stays signed in until the tab closes */
  }
}

async function call<T>(path: string, init: RequestInit = {}, token: string | null = useAuth.getState().token): Promise<T> {
  const headers: Record<string, string> = { ...(init.headers as Record<string, string>) };
  if (init.body) headers["Content-Type"] = "application/json";
  if (token) headers.Authorization = `Bearer ${token}`;
  let res: Response;
  try {
    res = await fetch(path, { ...init, headers });
  } catch {
    throw new ApiError("network", "Cannot reach the CareerAI server. Check that it is running (START_CAREERAI.bat) and try again.");
  }
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401 && token) useAuth.getState().signedOut();
    throw new ApiError(body?.error?.code ?? `http_${res.status}`, body?.error?.message ?? `The server returned an error (HTTP ${res.status}).`, res.status);
  }
  return body as T;
}

export const authApi = {
  signup: (name: string, email: string, password: string) =>
    call<{ token: string; user: User }>("/api/auth/signup", { method: "POST", body: JSON.stringify({ name, email, password }) }, null),
  login: (email: string, password: string) =>
    call<{ token: string; user: User }>("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }, null),
  logout: () => call<{ ok: boolean }>("/api/auth/logout", { method: "POST" }),
  me: () => call<{ user: User }>("/api/auth/me"),
  history: () => call<{ analyses: SavedAnalysis[] }>("/api/history"),
  save: (session_id: string) => call<{ id: number; saved: boolean }>("/api/history", { method: "POST", body: JSON.stringify({ session_id }) }),
  open: (id: number) => call<OpenedAnalysis>(`/api/history/${id}/open`, { method: "POST" }),
  remove: (id: number) => call<{ deleted: boolean }>(`/api/history/${id}`, { method: "DELETE" }),
  account: () => call<AccountInfo>("/api/auth/account"),
  updateProfile: (name: string) => call<{ user: User }>("/api/auth/profile", { method: "POST", body: JSON.stringify({ name }) }),
  changePassword: (current_password: string, new_password: string) =>
    call<{ token: string; user: User }>("/api/auth/password", { method: "POST", body: JSON.stringify({ current_password, new_password }) }),
  deleteAccount: (password: string, confirm: string) =>
    call<{ deleted: boolean }>("/api/auth/delete-account", { method: "POST", body: JSON.stringify({ password, confirm }) }),
  exportData: () => call<Record<string, unknown>>("/api/auth/export"),
  progress: () => call<{ progress: Record<string, string[]> }>("/api/progress"),
  saveProgress: (roadmap: string, done: string[]) => call<{ roadmap: string; done: string[] }>("/api/progress", { method: "POST", body: JSON.stringify({ roadmap, done }) }),
};

interface AuthState {
  token: string | null;
  user: User | null;
  checking: boolean;
  dialog: "login" | "signup" | null;
  /** Account pages shown instead of the app: "My analyses" or "Account settings". */
  page: AccountPage;
  signedIn: (token: string, user: User) => void;
  signedOut: () => void;
  setUser: (user: User) => void;
  openDialog: (d: "login" | "signup" | null) => void;
  showHistory: (b: boolean) => void;
  showAccount: (b: boolean) => void;
  restore: () => Promise<void>;
  logout: () => Promise<void>;
}

export const useAuth = create<AuthState>((set, get) => ({
  token: readToken(),
  user: null,
  checking: Boolean(readToken()),
  dialog: null,
  page: null,
  signedIn: (token, user) => {
    writeToken(token);
    set({ token, user, checking: false, dialog: null });
  },
  signedOut: () => {
    writeToken(null);
    set({ token: null, user: null, checking: false, page: null });
  },
  setUser: (user) => set({ user }),
  openDialog: (dialog) => set({ dialog }),
  showHistory: (b) => set({ page: b ? "history" : null }),
  showAccount: (b) => set({ page: b ? "account" : null }),
  restore: async () => {
    if (!get().token) return set({ checking: false });
    try {
      const { user } = await authApi.me();
      set({ user, checking: false });
    } catch (e) {
      // Keep the token on a network error so a server restart does not sign the user out.
      if (e instanceof ApiError && e.code === "network") set({ checking: false });
      else get().signedOut();
    }
  },
  logout: async () => {
    try {
      await authApi.logout();
    } catch {
      /* the token is dropped locally either way */
    }
    get().signedOut();
  },
}));
