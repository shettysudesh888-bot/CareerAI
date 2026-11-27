import { LogIn, UserPlus } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Modal, Note, Spinner } from "../components/ui";
import { ApiError } from "../lib/api";
import { authApi, useAuth } from "../lib/auth";

/** Log in / create account dialog. Opened from the home page, the flow header or the workspace sidebar. */
export function AuthDialog() {
  const dialog = useAuth((s) => s.dialog);
  const openDialog = useAuth((s) => s.openDialog);
  const signedIn = useAuth((s) => s.signedIn);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const signup = dialog === "signup";

  useEffect(() => {
    setError(null);
    setPassword("");
  }, [dialog]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const r = signup ? await authApi.signup(name, email, password) : await authApi.login(email, password);
      signedIn(r.token, r.user);
      setName("");
      setEmail("");
      setPassword("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open={dialog !== null}
      onOpenChange={(o) => !o && openDialog(null)}
      title={signup ? "Create your CareerAI account" : "Log in to CareerAI"}
      description={signup ? "Your analyses are saved on this computer so you can come back to them." : "Pick up where you left off with your saved analyses."}
    >
      <form className="acct-form mt16" onSubmit={submit} noValidate>
        {signup && (
          <div className="field">
            <label htmlFor="acct-name">Name</label>
            <input id="acct-name" className="input" autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} required maxLength={80} />
          </div>
        )}
        <div className="field">
          <label htmlFor="acct-email">Email</label>
          <input id="acct-email" className="input" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        </div>
        <div className="field">
          <label htmlFor="acct-pw">Password</label>
          <input
            id="acct-pw"
            className="input"
            type="password"
            autoComplete={signup ? "new-password" : "current-password"}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            minLength={signup ? 8 : undefined}
            aria-describedby={signup ? "acct-pw-hint" : undefined}
          />
          {signup && (
            <span id="acct-pw-hint" className="xs muted">
              At least 8 characters.
            </span>
          )}
        </div>
        {error && <Note tone="err">{error}</Note>}
        <button type="submit" className="btn primary lg block" disabled={busy || !email || !password || (signup && !name.trim())}>
          {busy ? <Spinner label={signup ? "Creating account" : "Logging in"} /> : signup ? <UserPlus size={16} aria-hidden="true" /> : <LogIn size={16} aria-hidden="true" />}
          {signup ? "Create account" : "Log in"}
        </button>
        <p className="small muted acct-switch">
          {signup ? "Already have an account?" : "New to CareerAI?"}{" "}
          <button type="button" className="link" onClick={() => openDialog(signup ? "login" : "signup")}>
            {signup ? "Log in" : "Create an account"}
          </button>
        </p>
      </form>
    </Modal>
  );
}
