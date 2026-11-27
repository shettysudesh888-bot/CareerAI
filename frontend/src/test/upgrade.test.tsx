// Tests for the complete upgrade: India job links, page links (Back/Forward/reload), account-specific roadmap
// progress, logout clean-up, edit & re-analyse, job-description match and account settings.
import { act, cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { useAuth, type User } from "../lib/auth";
import { indeedUrl, internshalaUrl, linkedinUrl, naukriUrl, resolveCity, searchTitle, titleKey } from "../lib/jobLinks";
import { itemKey, roadmapKey, useProgress } from "../lib/progress";
import { parseRoute, pathForState, titleFor } from "../lib/router";
import { logoutEverything } from "../lib/session";
import { rememberSession, useApp } from "../lib/store";
import type { JdMatch } from "../lib/jd";
import { fresher, loadWorkspace, renderApp, resetEverything, server, SESSION } from "./mockServer";

const [first, second] = fresher.analysis.careers;
const sideNav = () => within(screen.getByRole("complementary", { name: /workspace navigation/i }));
const summary = () => screen.getAllByRole("region", { name: "Summary" })[0];
async function renderWorkspace() {
  const r = renderApp();
  await screen.findByText("Your strongest match");
  return r;
}

/** A small in-test accounts backend: two users, bearer tokens, per-user roadmap progress. */
class Accounts {
  users: Record<string, User> = {
    "tok-1": { id: 1, email: "a@example.com", name: "Asha", created: 1_700_000_000 },
    "tok-2": { id: 2, email: "b@example.com", name: "Ben", created: 1_700_000_000 },
  };
  progress: Record<number, Record<string, string[]>> = { 1: {}, 2: {} };
  calls: { method: string; path: string; token: string | null; body: unknown }[] = [];
  deleted = false;

  fetch = async (input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> => {
    const path = typeof input === "string" ? input : input instanceof URL ? input.pathname : input.url;
    const method = (init.method ?? "GET").toUpperCase();
    const isAccount = /^\/api\/(auth|progress|history)/.test(path);
    if (!isAccount) return server.fetch(input, init);
    const auth = new Headers(init.headers).get("Authorization");
    const token = auth?.replace("Bearer ", "") ?? null;
    const body = typeof init.body === "string" ? JSON.parse(init.body) : undefined;
    this.calls.push({ method, path, token, body });
    const user = token ? this.users[token] : undefined;
    const json = (status: number, b: unknown) => new Response(JSON.stringify(b), { status, headers: { "content-type": "application/json" } });
    if (!user) return json(401, { error: { code: "not_signed_in", message: "Sign in" } });
    if (path === "/api/auth/me") return json(200, { user });
    if (path === "/api/auth/logout") return json(200, { ok: true });
    if (path === "/api/history" && method === "GET") return json(200, { analyses: [] });
    if (path === "/api/history" && method === "POST") return json(200, { id: 1, saved: false });
    if (path === "/api/progress" && method === "GET") return json(200, { progress: this.progress[user.id] });
    if (path === "/api/progress" && method === "POST") {
      const b = body as { roadmap: string; done: string[] };
      this.progress[user.id][b.roadmap] = b.done;
      return json(200, b);
    }
    if (path === "/api/auth/account")
      return json(200, { user, saved_analyses: 0, first_saved: null, last_saved: null, roadmaps_with_progress: 0, active_sign_ins: 1, max_saved: 50, storage: "This computer" });
    if (path === "/api/auth/profile") {
      user.name = (body as { name: string }).name;
      return json(200, { user });
    }
    if (path === "/api/auth/delete-account") {
      const b = body as { password: string; confirm: string };
      if (b.password !== "right-password") return json(403, { error: { code: "wrong_password", message: "That password is not right." } });
      this.deleted = true;
      return json(200, { deleted: true });
    }
    return json(404, { error: { code: "not_found", message: `No mock for ${method} ${path}` } });
  };
}
let accounts: Accounts;

beforeEach(() => {
  resetEverything();
  accounts = new Accounts();
  vi.stubGlobal("fetch", vi.fn(accounts.fetch));
});

function signIn(token: "tok-1" | "tok-2") {
  useAuth.getState().signedIn(token, { ...accounts.users[token] });
}

describe("India job-search links", () => {
  it("uses the selected Indian city, with the state, on LinkedIn and Indeed", () => {
    const pune = resolveCity("pune");
    expect(linkedinUrl("Data Analyst", pune, "any", "fulltime")).toContain("location=Pune%2C+Maharashtra%2C+India");
    expect(indeedUrl("Data Analyst", pune, "any", "fulltime")).toMatch(/^https:\/\/in\.indeed\.com\/jobs\?q=Data\+Analyst&l=Pune%2C\+Maharashtra/);
    expect(naukriUrl("Data Analyst", pune, "any", "fulltime")).toMatch(/^https:\/\/www\.naukri\.com\/data-analyst-jobs-in-pune\?k=Data\+Analyst&l=Pune/);
  });

  it("searches all of India when no city is chosen, and never another country", () => {
    for (const u of [linkedinUrl("Nurse", null, "any", "fulltime"), indeedUrl("Nurse", null, "any", "fulltime")]) expect(u).toMatch(/(location|l)=India/);
    expect(naukriUrl("Nurse", null, "any", "fulltime")).toBe("https://www.naukri.com/nurse-jobs?k=Nurse");
  });

  it("understands old and alternative city names and work from home", () => {
    expect(resolveCity("Bangalore")?.name).toBe("Bengaluru");
    expect(resolveCity("Gurgaon, India")?.name).toBe("Gurugram");
    expect(resolveCity("wfh")?.name).toBe("Remote");
    expect(resolveCity("Shillong")).toMatchObject({ name: "Shillong", li: "Shillong, India" });
    expect(resolveCity("  ")).toBeNull();
    const remote = resolveCity("Remote");
    expect(linkedinUrl("Designer", remote, "any", "fulltime")).toContain("f_WT=2");
    expect(naukriUrl("Designer", remote, "any", "fulltime")).toContain("wfhType=2");
  });

  it("applies fresher, experienced and internship filters", () => {
    expect(linkedinUrl("Tester", null, "fresher", "fulltime")).toContain("f_E=2");
    expect(linkedinUrl("Tester", null, "experienced", "fulltime")).toContain("f_E=3%2C4");
    expect(linkedinUrl("Tester", null, "any", "internship")).toMatch(/f_JT=I.*f_E=1/);
    expect(indeedUrl("Tester", null, "fresher", "fulltime")).toContain("explvl=entry_level");
    expect(indeedUrl("Tester", null, "any", "internship")).toContain("jt=internship");
    expect(naukriUrl("Tester", null, "fresher", "fulltime")).toContain("experience=0");
    expect(naukriUrl("Tester", null, "any", "internship")).toMatch(/tester-internship-jobs\?k=Tester\+internship/);
    expect(internshalaUrl("Web Developer", "internship")).toBe("https://internshala.com/internships/keywords-web%20developer/");
    expect(internshalaUrl("Web Developer", "fulltime")).toBe("https://internshala.com/jobs/keywords-web%20developer/");
  });

  it("treats singular and plural titles as the same search, and singularises O*NET titles", () => {
    expect(titleKey("Data Analytics Scientists")).toBe(titleKey("Data Analytic Scientist"));
    expect(searchTitle("Data Scientists")).toBe("Data Scientist");
    expect(searchTitle("Registered Nurses")).toBe("Registered Nurse");
    expect(searchTitle("Software Developers, Applications")).toBe("Software Developers, Applications");
  });
});

describe("page links: Back, Forward and refresh", () => {
  it("parses and titles every route", () => {
    expect(parseRoute("/results/jobs", "?career=15-1252.00")).toEqual({ kind: "results", view: "jobs", career: "15-1252.00" });
    expect(parseRoute("/results/nope")).toEqual({ kind: "results", view: "overview", career: null });
    expect(parseRoute("/account")).toEqual({ kind: "account" });
    expect(parseRoute("/what")).toEqual({ kind: "unknown" });
    expect(titleFor("/results/jdmatch")).toBe("Job description match · CareerAI");
  });

  it("puts each workspace page in the address bar, and Back returns to the previous page", async () => {
    loadWorkspace();
    const { user } = await renderWorkspace();
    expect(window.location.pathname).toBe("/results/overview");
    await user.click(sideNav().getByRole("button", { name: /job search/i }));
    expect(window.location.pathname).toBe("/results/jobs");
    expect(document.title).toBe("Job search · CareerAI");

    // Switching career on one page changes the link without adding a Back step.
    const len = window.history.length;
    await user.click(within(screen.getByRole("tablist", { name: /career being viewed/i })).getAllByRole("tab")[1]);
    expect(window.location.search).toBe(`?career=${encodeURIComponent(second.code)}`);
    expect(window.history.length).toBe(len);

    // Browser Back: the address changes first, then popstate fires.
    act(() => {
      window.history.replaceState(null, "", "/results/overview");
      window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(await screen.findByText(`At a glance · ${first.title}`)).toBeInTheDocument();
    expect(useApp.getState().view).toBe("overview");
  });

  it("a refresh on a deep link reopens the same page and career once the analysis is restored", async () => {
    rememberSession(SESSION);
    window.history.replaceState(null, "", `/results/roadmap?career=${encodeURIComponent(second.code)}`);
    renderApp();
    await waitFor(() => expect(summary()).toHaveTextContent(`Roadmap · ${second.title}`));
    expect(window.location.pathname + window.location.search).toBe(`/results/roadmap?career=${encodeURIComponent(second.code)}`);
    expect(pathForState()).toBe(`/results/roadmap?career=${encodeURIComponent(second.code)}`);
  });

  it("a results link with no analysis behind it goes to the home page", async () => {
    window.history.replaceState(null, "", "/results/jobs");
    renderApp();
    expect(await screen.findByRole("button", { name: /continue as guest/i })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/");
  });
});

describe("roadmap progress belongs to one account", () => {
  const rm = first.roadmap;
  const p1 = rm.phases[0];
  const k = roadmapKey(rm);
  const topic = itemKey(p1, "topic", p1.topics[0].title);

  it("saves a signed-in user's ticks to their account, and another account never sees them", async () => {
    signIn("tok-1");
    loadWorkspace();
    const { user } = await renderWorkspace();
    await waitFor(() => expect(useProgress.getState()).toMatchObject({ owner: "user:1", syncing: false }));
    await user.click(sideNav().getByRole("button", { name: /^roadmap/i }));
    await user.click(screen.getByRole("checkbox", { name: new RegExp(`^${rx(p1.topics[0].title)}`) }));
    await waitFor(() => expect(accounts.progress[1][k]).toEqual([topic]), { timeout: 2000 });
    expect(accounts.calls.filter((c) => c.path === "/api/progress" && c.method === "POST").every((c) => c.token === "tok-1")).toBe(true);
    // Nothing for this account is left in the browser's guest storage.
    expect(localStorage.getItem("careerai.progress.v2.guest") ?? "{}").toBe("{}");

    await act(() => logoutEverything());
    expect(useProgress.getState()).toMatchObject({ owner: "guest", done: {} });

    // A second person signs in on the same browser and opens the same career.
    cleanup();
    signIn("tok-2");
    loadWorkspace();
    const b = await renderWorkspace();
    await waitFor(() => expect(useProgress.getState()).toMatchObject({ owner: "user:2", syncing: false }));
    await b.user.click(sideNav().getByRole("button", { name: /^roadmap/i }));
    expect(screen.getByRole("checkbox", { name: new RegExp(`^${rx(p1.topics[0].title)}`) })).not.toBeChecked();
    expect(summary()).toHaveTextContent("0% complete");
  });

  it("brings an account's ticks back in a later session", async () => {
    accounts.progress[1][k] = [topic];
    signIn("tok-1");
    loadWorkspace();
    const { user } = await renderWorkspace();
    await user.click(sideNav().getByRole("button", { name: /^roadmap/i }));
    await waitFor(() => expect(screen.getByRole("checkbox", { name: new RegExp(`^${rx(p1.topics[0].title)}`) })).toBeChecked());
  });
});

describe("logging out clears private data from the browser tab", () => {
  it("removes the analysis, the job description, the server session and the account pages", async () => {
    signIn("tok-1");
    loadWorkspace();
    useApp.getState().setJd("A job description pasted by the user", null);
    rememberSession(SESSION);
    const { user } = await renderWorkspace();
    await waitFor(() => expect(useAuth.getState().user?.name).toBe("Asha"));
    await user.click(screen.getAllByRole("button", { name: "Log out" })[0]);
    expect(await screen.findByRole("button", { name: /continue as guest/i })).toBeInTheDocument();
    expect(useApp.getState()).toMatchObject({ analysis: null, sessionId: null, text: "", jdText: "", jdResult: null, targets: {} });
    expect(useAuth.getState()).toMatchObject({ user: null, token: null, page: null });
    expect(sessionStorage.getItem("careerai.session")).toBeNull();
    expect(localStorage.getItem("careerai.auth")).toBeNull();
    expect(server.callsTo("DELETE", `/api/session/${SESSION}`)).toHaveLength(1);
    expect(window.location.pathname).toBe("/");
  });
});

describe("edit resume and analyse again", () => {
  it("opens the text in the checker and 'Back to results' returns to the open analysis", async () => {
    loadWorkspace();
    const { user } = await renderWorkspace();
    await user.click(sideNav().getByRole("button", { name: /edit resume/i }));
    expect(await screen.findByRole("heading", { name: "Check the extracted text" })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/check");
    expect(screen.getByRole("textbox", { name: /resume text/i })).toHaveValue(fresher.extract_and_validation.text);
    await user.click(screen.getAllByRole("button", { name: /back to results/i })[0]);
    expect(await screen.findByText("Your strongest match")).toBeInTheDocument();
    expect(useApp.getState().analysis?.session_id).toBe(SESSION);
  });
});

const JD_RESULT: JdMatch = {
  title: "Junior Data Analyst",
  counts: { requirements: 4, shown: 1, partly: 1, related: 1, not_shown: 1, required_not_shown: 1, tools: 2, tools_shown: 1, strengths: 1 },
  tools: [
    { name: "Python", label: "Python", jd_text: "Python", status: "shown", resume_line: "Built a Python scraper" },
    { name: "Tableau", label: "Tableau", jd_text: "Tableau", status: "not_shown", resume_line: null },
  ],
  requirements: [
    { text: "Write Python scripts to clean data", section: "Requirements", priority: "required", status: "shown", similarity: 0.62, tools: ["Python"], evidence: { type: "named", text: "Built a Python scraper" } },
    { text: "Build dashboards in Tableau", section: "Requirements", priority: "required", status: "not_shown", similarity: 0.2, tools: ["Tableau"], evidence: null },
  ],
  experience: [{ resume_text: "Analysed survey data for a college project", jd_text: "Analyse business data", similarity: 0.55, strength: "close" }],
  years: { status: "not_stated", jd: [], resume_years: null, resume_line: null, note: "The ad doesn't state years of experience." },
  education: { status: "met", jd_lines: ["Bachelor's degree in a quantitative field"], resume_lines: ["B.Tech Computer Science"], required_level: "Bachelor's", resume_level: "Bachelor's", fields_required: [], fields_shown: [], note: "Your degree level meets the ad's minimum." },
  strengths: [{ name: "Communication", status: "shown", resume_text: "Presented findings to the department" }],
  improvements: [{ priority: "high", area: "Tableau", text: "If you have used Tableau, name it next to the work it was used for.", why: "The ad lists it as required." }],
  interview: [{ kind: "story", text: "Prepare a two-minute story about the Python scraper." }],
  method: "sentence_model",
  thresholds: { close: 0.5, related: 0.35 },
  dropped_statements: 0,
  notice: "This compares wording. It is not a hiring prediction.",
};

describe("job description match", () => {
  it("compares a pasted ad with the open resume and shows every section, with no score or probability", async () => {
    server.nextJd = { status: 200, body: JD_RESULT };
    loadWorkspace();
    const { user } = await renderWorkspace();
    await user.click(sideNav().getByRole("button", { name: /job description match/i }));
    const compare = screen.getByRole("button", { name: /compare with my resume/i });
    const box = screen.getByRole("textbox", { name: /job description/i });
    fireEvent.change(box, { target: { value: "too short" } });
    expect(compare).toBeDisabled();
    const ad = Array.from({ length: 45 }, (_, i) => `word${i}`).join(" ");
    fireEvent.change(box, { target: { value: ad } });
    await user.click(compare);

    for (const h of ["Skills shown in your resume", "Missing or not confirmed", "Relevant experience", "Education", "Transferable strengths", "Prioritised resume improvements", "Interview preparation"])
      expect(await screen.findByRole("heading", { name: h })).toBeInTheDocument();
    expect(server.callsTo("POST", "/api/jd-match")[0].body).toEqual({ session_id: SESSION, text: ad });
    expect(screen.getByText("Build dashboards in Tableau")).toBeInTheDocument();
    const page = document.querySelector(".page")!.textContent ?? "";
    // The only mention of scores is the disclaimer that there are none; no percentage or chance is shown.
    expect(page).toContain("It is not a hiring probability or an ATS score.");
    const m = page.replace(/[^.]*\bnot an? [^.]*\./g, "").match(/ATS|chance|probability|likelihood|%/i);
    expect(m ? page.slice(Math.max(0, m.index! - 80), m.index! + 80) : null).toBeNull();
  });

  it("explains a server error", async () => {
    server.nextJd = { status: 422, body: { error: { code: "jd_too_short", message: "Paste the whole job description: at least 40 words." } } };
    loadWorkspace();
    const { user } = await renderWorkspace();
    await user.click(sideNav().getByRole("button", { name: /job description match/i }));
    fireEvent.change(screen.getByRole("textbox", { name: /job description/i }), { target: { value: Array(50).fill("x").join(" ") } });
    await user.click(screen.getByRole("button", { name: /compare with my resume/i }));
    expect(await screen.findByText(/at least 40 words/)).toBeInTheDocument();
  });
});

describe("account settings", () => {
  async function openSettings() {
    signIn("tok-1");
    window.history.replaceState(null, "", "/account");
    const r = renderApp();
    expect(await screen.findByRole("heading", { name: /profile/i })).toBeInTheDocument();
    return r;
  }

  it("shows the profile and changes the name", async () => {
    const { user } = await openSettings();
    expect(document.title).toBe("Account settings · CareerAI");
    const name = screen.getByLabelText("Name");
    await user.clear(name);
    await user.type(name, "Asha K");
    await user.click(screen.getByRole("button", { name: /save name/i }));
    await waitFor(() => expect(useAuth.getState().user?.name).toBe("Asha K"));
    expect(accounts.calls.find((c) => c.path === "/api/auth/profile")?.body).toEqual({ name: "Asha K" });
  });

  it("only deletes the account after the password, typing DELETE and ticking the box", async () => {
    const { user } = await openSettings();
    const del = screen.getByRole("button", { name: /delete my account/i });
    expect(del).toBeDisabled();
    await user.type(screen.getByLabelText("Your password"), "wrong");
    await user.type(screen.getByLabelText(/type delete/i), "DELETE");
    expect(del).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: /understand/i }));
    expect(del).toBeEnabled();
    await user.click(del);
    expect(await screen.findByText("That password is not right.")).toBeInTheDocument();
    expect(accounts.deleted).toBe(false);

    await user.clear(screen.getByLabelText("Your password"));
    await user.type(screen.getByLabelText("Your password"), "right-password");
    await user.click(del);
    await waitFor(() => expect(accounts.deleted).toBe(true));
    await waitFor(() => expect(useAuth.getState().user).toBeNull());
    expect(accounts.calls.filter((c) => c.path === "/api/auth/delete-account").at(-1)?.body).toEqual({ password: "right-password", confirm: "DELETE" });
  });
});

function rx(s: string) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}
