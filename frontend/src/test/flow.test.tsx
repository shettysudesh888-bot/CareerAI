// Main flow, part 1: home → upload or paste → ACCEPT / REVIEW / REJECT check → preferences → analysis.
// Follows CareerAI_Frontend_Reference/ACCEPTANCE_CRITERIA.md sections 1, 2 and 9.
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { extractWith, fresher, renderApp, resetEverything, samples, server, SESSION, startAsGuest } from "./mockServer";

beforeEach(resetEverything);

const fileInput = (container: HTMLElement) => container.querySelector<HTMLInputElement>('input[type="file"]')!;
const continueBtn = () => screen.getByRole("button", { name: /continue to preferences/i });

async function uploadResume(user: Awaited<ReturnType<typeof renderApp>>["user"], container: HTMLElement) {
  await startAsGuest(user);
  await user.upload(fileInput(container), new File(["%PDF-1.7 resume"], "resume.pdf", { type: "application/pdf" }));
  await screen.findByRole("heading", { name: "Check the extracted text" });
}

describe("home page", () => {
  it("shows the tagline with guest and login options", async () => {
    const { user } = renderApp();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/find the careers your resume already speaks to/i);
    // Login itself is tested with the accounts feature; the main flow only needs the option to be there.
    expect(screen.getAllByRole("button", { name: /log in/i }).length).toBeGreaterThan(0);
    await startAsGuest(user);
  });
});

describe("AC-1.1 upload", () => {
  it("uploads a PDF, then shows the extracted text, word count and sections found", async () => {
    const { user, container } = renderApp();
    await uploadResume(user, container);

    const [call] = server.callsTo("POST", "/api/resume/upload");
    expect(call.body).toBeInstanceOf(FormData);
    expect(((call.body as FormData).get("file") as File).name).toBe("resume.pdf");

    expect(screen.getByRole("textbox", { name: /resume text/i })).toHaveValue(fresher.extract_and_validation.text);
    expect(screen.getByText(/233 words/)).toBeInTheDocument();
    for (const s of fresher.extract_and_validation.validation.stats.sections) expect(screen.getByText(s)).toBeInTheDocument();
  });

  it("blocks unsupported file types in the browser without calling the server", async () => {
    const { user, container } = renderApp();
    await startAsGuest(user);
    // fireEvent skips the input's accept filter, as a drag-and-drop or "All files" pick would.
    fireEvent.change(fileInput(container), { target: { files: [new File(["x"], "photo.png", { type: "image/png" })] } });
    expect(await screen.findByText("This file type isn't supported")).toBeInTheDocument();
    expect(server.callsTo("POST", "/api/resume/upload")).toHaveLength(0);
  });

  it("blocks files over 5 MB with the size message", async () => {
    const { user, container } = renderApp();
    await startAsGuest(user);
    await screen.findByText(/up to 5 MB/i); // wait for /api/meta so the limit comes from the server
    const big = new File([new Uint8Array(5 * 1024 * 1024 + 1)], "big.pdf", { type: "application/pdf" });
    await user.upload(fileInput(container), big);
    expect(await screen.findByText("File exceeds maximum allowed size of 5 MB.")).toBeInTheDocument();
    expect(server.callsTo("POST", "/api/resume/upload")).toHaveLength(0);
  });

  it("shows a readable error when the server can't read the file, and offers paste instead", async () => {
    server.nextExtract = { status: 422, body: { error: { code: "no_text", message: "No selectable text was found in this PDF." } } };
    const { user, container } = renderApp();
    await startAsGuest(user);
    await user.upload(fileInput(container), new File(["%PDF"], "scan.pdf", { type: "application/pdf" }));
    expect(await screen.findByText("We couldn't read text from this file")).toBeInTheDocument();
    expect(screen.getByText("No selectable text was found in this PDF.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /paste the text instead/i }));
    expect(screen.getByRole("textbox", { name: /resume text/i })).toBeInTheDocument();
  });
});

describe("AC-1.2 paste", () => {
  it("keeps Check text disabled for empty or whitespace-only text, then sends the pasted text", async () => {
    const { user } = renderApp();
    await startAsGuest(user);
    await user.click(screen.getByRole("button", { name: /paste text/i }));
    const check = screen.getByRole("button", { name: /check text/i });
    expect(check).toBeDisabled();

    const box = screen.getByRole("textbox", { name: /resume text/i });
    await user.type(box, "    ");
    expect(check).toBeDisabled();

    await user.clear(box);
    await user.click(box);
    await user.paste(fresher.extract_and_validation.text);
    expect(check).toBeEnabled();
    await user.click(check);

    await screen.findByRole("heading", { name: "Check the extracted text" });
    expect(server.callsTo("POST", "/api/resume/text")[0].body).toEqual({ text: fresher.extract_and_validation.text });
  });
});

describe("AC-1.3 validation decisions", () => {
  it("ACCEPT: continues straight to preferences with no confirmation box", async () => {
    const { user, container } = renderApp();
    await uploadResume(user, container);
    expect(screen.getByText("This looks like a resume")).toBeInTheDocument();
    expect(screen.queryByRole("checkbox", { name: /this is my resume/i })).not.toBeInTheDocument();
    expect(continueBtn()).toBeEnabled();
    await user.click(continueBtn());
    expect(await screen.findByRole("heading", { name: "A few preferences" })).toBeInTheDocument();
  });

  it("REVIEW: shows the concerns and unlocks Continue only after the confirmation box is ticked", async () => {
    server.nextExtract = extractWith(samples.validation_cases.review_recipe, "Grandma's lasagne recipe ...");
    const { user, container } = renderApp();
    await uploadResume(user, container);

    expect(screen.getByText("Please review before continuing")).toBeInTheDocument();
    expect(screen.getByText(/no standard resume section headings found/i)).toBeInTheDocument();
    expect(continueBtn()).toBeDisabled();

    await user.click(screen.getByRole("checkbox", { name: /this is my resume/i }));
    expect(continueBtn()).toBeEnabled();
    await user.click(continueBtn());
    await user.click(await screen.findByRole("button", { name: /analyse my resume/i }));

    await screen.findByText("Your strongest match");
    expect(server.callsTo("POST", "/api/analyze")[0].body).toMatchObject({ confirm_review: true });
  });

  it.each([
    ["a cover letter", samples.validation_cases.reject_cover_letter, /looks like a cover letter/i],
    ["very short text", samples.validation_cases.reject_empty_or_short, /only 7 words of text/i],
  ])("REJECT (%s): shows the red reasons and keeps analysis disabled", async (_name, validation, reason) => {
    server.nextExtract = extractWith(validation, "Dear Hiring Manager, I am writing to apply ...");
    const { user, container } = renderApp();
    await uploadResume(user, container);

    expect(screen.getByText("This doesn't look like a resume")).toBeInTheDocument();
    expect(screen.getByText(reason)).toBeInTheDocument();
    expect(continueBtn()).toBeDisabled();
    expect(screen.queryByRole("checkbox", { name: /this is my resume/i })).not.toBeInTheDocument();
    expect(screen.getByText(/analysis stays disabled until the text passes the check/i)).toBeInTheDocument();
  });

  it("REJECT: 'Upload a different file' clears the session and goes back to adding a resume", async () => {
    server.nextExtract = extractWith(samples.validation_cases.reject_cover_letter);
    const { user, container } = renderApp();
    await uploadResume(user, container);
    await user.click(screen.getByRole("button", { name: /upload a different file/i }));
    expect(await screen.findByRole("heading", { name: "Add your resume" })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/start");
    expect(sessionStorage.getItem("careerai.session")).toBeNull();
  });
});

describe("AC-1.4 editing and re-validation", () => {
  it("re-checks edited text with the same session and updates the decision", async () => {
    server.nextExtract = extractWith(samples.validation_cases.reject_empty_or_short, "Too short to be a resume.");
    server.nextRevalidate = fresher.extract_and_validation.validation;
    const { user, container } = renderApp();
    await uploadResume(user, container);
    expect(screen.getByText("This doesn't look like a resume")).toBeInTheDocument();

    const box = screen.getByRole("textbox", { name: /resume text/i });
    await user.clear(box);
    await user.click(box);
    await user.paste(fresher.extract_and_validation.text);
    expect(screen.getByText(/re-check them to continue/i)).toBeInTheDocument();
    expect(continueBtn()).toBeDisabled();

    await user.click(screen.getByRole("button", { name: /re-check edited text/i }));
    expect(await screen.findByText("This looks like a resume")).toBeInTheDocument();
    expect(server.callsTo("POST", "/api/resume/validate")[0].body).toEqual({ session_id: SESSION, text: fresher.extract_and_validation.text });
    expect(continueBtn()).toBeEnabled();
  });
});

describe("AC-2.1 / AC-2.2 preferences and analysis", () => {
  it("sends the chosen preferences to /api/analyze and opens the workspace with the top 3 careers", async () => {
    const { user, container } = renderApp();
    await uploadResume(user, container);
    await user.click(continueBtn());

    await user.click(await screen.findByRole("button", { name: /student or fresher/i }));
    await user.type(screen.getByLabelText(/preferred city/i), "Pune");
    await user.type(screen.getByLabelText(/^interests$/i), "backend systems");
    await user.click(screen.getByRole("switch", { name: /use my interests/i }));
    await user.click(screen.getByRole("button", { name: /analyse my resume/i }));

    expect(await screen.findByText("Your strongest match")).toBeInTheDocument();
    expect(server.callsTo("POST", "/api/analyze")[0].body).toEqual({
      session_id: SESSION,
      text: fresher.extract_and_validation.text,
      confirm_review: false,
      preferences: { location: "Pune", country: "in", experience_stage: "fresher", interests: "backend systems", use_interests_for_ranking: true },
    });

    const tabs = within(screen.getByRole("tablist", { name: /career being viewed/i })).getAllByRole("tab");
    expect(tabs.map((t) => t.getAttribute("title"))).toEqual(fresher.analysis.careers.map((c) => c.title));
    expect(tabs[0]).toHaveAttribute("aria-selected", "true");
    for (const c of fresher.analysis.careers) expect(screen.getAllByText(c.code).length).toBeGreaterThan(0);
    expect(screen.getByText(/moderate alignment overall/i)).toBeInTheDocument();
    expect(screen.getAllByText(/standard deviations above the catalog average/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/interest-adjusted ranking/i)).toBeInTheDocument();
  });

  it("shows a loading state while analysing", async () => {
    let release!: () => void;
    const gate = new Promise<void>((r) => (release = r));
    const original = server.fetch;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        if (String(input) === "/api/analyze") await gate;
        return original(input, init);
      }),
    );
    const { user, container } = renderApp();
    await uploadResume(user, container);
    await user.click(continueBtn());
    await user.click(await screen.findByRole("button", { name: /analyse my resume/i }));

    expect(await screen.findByRole("heading", { name: "Analysing your resume" })).toBeInTheDocument();
    release();
    expect(await screen.findByText("Your strongest match")).toBeInTheDocument();
  });

  it("explains a failed analysis and lets the user go back", async () => {
    server.nextAnalysis = { status: 500, body: { error: { code: "internal", message: "The analysis failed on the server." } } };
    const { user, container } = renderApp();
    await uploadResume(user, container);
    await user.click(continueBtn());
    await user.click(await screen.findByRole("button", { name: /analyse my resume/i }));

    expect(await screen.findByRole("heading", { name: "The analysis could not finish" })).toBeInTheDocument();
    expect(screen.getByText("The analysis failed on the server.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /back to preferences/i }));
    expect(await screen.findByRole("heading", { name: "A few preferences" })).toBeInTheDocument();
  });
});

describe("AC-9.4 server unreachable", () => {
  it("shows the 'cannot reach the server' banner when the backend is down", async () => {
    server.nextExtract = "network";
    const { user, container } = renderApp();
    await startAsGuest(user);
    await user.upload(fileInput(container), new File(["%PDF"], "resume.pdf", { type: "application/pdf" }));
    await waitFor(() => expect(screen.getAllByRole("alert")[0]).toHaveTextContent(/cannot reach the careerai server/i));
    expect(screen.getByText("Cannot reach the CareerAI server")).toBeInTheDocument();
  });
});
