// Test helpers: a fake CareerAI backend built from CareerAI_Frontend_Reference/SAMPLE_API_RESPONSES.json
// (copied to ./fixtures), plus a render helper that starts every test from a clean app state.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "../App";
import { useAuth } from "../lib/auth";
import { useProgress } from "../lib/progress";
import { resetRouterForTests } from "../lib/router";
import { useApp } from "../lib/store";
import type { Analysis, ExtractResponse, Health, Jobs, Meta, RoadmapResponse, Validation } from "../lib/types";
import raw from "./fixtures/sample_api_responses.json";

interface Persona {
  extract_and_validation: ExtractResponse;
  analysis: Analysis;
  jobs?: Jobs;
  standard_roadmap?: RoadmapResponse;
}
interface Samples {
  health: Health;
  meta: Meta;
  validation_cases: Record<"reject_cover_letter" | "review_recipe" | "reject_empty_or_short", Validation>;
  cs_fresher: Persona;
  experienced_developer: Persona;
  error_responses: Record<string, { error: { code: string; message: string } }>;
}

export const samples = raw as unknown as Samples;
export const fresher = samples.cs_fresher;
export const SESSION = fresher.analysis.session_id;

/** A deep copy, so a test can't change the shared fixture for the next one. */
const copy = <T,>(v: T): T => JSON.parse(JSON.stringify(v)) as T;

export const extractWith = (validation: Validation, text = fresher.extract_and_validation.text): ExtractResponse => ({
  ...copy(fresher.extract_and_validation),
  text,
  validation: copy(validation),
});

export interface Call {
  method: string;
  path: string;
  body: unknown;
}

type Reply = { status: number; body: unknown } | "network";

/** Routes and recorded calls of the fake backend. Tests change the `next*` fields to steer it. */
export class FakeServer {
  calls: Call[] = [];
  nextExtract: ExtractResponse | Reply = copy(fresher.extract_and_validation);
  nextRevalidate: Validation = copy(fresher.extract_and_validation.validation);
  nextAnalysis: Reply | null = null;
  analysis: Analysis = copy(fresher.analysis);
  /** The session id that GET /api/session/{id}/analysis knows about; anything else is a 404. */
  liveSession: string | null = SESSION;
  workspace: { target_careers: Record<string, unknown>; active_roadmaps: Record<string, unknown> } = { target_careers: {}, active_roadmaps: {} };
  nextJd: Reply = { status: 404, body: { error: { code: "not_found", message: "No JD mock" } } };

  callsTo(method: string, path: string | RegExp) {
    return this.calls.filter((c) => c.method === method && (typeof path === "string" ? c.path === path : path.test(c.path)));
  }

  private err(name: string, status: number): Reply {
    return { status, body: samples.error_responses[name] };
  }

  handle(method: string, path: string, body: unknown): Reply {
    const url = new URL(path, "http://localhost");
    const p = url.pathname;
    if (method === "GET" && p === "/api/health") return { status: 200, body: { ...samples.health, ready: true } };
    if (method === "GET" && p === "/api/meta") return { status: 200, body: samples.meta };

    if (method === "POST" && (p === "/api/resume/upload" || p === "/api/resume/text")) {
      const r = this.nextExtract;
      if (r === "network" || (typeof r === "object" && "status" in r)) return r;
      return { status: 200, body: r };
    }
    if (method === "POST" && p === "/api/resume/validate") {
      const b = body as { session_id: string; text: string };
      return { status: 200, body: { session_id: b.session_id, text: b.text, warnings: [], validation: this.nextRevalidate } };
    }
    if (method === "POST" && p === "/api/analyze") {
      if (this.nextAnalysis) return this.nextAnalysis;
      const b = body as { confirm_review: boolean; preferences: Analysis["preferences"] };
      const d = (this.nextExtract as ExtractResponse).validation?.decision;
      const latest = this.calls.filter((c) => c.path === "/api/resume/validate").length ? this.nextRevalidate.decision : d;
      if (latest === "REJECT") return this.err("422_resume_rejected", 422);
      if (latest === "REVIEW" && !b.confirm_review) return this.err("409_confirmation_required", 409);
      // Like the real backend, the analysis echoes the preferences it was given.
      return { status: 200, body: { ...this.analysis, preferences: b.preferences } };
    }
    const sess = p.match(/^\/api\/session\/([^/]+)(\/analysis)?$/);
    if (sess && method === "GET" && sess[2]) {
      return decodeURIComponent(sess[1]) === this.liveSession ? { status: 200, body: this.analysis } : this.err("404_session_not_found", 404);
    }
    if (sess && method === "DELETE") {
      this.liveSession = null;
      return { status: 200, body: { deleted: true } };
    }
    if (method === "POST" && p === "/api/jobs") {
      const b = body as { code: string; location: string; country: string };
      const career = this.analysis.careers.find((c) => c.code === b.code) ?? this.analysis.careers[0];
      const keywords = [career.title, ...career.sample_job_titles].slice(0, 4);
      const where = b.location ? `${b.location}, India` : "India";
      const jobs: Jobs = {
        keywords,
        location: b.location,
        country: b.country,
        notice: fresher.jobs!.notice,
        searches: keywords.map((k) => ({
          keyword: k,
          linkedin: `https://www.linkedin.com/jobs/search/?keywords=${encodeURIComponent(k)}&location=${encodeURIComponent(where)}`,
          indeed: `https://in.indeed.com/jobs?q=${encodeURIComponent(k)}&l=${encodeURIComponent(b.location || "India")}`,
        })),
      };
      return { status: 200, body: jobs };
    }
    const ws = p.match(/^\/api\/session\/([^/]+)\/workspace$/);
    if (ws && method === "GET") {
      return decodeURIComponent(ws[1]) === this.liveSession ? { status: 200, body: this.workspace } : this.err("404_session_not_found", 404);
    }
    if (method === "POST" && p === "/api/jd-match") return this.nextJd;
    if (method === "POST" && p === "/api/roadmap/standard") return { status: 200, body: fresher.standard_roadmap };
    return { status: 404, body: { error: { code: "not_found", message: `No mock for ${method} ${p}` } } };
  }

  fetch = async (input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> => {
    const path = typeof input === "string" ? input : input instanceof URL ? input.pathname + input.search : input.url;
    const method = (init.method ?? "GET").toUpperCase();
    let body: unknown = init.body;
    if (typeof init.body === "string") body = JSON.parse(init.body);
    this.calls.push({ method, path, body });
    const r = this.handle(method, path, body);
    if (r === "network") throw new TypeError("Failed to fetch");
    return new Response(JSON.stringify(r.body), { status: r.status, headers: { "content-type": "application/json" } });
  };
}

export let server: FakeServer;

/** jsdom lacks these browser APIs; the app calls them on navigation and in the assistant panel. */
function stubBrowserApis() {
  window.scrollTo = vi.fn() as unknown as typeof window.scrollTo;
  Element.prototype.scrollIntoView = vi.fn();
}

export function resetEverything() {
  useApp.getState().reset();
  useApp.setState({ meta: null, serverDown: false });
  sessionStorage.clear();
  localStorage.clear();
  // Every test starts on the home page with no account and no ticks from the test before.
  window.history.replaceState(null, "", "/");
  resetRouterForTests();
  useProgress.setState({ owner: "guest", done: {}, error: null, syncing: false });
  useAuth.setState({ token: null, user: null, checking: false, page: null, dialog: null });
  stubBrowserApis();
  server = new FakeServer();
  vi.stubGlobal("fetch", vi.fn(server.fetch));
}

export function renderApp() {
  const user = userEvent.setup();
  const utils = render(<App />);
  return { user, ...utils };
}

/** Clicks through the home page to the upload/paste screen. */
export async function startAsGuest(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("button", { name: /continue as guest/i }));
  await screen.findByRole("heading", { name: "Add your resume" });
}

/** Puts the app straight into the workspace with the sample analysis loaded (skips the upload flow). */
export function loadWorkspace(prefs: Partial<Analysis["preferences"]> = {}) {
  const a = { ...server.analysis, preferences: { ...server.analysis.preferences, country: "in", location: "", ...prefs } };
  server.analysis = a;
  useApp.getState().setExtract(fresher.extract_and_validation);
  useApp.getState().setAnalysis(a);
}
