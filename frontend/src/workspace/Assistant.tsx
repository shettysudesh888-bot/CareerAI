import * as RDialog from "@radix-ui/react-dialog";
import { MessageCircle, Send, X } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Note, Seg, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { shortTitle } from "../lib/format";
import { useApp, useSelectedCareer, workspaceSession } from "../lib/store";
import type { AssistantReply } from "../lib/types";

type Msg = { who: "user"; text: string } | { who: "bot"; reply: AssistantReply } | { who: "err"; text: string };

const STARTERS = ["Why is my top career recommended?", "Which skills are not shown in my resume?", "What should I learn first?", "How can I improve my resume?"];

export function Assistant() {
  const s = useApp();
  const sid = workspaceSession(s);
  const career = useSelectedCareer();
  const external = s.meta?.assistant.external_available ?? false;
  const provider = s.meta?.assistant.provider ?? "external AI";
  const [mode, setMode] = useState<"guided" | "external">("guided");
  const [consent, setConsent] = useState(false);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [msgs, busy]);

  useEffect(() => {
    if (s.assistantOpen && s.assistantSeed) {
      void ask(s.assistantSeed);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [s.assistantOpen, s.assistantSeed]);

  async function ask(q: string) {
    const m = q.trim();
    if (!m || !sid || busy) return;
    if (mode === "external" && !consent) {
      setMsgs((x) => [...x, { who: "err", text: "Tick the consent box first, or switch to Guided answers." }]);
      return;
    }
    setMsgs((x) => [...x, { who: "user", text: m }]);
    setText("");
    setBusy(true);
    try {
      const r = await api.assistant(sid, m, career?.code ?? null, mode, mode === "external" && consent);
      setMsgs((x) => [...x, { who: "bot", reply: r }]);
    } catch (e) {
      setMsgs((x) => [...x, { who: "err", text: s.handleError(e) }]);
    } finally {
      setBusy(false);
      input.current?.focus();
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    void ask(text);
  }

  const lastBot = [...msgs].reverse().find((m) => m.who === "bot") as Extract<Msg, { who: "bot" }> | undefined;
  const follow = lastBot?.reply.suggestions?.length ? lastBot.reply.suggestions : STARTERS;

  return (
    <RDialog.Root open={s.assistantOpen} onOpenChange={(b) => !b && s.closeAssistant()}>
      <RDialog.Portal>
        <RDialog.Overlay className="scrim" />
        <RDialog.Content className="drawer" aria-describedby="asst-desc" onOpenAutoFocus={(e) => (e.preventDefault(), input.current?.focus())}>
          <div className="drawer-head">
            <span className="hi" aria-hidden="true">
              <MessageCircle className="ico" />
            </span>
            <div className="grow">
              <RDialog.Title asChild>
                <h2 style={{ fontSize: 18 }}>Ask about your analysis</h2>
              </RDialog.Title>
              <RDialog.Description asChild>
                <p id="asst-desc" className="xs muted">
                  {career ? `Answers focus on ${shortTitle(career.title)}.` : "Answers come from your analysis."}
                </p>
              </RDialog.Description>
            </div>
            <RDialog.Close className="icon-btn" aria-label="Close assistant">
              <X className="ico" />
            </RDialog.Close>
          </div>

          <div className="drawer-body" aria-live="polite">
            {external && (
              <div className="mb16" style={{ marginBottom: 16 }}>
                <Seg
                  label="Answer mode"
                  value={mode}
                  onChange={setMode}
                  options={[
                    { v: "guided", label: "Guided answers" },
                    { v: "external", label: "Gemini answers" },
                  ]}
                />
                {mode === "external" && (
                  <label className="check mt12">
                    <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
                    <span className="small">
                      Send a redacted summary of my analysis (no resume text, names or contact details) to {provider}.
                    </span>
                  </label>
                )}
              </div>
            )}
            {msgs.length === 0 && (
              <p className="small muted">
                Guided answers are built from your analysis and O*NET data on this computer. Nothing is sent anywhere. Try one of the questions below.
              </p>
            )}
            {msgs.map((m, i) =>
              m.who === "user" ? (
                <div key={i} className="msg user">
                  {m.text}
                </div>
              ) : m.who === "err" ? (
                <div key={i} className="msg">
                  <Note tone="err">{m.text}</Note>
                </div>
              ) : (
                <div key={i} className="msg bot">
                  <p>{m.reply.answer}</p>
                  {m.reply.sources.length > 0 && <div className="xs muted mt8">Sources: {m.reply.sources.join(", ")}</div>}
                  {m.reply.notice && <div className="xs faint mt4">{m.reply.notice}</div>}
                </div>
              ),
            )}
            {busy && (
              <div className="msg bot row gap8">
                <Spinner label="Thinking" /> <span className="small muted">Preparing an answer</span>
              </div>
            )}
            <div ref={end} />
          </div>

          <div className="drawer-foot">
            <div className="examples mb16" style={{ marginBottom: 10 }}>
              {follow.slice(0, 4).map((q) => (
                <button key={q} type="button" onClick={() => ask(q)} disabled={busy}>
                  {q}
                </button>
              ))}
            </div>
            <form className="row gap8" onSubmit={submit}>
              <label htmlFor="asst-in" className="sr-only">
                Your question
              </label>
              <textarea
                id="asst-in"
                ref={input}
                className="textarea grow"
                rows={2}
                maxLength={1000}
                value={text}
                onChange={(e) => setText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    void ask(text);
                  }
                }}
                placeholder="Ask a question about your results"
                style={{ minHeight: 48, resize: "none" }}
              />
              <button type="submit" className="btn primary" disabled={busy || !text.trim()} aria-label="Send question">
                <Send size={16} aria-hidden="true" />
              </button>
            </form>
          </div>
        </RDialog.Content>
      </RDialog.Portal>
    </RDialog.Root>
  );
}
