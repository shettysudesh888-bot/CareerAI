import { History, LogIn, LogOut, Settings } from "lucide-react";
import { useAuth } from "../lib/auth";
import { logoutEverything } from "../lib/session";

/** Account controls. `side` renders for the dark workspace sidebar, otherwise for the light flow header. */
export function AccountMenu({ side, onNavigate }: { side?: boolean; onNavigate?: () => void }) {
  const user = useAuth((s) => s.user);
  const checking = useAuth((s) => s.checking);
  const openDialog = useAuth((s) => s.openDialog);
  const showHistory = useAuth((s) => s.showHistory);
  const showAccount = useAuth((s) => s.showAccount);

  if (checking) return null;

  if (!user)
    return side ? (
      <button type="button" className="foot-btn acct-side-btn" onClick={() => openDialog("login")}>
        <LogIn className="ico" aria-hidden="true" size={14} /> Log in to save this analysis
      </button>
    ) : (
      <button type="button" className="btn sm" onClick={() => openDialog("login")}>
        <LogIn size={14} aria-hidden="true" /> Log in
      </button>
    );

  const initial = user.name.trim().charAt(0).toUpperCase() || "?";
  async function out() {
    onNavigate?.();
    await logoutEverything();
  }

  return (
    <div className={side ? "acct-side" : "acct-head"}>
      <span className="acct-avatar" aria-hidden="true">
        {initial}
      </span>
      <span className="acct-name" title={user.email}>
        {user.name}
      </span>
      <button
        type="button"
        className={side ? "foot-btn acct-side-btn" : "btn sm"}
        onClick={() => {
          showHistory(true);
          onNavigate?.();
        }}
      >
        <History size={14} aria-hidden="true" /> My analyses
      </button>
      <button
        type="button"
        className={side ? "foot-btn acct-side-btn" : "btn sm ghost"}
        onClick={() => {
          showAccount(true);
          onNavigate?.();
        }}
        aria-label="Account settings"
      >
        <Settings size={14} aria-hidden="true" /> {side ? "Account settings" : null}
      </button>
      <button type="button" className={side ? "foot-btn acct-side-btn" : "btn sm ghost"} onClick={out} aria-label="Log out">
        <LogOut size={14} aria-hidden="true" /> {side ? "Log out" : null}
      </button>
    </div>
  );
}
