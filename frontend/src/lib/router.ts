// Page links: keeps the browser address bar in step with the app, so Back, Forward, refresh and bookmarks work.
//
// The stores stay the source of truth. Every state change is mirrored into the URL (pushState); Back/Forward
// (popstate) and the first load are translated back into store actions. Routes:
//   /                 home              /start         add your resume
//   /check            check the text    /preferences   preferences       /analyzing   (never restored; it can't resume)
//   /results/<view>?career=<code>       the workspace page and the career being viewed
//   /history          My analyses       /account       Account settings
// The FastAPI server (and Vite in development) answers every non-/api path with index.html, so these links reload fine.
import { useAuth } from "./auth";
import { allCareers, useApp, VIEWS, type View } from "./store";

export type Route =
  | { kind: "home" | "start" | "check" | "prefs" | "analyzing" | "history" | "account" }
  | { kind: "results"; view: View; career: string | null }
  | { kind: "unknown" };

const VIEW_TITLES: Record<View, string> = {
  overview: "Overview",
  skills: "Skills & evidence",
  review: "Resume review",
  roadmap: "Roadmap",
  compare: "Compare careers",
  jobs: "Job search",
  jdmatch: "Job description match",
  target: "Target career",
  methodology: "Methodology",
};

export function parseRoute(pathname: string, search = ""): Route {
  const p = pathname.replace(/\/+$/, "") || "/";
  const flow: Record<string, Route["kind"]> = { "/": "home", "/start": "start", "/check": "check", "/preferences": "prefs", "/analyzing": "analyzing", "/history": "history", "/account": "account" };
  if (flow[p]) return { kind: flow[p] } as Route;
  const m = p.match(/^\/results(?:\/([a-z]+))?$/);
  if (m) {
    const view = (VIEWS as string[]).includes(m[1] ?? "") ? (m[1] as View) : "overview";
    const career = new URLSearchParams(search).get("career");
    return { kind: "results", view, career: career || null };
  }
  return { kind: "unknown" };
}

/** The URL for the current state, or null when the address should stay as it is (session-expired screen). */
export function pathForState(): string | null {
  const a = useApp.getState();
  const u = useAuth.getState();
  if (u.page && u.user) return u.page === "history" ? "/history" : "/account";
  if (a.sessionExpired) return null;
  if (a.screen === "results" && a.analysis) {
    const top = a.analysis.careers[0]?.code;
    const q = a.selected && a.selected !== top ? `?career=${encodeURIComponent(a.selected)}` : "";
    return `/results/${a.view}${q}`;
  }
  switch (a.step) {
    case "check":
      return "/check";
    case "prefs":
      return "/preferences";
    case "analyzing":
      return "/analyzing";
    default:
      return a.started ? "/start" : "/";
  }
}

export function titleFor(path: string): string {
  const r = parseRoute(path.split("?")[0], path.includes("?") ? path.slice(path.indexOf("?")) : "");
  const t =
    r.kind === "results" ? VIEW_TITLES[r.view] :
    r.kind === "history" ? "My analyses" :
    r.kind === "account" ? "Account settings" :
    r.kind === "check" ? "Check the text" :
    r.kind === "prefs" ? "Preferences" :
    r.kind === "analyzing" ? "Analysing" :
    r.kind === "start" ? "Add your resume" : null;
  return t ? `${t} · CareerAI` : "CareerAI";
}

/** Puts the app on the page a URL names. Returns false when the URL can't be shown yet (data still loading). */
export function applyRoute(r: Route): boolean {
  const app = useApp.getState();
  const auth = useAuth.getState();
  if (r.kind !== "history" && r.kind !== "account" && auth.page) auth.showHistory(false);
  switch (r.kind) {
    case "history":
    case "account":
      if (auth.checking) return false;
      if (auth.user) {
        if (r.kind === "history") auth.showHistory(true);
        else auth.showAccount(true);
      } else if (!app.analysis) app.setStarted(false);
      return true;
    case "results": {
      if (!app.analysis) return false;
      useApp.setState({ screen: "results", editing: false, sessionId: app.analysis.session_id, step: "resume" });
      if (app.view !== r.view) useApp.setState({ view: r.view });
      const careers = allCareers(app);
      const code = r.career && careers.some((c) => c.code === r.career) ? r.career : careers[0]?.code ?? null;
      if (code && app.selected !== code) app.select(code);
      return true;
    }
    case "home":
    case "start":
      useApp.setState({ screen: "flow", step: "resume", started: r.kind === "start" });
      return true;
    case "check":
    case "prefs":
      if (!app.validation) {
        useApp.setState({ screen: "flow", step: "resume", started: true });
        return true;
      }
      // With finished results in memory this is the "edit and analyse again" draft; the results stay until then.
      useApp.setState({ screen: "flow", step: r.kind === "check" ? "check" : "prefs", started: true, editing: Boolean(app.analysis) });
      return true;
    case "analyzing":
      // An analysis can't be resumed from a link: show the results if there are any, else the step before.
      if (app.analysis) useApp.setState({ screen: "results" });
      else useApp.setState({ screen: "flow", step: app.validation ? "prefs" : "resume", started: true });
      return true;
    default:
      useApp.setState({ screen: app.analysis ? "results" : "flow", step: "resume", started: false });
      return true;
  }
}

let pending: Route | null = null;
let applying = false;
let started = false;
/** While a reload restores the analysis and its target careers, the URL's page waits (see releaseRoute). */
let held = false;

function sync() {
  if (applying || pending) return;
  const next = pathForState();
  if (next == null) return;
  const cur = window.location.pathname + window.location.search;
  if (next === cur) return;
  const curRoute = parseRoute(window.location.pathname);
  const nextRoute = parseRoute(next.split("?")[0]);
  // Results replace the "analysing" entry, and switching career on one page doesn't add Back steps.
  const replace = curRoute.kind === "analyzing" || (curRoute.kind === "results" && nextRoute.kind === "results" && curRoute.view === nextRoute.view);
  if (replace) window.history.replaceState(null, "", next);
  else window.history.pushState(null, "", next);
  document.title = titleFor(next);
  window.scrollTo({ top: 0 });
}

function tryPending() {
  // applyRoute changes the stores, which call back in here: ignore those nested calls.
  if (!pending || held || applying) return;
  const r = pending;
  applying = true;
  const ok = applyRoute(r);
  applying = false;
  if (ok) {
    pending = null;
    sync();
    // The address may already match (no push happened), so set the title here too.
    document.title = titleFor(window.location.pathname + window.location.search);
  }
}

/** Starts URL syncing. `restoring` = a remembered analysis is being fetched; the URL is applied once it arrives. */
export function startRouter(restoring: boolean): () => void {
  if (started) return () => undefined;
  started = true;
  try {
    window.history.scrollRestoration = "manual";
  } catch {
    /* older browsers */
  }
  const initial = parseRoute(window.location.pathname, window.location.search);
  const app = useApp.getState();
  if (app.analysis || app.validation) {
    // State was set before the first render: it wins, and the URL follows it.
    window.history.replaceState(null, "", pathForState() ?? "/");
  } else if (initial.kind === "results" && !restoring) {
    window.history.replaceState(null, "", "/");
  } else if (initial.kind === "check" || initial.kind === "prefs" || initial.kind === "analyzing") {
    // Nothing to check after a reload without a session: go back to adding a resume.
    if (!restoring) {
      applyRoute({ kind: "start" });
      window.history.replaceState(null, "", "/start");
    } else {
      pending = { kind: "results", view: "overview", career: null };
      held = true;
    }
  } else {
    pending = initial;
    held = restoring && initial.kind === "results";
  }
  tryPending();
  document.title = titleFor(window.location.pathname + window.location.search);

  const onPop = () => {
    pending = null;
    applying = true;
    const r = parseRoute(window.location.pathname, window.location.search);
    const ok = applyRoute(r);
    applying = false;
    if (!ok) {
      // e.g. a results link after Start over: there is nothing to show, go home
      applyRoute({ kind: "home" });
    }
    sync();
    document.title = titleFor(window.location.pathname + window.location.search);
    window.scrollTo({ top: 0 });
  };
  window.addEventListener("popstate", onPop);
  const u1 = useApp.subscribe(() => (pending ? tryPending() : sync()));
  const u2 = useAuth.subscribe(() => (pending ? tryPending() : sync()));
  return () => {
    window.removeEventListener("popstate", onPop);
    u1();
    u2();
    started = false;
    pending = null;
    held = false;
  };
}

/** Called when the remembered analysis could not be restored (expired): stop waiting for it. */
export function dropPendingRoute() {
  held = false;
  if (pending?.kind === "results") pending = null;
}

/** Called when a reload's analysis and workspace have been restored: show the page the URL names. */
export function releaseRoute() {
  held = false;
  tryPending();
}

/** Tests only. */
export function resetRouterForTests() {
  pending = null;
  applying = false;
  held = false;
}
