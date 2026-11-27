import { ArrowRight, ClipboardCheck, FileText, History, Info, Layers, LogIn, ShieldCheck, Sparkles, Target, Upload, UserRound } from "lucide-react";
import { useRef, useState, type DragEvent } from "react";
import { Bridge, Note, Seg, Spinner } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useApp } from "../lib/store";

const ACCEPTED = [".pdf", ".docx", ".txt"];

export function Landing() {
  const meta = useApp((s) => s.meta);
  const setExtract = useApp((s) => s.setExtract);
  const handleError = useApp((s) => s.handleError);
  const [mode, setMode] = useState<"upload" | "paste">("upload");
  const started = useApp((s) => s.started);
  const setStarted = useApp((s) => s.setStarted);
  const user = useAuth((a) => a.user);
  const openDialog = useAuth((a) => a.openDialog);
  const showHistory = useAuth((a) => a.showHistory);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<{ title: string; body: string } | null>(null);
  const [over, setOver] = useState(false);
  const [paste, setPaste] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const maxMb = meta?.limits.max_upload_mb ?? 5;
  const maxPages = meta?.limits.max_pdf_pages ?? 15;
  const words = paste.trim() ? paste.trim().split(/\s+/).length : 0;

  async function sendFile(f: File) {
    setError(null);
    const ext = f.name.slice(f.name.lastIndexOf(".")).toLowerCase();
    if (!ACCEPTED.includes(ext)) {
      setError({ title: "This file type isn't supported", body: `CareerAI reads PDF, DOCX and TXT files. “${f.name}” is not one of these. Save it as PDF or DOCX, or paste the text instead.` });
      return;
    }
    if (f.size > maxMb * 1024 * 1024) {
      setError({ title: `File exceeds maximum allowed size of ${maxMb} MB.`, body: "Try a smaller export of your resume (for example without images), or paste the text instead." });
      return;
    }
    setBusy(f.name);
    try {
      setExtract(await api.upload(f));
    } catch (e) {
      const msg = handleError(e);
      const code = e instanceof ApiError ? e.code : "";
      const TITLES: Record<string, string> = {
        no_text: "We couldn't read text from this file",
        unreadable: "We couldn't read this file",
        encrypted: "This PDF is password-protected",
        empty: "This file is empty",
        type_mismatch: "The file doesn't match its extension",
        unsupported_type: "This file type isn't supported",
        too_large: "This file is too large",
        network: "Cannot reach the CareerAI server",
      };
      const title = TITLES[code] ?? "The file could not be processed";
      setError({ title, body: msg });
    } finally {
      setBusy(null);
      if (input.current) input.current.value = "";
    }
  }

  async function sendText() {
    if (!paste.trim()) return;
    setError(null);
    setBusy("pasted text");
    try {
      setExtract(await api.paste(paste));
    } catch (e) {
      setError({ title: "The text could not be checked", body: handleError(e) });
    } finally {
      setBusy(null);
    }
  }

  function onDrop(e: DragEvent) {
    e.preventDefault();
    setOver(false);
    const f = e.dataTransfer.files?.[0];
    if (f) void sendFile(f);
  }

  if (!started)
    return (
      <div className="home">
        <span className="eyebrow">
          <Sparkles size={14} aria-hidden="true" /> Career intelligence grounded in O*NET
        </span>
        <h1>
          Find the careers your resume <span className="hl">already speaks to</span>
        </h1>
        <p className="lede">Upload your resume. See your best-fit roles, the evidence behind them, and a clear plan to close the gaps.</p>
        <div className="home-acts">
          {user ? (
            <>
              <button type="button" className="btn primary lg" onClick={() => setStarted(true)}>
                <Upload size={17} aria-hidden="true" /> New analysis <ArrowRight size={16} aria-hidden="true" />
              </button>
              <button type="button" className="btn lg" onClick={() => showHistory(true)}>
                <History size={17} aria-hidden="true" /> My analyses
              </button>
            </>
          ) : (
            <>
              <button type="button" className="btn primary lg" onClick={() => setStarted(true)}>
                <UserRound size={17} aria-hidden="true" /> Continue as guest <ArrowRight size={16} aria-hidden="true" />
              </button>
              <button type="button" className="btn lg" onClick={() => openDialog("login")}>
                <LogIn size={17} aria-hidden="true" /> Log in
              </button>
            </>
          )}
        </div>
        {user ? (
          <p className="acct-welcome">
            Welcome back, <b>{user.name}</b>. New analyses are saved to your history automatically.
          </p>
        ) : (
          <p className="small muted mt12">
            Guests are never stored.{" "}
            <button type="button" className="link" onClick={() => openDialog("signup")}>
              Create a free account
            </button>{" "}
            to save your analyses.
          </p>
        )}
        <div className="home-pills" aria-label="What you get">
          <span className="pill t-accent">
            <Layers className="ico" aria-hidden="true" /> Evidence, not guesses
          </span>
          <span className="pill t-violet">
            <Target className="ico" aria-hidden="true" /> Any career you name
          </span>
          <span className="pill t-ev">
            <ShieldCheck className="ico" aria-hidden="true" /> Private by default
          </span>
        </div>
      </div>
    );

  return (
    <div className="landing">
      <section className="hero" aria-labelledby="hero-title">
        <h1 id="hero-title">Add your resume</h1>
        <p className="lede">We'll check the text first, then compare it with O*NET occupations and show the sentences behind every match.</p>
        <div className="mt24">
          <Bridge
            compact
            occupation="Data Scientists"
            m={{
              resume_text: "Led predictive analytics initiatives, developing Python scripts and automated SQL workflows for customer retention modeling.",
              onet_task: "Apply feature selection algorithms to models predicting outcomes of interest, such as sales, attrition, and healthcare use.",
              similarity: 0.45,
            }}
          />
        </div>
        <p className="xs faint mt8">Example: the number is the similarity between the two sentences (0 to 1). It is not a probability.</p>
        <p className="small muted mt16 row gap8">
          <ShieldCheck size={15} aria-hidden="true" />{" "}
          {user
            ? "You're logged in, so this analysis is saved to My analyses on this computer. Contact details are removed before scoring."
            : `Held in memory for up to ${meta?.limits.session_ttl_minutes ?? 60} minutes. Contact details are removed before scoring.`}
        </p>
      </section>

      <section className="panel pad-l" aria-labelledby="add-title">
        <div className="row spread gap12 wrap">
          <h2 id="add-title">Upload or paste</h2>
          <Seg
            label="How to add your resume"
            value={mode}
            onChange={(m) => {
              setMode(m);
              setError(null);
            }}
            options={[
              { v: "upload", label: <><Upload size={15} aria-hidden="true" /> Upload file</> },
              { v: "paste", label: <><FileText size={15} aria-hidden="true" /> Paste text</> },
            ]}
          />
        </div>

        {mode === "upload" ? (
          <div className="mt24">
            {busy ? (
              <div className="drop" aria-live="polite">
                <Spinner large label="Reading your resume" />
                <h3 className="mt16">Reading {busy}…</h3>
                <p className="small muted mt4">Extracting text and checking that it looks like a resume.</p>
              </div>
            ) : (
              <div
                className={`drop${over ? " over" : ""}`}
                role="button"
                tabIndex={0}
                aria-label="Upload your resume: drop a file here or press Enter to browse"
                onClick={() => input.current?.click()}
                onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), input.current?.click())}
                onDragOver={(e) => {
                  e.preventDefault();
                  setOver(true);
                }}
                onDragLeave={() => setOver(false)}
                onDrop={onDrop}
              >
                <span className="up" aria-hidden="true">
                  <Upload size={20} />
                </span>
                <h3>{over ? "Release to upload" : "Drop your resume here"}</h3>
                <p className="mt4">
                  or <span className="link">browse your files</span>
                </p>
                <div className="row gap8 mt16 wrap" style={{ justifyContent: "center" }}>
                  <span className="tag">PDF</span>
                  <span className="tag">DOCX</span>
                  <span className="tag">TXT</span>
                  <span className="xs muted">
                    Up to {maxMb} MB and {maxPages} pages
                  </span>
                </div>
              </div>
            )}
            <input ref={input} type="file" accept=".pdf,.docx,.txt" className="sr-only" tabIndex={-1} aria-hidden="true" onChange={(e) => e.target.files?.[0] && sendFile(e.target.files[0])} />
            {!error && (
              <div className="mt16">
                <Note tone="plain" icon={<Info className="ico" aria-hidden="true" />}>
                  Scanned PDFs need a text layer to be read. If your resume is an image, switch to <b>Paste text</b> instead.
                </Note>
              </div>
            )}
          </div>
        ) : (
          <div className="mt24">
            <label htmlFor="paste" className="label">
              Resume text
            </label>
            <textarea
              id="paste"
              className="textarea mt8"
              rows={14}
              value={paste}
              onChange={(e) => setPaste(e.target.value)}
              placeholder={"Paste the full text of your resume, including headings such as Experience, Education and Skills."}
            />
            <div className="row spread mt12 gap12 wrap">
              <span className="small muted">{words.toLocaleString()} words{words > 0 && words < 120 ? " · 120+ recommended" : ""}</span>
              <button type="button" className="btn primary" disabled={!paste.trim() || !!busy} onClick={sendText}>
                {busy ? <Spinner label="Checking" /> : <ClipboardCheck size={16} aria-hidden="true" />}
                Check text
              </button>
            </div>
          </div>
        )}

        {error && (
          <div className="mt16">
            <Note tone="err">
              <b>{error.title}</b>
              <p className="mt4">{error.body}</p>
              {mode === "upload" && (
                <button type="button" className="link mt8" onClick={() => setMode("paste")}>
                  Paste the text instead
                </button>
              )}
            </Note>
          </div>
        )}
        <hr className="hr mt24" />
        <p className="small muted mt16">After upload you'll check the extracted text before anything is analysed.</p>
      </section>
    </div>
  );
}
