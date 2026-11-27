import { ArrowLeft, Download, FileText, FolderOpen, KeyRound, ListChecks, MonitorSmartphone, Save, ShieldAlert, Trash2, UserRound } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Brand, Note, Spinner, Stat, StatGrid } from "../components/ui";
import { ApiError, saveBlob } from "../lib/api";
import { authApi, useAuth, type AccountInfo, type SavedAnalysis } from "../lib/auth";
import { shortTitle } from "../lib/format";
import { useProgress } from "../lib/progress";
import { useApp } from "../lib/store";

const day = (t: number | null | undefined) => (t ? new Date(t * 1000).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "–");
const errText = (e: unknown, fallback: string) => (e instanceof ApiError ? e.message : fallback);

/** Account settings: profile, name, password, saved analyses, data export and account deletion. */
export function AccountSettings() {
  const user = useAuth((s) => s.user);
  const setUser = useAuth((s) => s.setUser);
  const signedIn = useAuth((s) => s.signedIn);
  const showAccount = useAuth((s) => s.showAccount);
  const showHistory = useAuth((s) => s.showHistory);
  const app = useApp();
  const [info, setInfo] = useState<AccountInfo | null>(null);
  const [items, setItems] = useState<SavedAnalysis[] | null>(null);
  const [loadErr, setLoadErr] = useState<string | null>(null);

  const [name, setName] = useState(user?.name ?? "");
  const [nameMsg, setNameMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [nameBusy, setNameBusy] = useState(false);

  const [pw, setPw] = useState({ current: "", next: "", again: "" });
  const [pwMsg, setPwMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [pwBusy, setPwBusy] = useState(false);

  const [busyId, setBusyId] = useState<number | null>(null);
  const [confirmDel, setConfirmDel] = useState<number | null>(null);
  const [exporting, setExporting] = useState(false);

  const [del, setDel] = useState({ password: "", confirm: "", understood: false });
  const [delMsg, setDelMsg] = useState<string | null>(null);
  const [delBusy, setDelBusy] = useState(false);

  function load() {
    authApi.account().then(setInfo).catch((e) => setLoadErr(errText(e, "Could not load your account.")));
    authApi.history().then((r) => setItems(r.analyses)).catch((e) => setLoadErr(errText(e, "Could not load your saved analyses.")));
  }
  useEffect(load, []);

  async function saveName(e: FormEvent) {
    e.preventDefault();
    setNameBusy(true);
    setNameMsg(null);
    try {
      const r = await authApi.updateProfile(name);
      setUser(r.user);
      setName(r.user.name);
      setNameMsg({ ok: true, text: "Name saved." });
    } catch (err) {
      setNameMsg({ ok: false, text: errText(err, "Could not save your name.") });
    } finally {
      setNameBusy(false);
    }
  }

  async function changePw(e: FormEvent) {
    e.preventDefault();
    setPwMsg(null);
    if (pw.next.length < 8) return setPwMsg({ ok: false, text: "Use a new password with at least 8 characters." });
    if (pw.next !== pw.again) return setPwMsg({ ok: false, text: "The two new passwords don't match." });
    setPwBusy(true);
    try {
      const r = await authApi.changePassword(pw.current, pw.next);
      signedIn(r.token, r.user);
      setPw({ current: "", next: "", again: "" });
      setPwMsg({ ok: true, text: "Password changed. You're still logged in here; every other sign-in was ended." });
      load();
    } catch (err) {
      setPwMsg({ ok: false, text: errText(err, "Could not change your password.") });
    } finally {
      setPwBusy(false);
    }
  }

  async function open(id: number) {
    setBusyId(id);
    try {
      const a = await authApi.open(id);
      app.setAnalysis(a);
      useApp.setState({ source: a.source, text: a.text ?? "" });
      showAccount(false);
      app.notify("Saved analysis opened");
    } catch (err) {
      setLoadErr(errText(err, "Could not open this analysis."));
    } finally {
      setBusyId(null);
    }
  }

  async function remove(id: number) {
    setBusyId(id);
    try {
      await authApi.remove(id);
      setItems((xs) => (xs ?? []).filter((x) => x.id !== id));
      setInfo((i) => (i ? { ...i, saved_analyses: Math.max(0, i.saved_analyses - 1) } : i));
      app.notify("Analysis deleted");
    } catch (err) {
      setLoadErr(errText(err, "Could not delete this analysis."));
    } finally {
      setBusyId(null);
      setConfirmDel(null);
    }
  }

  async function exportData() {
    setExporting(true);
    try {
      const data = await authApi.exportData();
      saveBlob(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }), "CareerAI_my_data.json");
      app.notify("Your data was downloaded");
    } catch (err) {
      setLoadErr(errText(err, "Could not export your data."));
    } finally {
      setExporting(false);
    }
  }

  async function deleteAccount(e: FormEvent) {
    e.preventDefault();
    setDelMsg(null);
    setDelBusy(true);
    try {
      await authApi.deleteAccount(del.password, del.confirm);
      // Everything private leaves this tab too (the server already removed this account's open sessions).
      useAuth.getState().signedOut();
      useApp.getState().reset();
      await useProgress.getState().setOwner(null);
      useApp.getState().notify("Your account and all its saved data were deleted.");
    } catch (err) {
      setDelMsg(errText(err, "Could not delete your account."));
      setDelBusy(false);
    }
  }

  const canDelete = del.password.length > 0 && del.confirm.trim().toUpperCase() === "DELETE" && del.understood && !delBusy;

  return (
    <div className="flow">
      <header className="fhead">
        <Brand onClick={() => showAccount(false)} />
        <div className="right">
          <button type="button" className="btn sm" onClick={() => showAccount(false)}>
            <ArrowLeft size={14} aria-hidden="true" /> {app.analysis ? "Back to analysis" : "Back"}
          </button>
        </div>
      </header>
      <main id="main" className="fbody">
        <div className="acct-page">
          <span className="eyebrow">
            <UserRound size={14} aria-hidden="true" /> Stored on this computer only
          </span>
          <h1 className="acct-title">Account settings</h1>
          <p className="lede acct-lede">Your profile, password and everything CareerAI keeps for your account.</p>

          {loadErr && (
            <div className="mt16">
              <Note tone="err">{loadErr}</Note>
            </div>
          )}

          <StatGrid label="Account summary">
            <Stat icon={<UserRound />} tone="accent" label="Member since" value={day(user?.created)} text sub={user?.email} />
            <Stat icon={<FileText />} tone="ev" label="Saved analyses" value={info?.saved_analyses ?? "–"} sub={info ? `Up to ${info.max_saved} are kept` : undefined} />
            <Stat icon={<ListChecks />} tone="violet" label="Roadmaps in progress" value={info?.roadmaps_with_progress ?? "–"} sub="Careers with ticked items" />
            <Stat icon={<MonitorSmartphone />} tone="sky" label="Active sign-ins" value={info?.active_sign_ins ?? "–"} sub="Browsers logged in to this account" />
          </StatGrid>

          <div className="settings-grid mt24">
            <section className="panel pad" aria-labelledby="set-profile">
              <h2 id="set-profile" className="jd-h">
                <UserRound className="ico" aria-hidden="true" /> Profile
              </h2>
              <form className="acct-form mt12" onSubmit={saveName}>
                <div className="field">
                  <label htmlFor="set-name">Name</label>
                  <input id="set-name" className="input" value={name} onChange={(e) => setName(e.target.value)} maxLength={80} autoComplete="name" required />
                </div>
                <div className="field">
                  <span className="label">Email</span>
                  <div className="input ro" aria-readonly="true">
                    {user?.email}
                  </div>
                  <span className="hint">Your email is your log-in name and can't be changed.</span>
                </div>
                {nameMsg && <Note tone={nameMsg.ok ? "ok" : "err"}>{nameMsg.text}</Note>}
                <button type="submit" className="btn primary" disabled={nameBusy || !name.trim() || name.trim() === user?.name}>
                  {nameBusy ? <Spinner label="Saving" /> : <Save size={16} aria-hidden="true" />} Save name
                </button>
              </form>
            </section>

            <section className="panel pad" aria-labelledby="set-pw">
              <h2 id="set-pw" className="jd-h">
                <KeyRound className="ico" aria-hidden="true" /> Password
              </h2>
              <form className="acct-form mt12" onSubmit={changePw}>
                <div className="field">
                  <label htmlFor="pw-cur">Current password</label>
                  <input id="pw-cur" className="input" type="password" autoComplete="current-password" value={pw.current} onChange={(e) => setPw({ ...pw, current: e.target.value })} required />
                </div>
                <div className="field">
                  <label htmlFor="pw-new">New password</label>
                  <input id="pw-new" className="input" type="password" autoComplete="new-password" minLength={8} value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })} required aria-describedby="pw-hint" />
                  <span id="pw-hint" className="hint">
                    At least 8 characters. Changing it logs out every other browser.
                  </span>
                </div>
                <div className="field">
                  <label htmlFor="pw-again">New password again</label>
                  <input id="pw-again" className="input" type="password" autoComplete="new-password" value={pw.again} onChange={(e) => setPw({ ...pw, again: e.target.value })} required />
                </div>
                {pwMsg && <Note tone={pwMsg.ok ? "ok" : "err"}>{pwMsg.text}</Note>}
                <button type="submit" className="btn primary" disabled={pwBusy || !pw.current || !pw.next || !pw.again}>
                  {pwBusy ? <Spinner label="Changing password" /> : <KeyRound size={16} aria-hidden="true" />} Change password
                </button>
              </form>
            </section>
          </div>

          <section className="panel pad mt24" aria-labelledby="set-saved">
            <div className="row spread gap12 wrap">
              <h2 id="set-saved" className="jd-h">
                <FolderOpen className="ico" aria-hidden="true" /> Saved analyses
              </h2>
              <div className="row gap8 wrap">
                <button type="button" className="btn sm" onClick={exportData} disabled={exporting}>
                  {exporting ? <Spinner label="Preparing download" /> : <Download size={14} aria-hidden="true" />} Download my data
                </button>
                <button type="button" className="btn sm" onClick={() => showHistory(true)}>
                  Open My analyses
                </button>
              </div>
            </div>
            {items === null && !loadErr ? (
              <div className="mt12">
                <Spinner label="Loading saved analyses" />
              </div>
            ) : items && items.length === 0 ? (
              <p className="small muted mt12">No saved analyses yet. Analyses you run while logged in are saved automatically.</p>
            ) : (
              <ul className="settings-list mt12" aria-label="Saved analyses">
                {(items ?? []).map((x) => (
                  <li key={x.id}>
                    <div className="grow min0">
                      <b className="ellipsis">{x.source_label}</b>
                      <div className="xs muted ellipsis">
                        {day(x.created)} · {x.top_title ? shortTitle(x.top_title) : "No match"}
                      </div>
                    </div>
                    {confirmDel === x.id ? (
                      <>
                        <span className="small muted">Delete for good?</span>
                        <button type="button" className="btn sm" onClick={() => setConfirmDel(null)}>
                          Keep
                        </button>
                        <button type="button" className="btn sm danger" disabled={busyId === x.id} onClick={() => remove(x.id)}>
                          Delete
                        </button>
                      </>
                    ) : (
                      <>
                        <button type="button" className="btn sm ghost" onClick={() => setConfirmDel(x.id)} aria-label={`Delete analysis of ${x.source_label} from ${day(x.created)}`}>
                          <Trash2 size={14} aria-hidden="true" />
                        </button>
                        <button type="button" className="btn sm" disabled={busyId !== null} onClick={() => open(x.id)}>
                          {busyId === x.id ? <Spinner label="Opening" /> : <FolderOpen size={14} aria-hidden="true" />} Open
                        </button>
                      </>
                    )}
                  </li>
                ))}
              </ul>
            )}
            <p className="xs faint mt12">{info?.storage ?? "Stored on this computer only."} Download my data gives you a JSON file with your profile, saved analyses (including resume text) and roadmap progress.</p>
          </section>

          <section className="panel pad mt24 danger-zone" aria-labelledby="set-del">
            <h2 id="set-del" className="jd-h">
              <ShieldAlert className="ico err" aria-hidden="true" /> Delete account
            </h2>
            <p className="small mt8">
              This permanently deletes your account, all {info?.saved_analyses ?? ""} saved analyses with their resume text, your roadmap progress and every sign-in. It cannot be
              undone. Consider downloading your data first.
            </p>
            <form className="acct-form mt12" onSubmit={deleteAccount}>
              <div className="field">
                <label htmlFor="del-pw">Your password</label>
                <input id="del-pw" className="input" type="password" autoComplete="current-password" value={del.password} onChange={(e) => setDel({ ...del, password: e.target.value })} />
              </div>
              <div className="field">
                <label htmlFor="del-confirm">
                  Type <b>DELETE</b> to confirm
                </label>
                <input id="del-confirm" className="input" value={del.confirm} onChange={(e) => setDel({ ...del, confirm: e.target.value })} autoComplete="off" />
              </div>
              <label className="check">
                <input type="checkbox" checked={del.understood} onChange={(e) => setDel({ ...del, understood: e.target.checked })} />
                <span>I understand that my account and all my saved data will be deleted for good.</span>
              </label>
              {delMsg && <Note tone="err">{delMsg}</Note>}
              <button type="submit" className="btn danger" disabled={!canDelete}>
                {delBusy ? <Spinner label="Deleting account" /> : <Trash2 size={16} aria-hidden="true" />} Delete my account
              </button>
            </form>
          </section>
        </div>
      </main>
    </div>
  );
}
