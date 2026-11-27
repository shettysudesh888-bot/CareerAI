// Main flow, part 2: the workspace after analysis. Switching careers, the roadmap checklist,
// India job search with the city filter, Start Over and expired sessions.
// Follows CareerAI_Frontend_Reference/ACCEPTANCE_CRITERIA.md sections 2.3, 5.4, 7.2 and 9.1.
import { cleanup, screen, waitFor, within } from "@testing-library/react";
import { itemKey, roadmapKey } from "../lib/progress";
import { rememberSession, useApp } from "../lib/store";
import { fresher, loadWorkspace, renderApp, resetEverything, server, SESSION } from "./mockServer";

beforeEach(resetEverything);

const [first, second, third] = fresher.analysis.careers;
const careerTabs = () => within(screen.getByRole("tablist", { name: /career being viewed/i })).getAllByRole("tab");
const sideNav = () => within(screen.getByRole("complementary", { name: /workspace navigation/i }));
/** Renders the app with the sample analysis already loaded, and waits for the workspace to appear. */
async function renderWorkspace() {
  const r = renderApp();
  await screen.findByText("Your strongest match");
  return r;
}
const summary = () => screen.getAllByRole("region", { name: "Summary" })[0];

describe("AC-2.3 switching careers", () => {
  it("switches the active career from the top bar and every page follows it", async () => {
    loadWorkspace();
    const { user } = await renderWorkspace();
    expect(await screen.findByText(`At a glance · ${first.title}`)).toBeInTheDocument();

    await user.click(careerTabs()[1]);
    expect(careerTabs()[1]).toHaveAttribute("aria-selected", "true");
    expect(careerTabs()[0]).toHaveAttribute("aria-selected", "false");
    expect(screen.getByText(`At a glance · ${second.title}`)).toBeInTheDocument();

    await user.click(sideNav().getByRole("button", { name: /^roadmap/i }));
    expect(summary()).toHaveTextContent(`Roadmap · ${second.title}`);
    expect(screen.getByRole("heading", { name: new RegExp(`Phase 1 · ${rx(second.roadmap.phases[0].title)}`) })).toBeInTheDocument();

    await user.click(sideNav().getByRole("button", { name: /job search/i }));
    await waitFor(() => expect(server.callsTo("POST", "/api/jobs").at(-1)?.body).toMatchObject({ code: second.code }));
    expect(summary()).toHaveTextContent(second.title);

    await user.click(careerTabs()[2]);
    await waitFor(() => expect(server.callsTo("POST", "/api/jobs").at(-1)?.body).toMatchObject({ code: third.code }));
  });

  it("selects a career by clicking it in the overview ranking", async () => {
    loadWorkspace();
    const { user } = await renderWorkspace();
    await user.click(await screen.findByRole("button", { name: third.title }));
    expect(careerTabs()[2]).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText(`At a glance · ${third.title}`)).toBeInTheDocument();
  });
});

describe("AC-5.4 roadmap checklist", () => {
  const rm = first.roadmap;
  const total = rm.phases.reduce((n, p) => n + p.topics.length + p.actions.length + p.practical_exercises.length + 1, 0);
  const p1 = rm.phases[0];

  it("ticking items updates progress and saves only item keys to this browser for a guest", async () => {
    loadWorkspace();
    const { user } = await renderWorkspace();
    await user.click(sideNav().getByRole("button", { name: /^roadmap/i }));
    expect(summary()).toHaveTextContent(`0% complete · 0 of ${total} items`);

    await user.click(screen.getByRole("checkbox", { name: new RegExp(`^${rx(p1.topics[0].title)}`) }));
    await user.click(screen.getByRole("checkbox", { name: new RegExp(`^${rx(p1.actions[0].text)}`) }));
    expect(summary()).toHaveTextContent(`${Math.round((2 / total) * 100)}% complete · 2 of ${total} items`);
    expect(screen.getByRole("tab", { name: new RegExp(`Phase 1.*2/${p1.topics.length + p1.actions.length + p1.practical_exercises.length + 1}`) })).toBeInTheDocument();

    const stored = JSON.parse(localStorage.getItem("careerai.progress.v2.guest")!);
    expect(stored).toEqual({ [roadmapKey(rm)]: [itemKey(p1, "topic", p1.topics[0].title), itemKey(p1, "action", p1.actions[0].text)] });
    // A guest's ticks never go to the server.
    expect(server.callsTo("POST", "/api/progress")).toHaveLength(0);

    // Unticking takes it back off.
    await user.click(screen.getByRole("checkbox", { name: new RegExp(`^${rx(p1.actions[0].text)}`) }));
    expect(summary()).toHaveTextContent(`1 of ${total} items`);
  });

  it("keeps ticked items after a page reload", async () => {
    loadWorkspace();
    const { user } = await renderWorkspace();
    await user.click(sideNav().getByRole("button", { name: /^roadmap/i }));
    await user.click(screen.getByRole("checkbox", { name: /milestone/i }));
    await user.click(screen.getByRole("checkbox", { name: new RegExp(`exercise.*${rx(p1.practical_exercises[0].title)}`, "i") }));

    // "Reload": unmount, drop in-memory state, then restore the session from sessionStorage like a real refresh.
    cleanup();
    useApp.setState({ analysis: null, view: "overview" });
    const again = await renderWorkspace();
    await again.user.click(sideNav().getByRole("button", { name: /^roadmap/i }));
    expect(screen.getByRole("checkbox", { name: /milestone/i })).toBeChecked();
    expect(summary()).toHaveTextContent(`2 of ${total} items`);
    // The reload restored the analysis (and the workspace extras) from the server; progress came from this browser.
    expect(server.callsTo("GET", `/api/session/${SESSION}/analysis`)).toHaveLength(1);
    expect(server.callsTo("GET", `/api/session/${SESSION}/workspace`)).toHaveLength(1);
  });

  it("moves to the next phase with 'Continue phase'", async () => {
    loadWorkspace();
    const { user } = await renderWorkspace();
    await user.click(sideNav().getByRole("button", { name: /^roadmap/i }));
    for (const box of within(screen.getByRole("tabpanel", { name: "Phase 1" })).getAllByRole("checkbox")) await user.click(box);
    await user.click(screen.getByRole("button", { name: "Continue phase 2" }));
    expect(screen.getByRole("tabpanel", { name: "Phase 2" })).toBeInTheDocument();
  });
});

describe("AC-7.2 job search (India only, city filter)", () => {
  const lastJobs = () => server.callsTo("POST", "/api/jobs").at(-1)?.body as { location: string; country: string; code: string } | undefined;
  const cards = () => within(screen.getByRole("region", { name: /roles to search/i })).getAllByRole("article");

  async function openJobs(prefs: { location?: string } = {}) {
    loadWorkspace(prefs);
    const r = await renderWorkspace();
    await r.user.click(sideNav().getByRole("button", { name: /job search/i }));
    await waitFor(() => expect(lastJobs()).toBeDefined());
    return r;
  }

  it("starts from the city chosen in preferences and always searches India", async () => {
    await openJobs({ location: "Bengaluru" });
    expect(lastJobs()).toEqual({ session_id: SESSION, code: first.code, location: "Bengaluru", country: "in" });
    expect(screen.getByRole("button", { name: "Bengaluru" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("Country: India")).toBeInTheDocument();
  });

  it("shows six distinct role cards, each with LinkedIn, Indeed, Naukri and Internshala links that open safely in a new tab", async () => {
    await openJobs();
    await waitFor(() => expect(cards()).toHaveLength(6));
    const titles = cards().map((c) => within(c).getByRole("heading").textContent);
    expect(new Set(titles).size).toBe(6);
    for (const card of cards()) {
      const li = within(card).getByRole("link", { name: /search linkedin/i });
      const ind = within(card).getByRole("link", { name: /search indeed/i });
      const nau = within(card).getByRole("link", { name: /search naukri/i });
      const ish = within(card).getByRole("link", { name: /search internshala/i });
      expect(li.getAttribute("href")).toMatch(/^https:\/\/www\.linkedin\.com\/jobs\/search\/\?keywords=.*location=India/);
      expect(ind.getAttribute("href")).toMatch(/^https:\/\/in\.indeed\.com\/jobs\?q=.*l=India/);
      expect(nau.getAttribute("href")).toMatch(/^https:\/\/www\.naukri\.com\/[a-z0-9-]+-jobs\?k=/);
      expect(ish.getAttribute("href")).toMatch(/^https:\/\/internshala\.com\/jobs\/keywords-/);
      for (const a of [li, ind, nau, ish]) {
        expect(a).toHaveAttribute("target", "_blank");
        expect(a).toHaveAttribute("rel", "noopener noreferrer");
      }
    }
    expect(screen.getByText(/does not store or track job postings/i)).toBeInTheDocument();
  });

  it("filters by a city chip, by a typed city, and back to all of India", async () => {
    const { user } = await openJobs();
    expect(lastJobs()).toMatchObject({ location: "", country: "in" });
    expect(within(cards()[0]).getByText("All India")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Pune" }));
    await waitFor(() => expect(lastJobs()).toMatchObject({ location: "Pune", country: "in" }));
    expect(screen.getByRole("button", { name: "Pune" })).toHaveAttribute("aria-pressed", "true");
    await waitFor(() => expect(within(cards()[0]).getByRole("link", { name: /search linkedin/i }).getAttribute("href")).toContain("location=Pune%2C+Maharashtra%2C+India"));
    for (const card of cards()) {
      expect(within(card).getByText("Pune, India")).toBeInTheDocument();
      expect(within(card).getByRole("link", { name: /search indeed/i }).getAttribute("href")).toContain("l=Pune%2C+Maharashtra");
      expect(within(card).getByRole("link", { name: /search naukri/i }).getAttribute("href")).toContain("-jobs-in-pune?");
    }

    const other = screen.getByRole("combobox", { name: /other indian city/i });
    await user.clear(other);
    await user.type(other, "Kochi");
    await user.click(screen.getByRole("button", { name: /apply/i }));
    await waitFor(() => expect(lastJobs()).toMatchObject({ location: "Kochi", country: "in" }));
    expect(within(cards()[0]).getByText("Kochi, India")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "All India" }));
    await waitFor(() => expect(lastJobs()).toMatchObject({ location: "", country: "in" }));
    expect(screen.getByRole("button", { name: "All India" })).toHaveAttribute("aria-pressed", "true");
  });
});

describe("AC-9.1 Start Over and expired sessions", () => {
  async function openStartOver() {
    loadWorkspace();
    const r = await renderWorkspace();
    await r.user.click(sideNav().getByRole("button", { name: /^roadmap/i }));
    await r.user.click(screen.getByRole("checkbox", { name: /milestone/i }));
    await r.user.click(sideNav().getByRole("button", { name: /clear session & start over/i }));
    return { ...r, dialog: await screen.findByRole("dialog", { name: /clear this session and start over/i }) };
  }

  it("asks for confirmation, and 'Keep my analysis' changes nothing", async () => {
    const { user, dialog } = await openStartOver();
    await user.click(within(dialog).getByRole("button", { name: /keep my analysis/i }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(server.callsTo("DELETE", /^\/api\/session\//)).toHaveLength(0);
    expect(screen.getByRole("checkbox", { name: /milestone/i })).toBeChecked();
  });

  it("deletes the server session, wipes local data and returns to the start", async () => {
    const { user, dialog } = await openStartOver();
    expect(localStorage.getItem("careerai.progress.v2.guest")).not.toBeNull();
    expect(sessionStorage.getItem("careerai.session")).toBe(SESSION);

    await user.click(within(dialog).getByRole("button", { name: /clear and start over/i }));

    expect(await screen.findByRole("button", { name: /continue as guest/i })).toBeInTheDocument();
    expect(server.callsTo("DELETE", `/api/session/${SESSION}`)).toHaveLength(1);
    expect(localStorage.getItem("careerai.progress.v2.guest")).toBeNull();
    expect(sessionStorage.getItem("careerai.session")).toBeNull();
    expect(useApp.getState()).toMatchObject({ analysis: null, sessionId: null, text: "", step: "resume" });
    expect(screen.getByText(/session cleared/i)).toBeInTheDocument();
  });

  it("still clears everything locally if the server session had already expired", async () => {
    const { user, dialog } = await openStartOver();
    vi.mocked(fetch).mockImplementation(async (input, init) =>
      init?.method === "DELETE" ? new Response(JSON.stringify({ error: { code: "session_not_found", message: "gone" } }), { status: 404, headers: { "content-type": "application/json" } }) : server.fetch(input, init),
    );
    await user.click(within(dialog).getByRole("button", { name: /clear and start over/i }));
    expect(await screen.findByRole("button", { name: /continue as guest/i })).toBeInTheDocument();
    expect(localStorage.getItem("careerai.progress.v2.guest")).toBeNull();
  });

  it("shows a friendly 'session has ended' screen when a remembered session has expired", async () => {
    rememberSession("expired-session");
    const { user } = renderApp();
    expect(await screen.findByRole("heading", { name: "This session has ended" })).toBeInTheDocument();
    expect(screen.getByText(/sessions clear after 60 minutes/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /start a new analysis/i }));
    expect(await screen.findByRole("heading", { name: "Add your resume" })).toBeInTheDocument();
  });
});

function rx(s: string) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}
