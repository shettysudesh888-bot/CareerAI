// Ending a session: "Start over" and "Log out" both clear everything private from this browser tab.
import { api } from "./api";
import { useAuth } from "./auth";
import { useProgress } from "./progress";
import { useApp } from "./store";

/** Deletes the analysis (and any re-analysis draft) from the server's memory. Errors are ignored: the session may have expired. */
async function deleteServerSessions() {
  const s = useApp.getState();
  const ids = new Set([s.analysis?.session_id, s.sessionId].filter(Boolean) as string[]);
  await Promise.all([...ids].map((id) => api.deleteSession(id).catch(() => undefined)));
}

/** Log out: ends the sign-in, then removes the analysis, assistant chat, job-description text, roadmap ticks and
 *  account pages from this tab. Saved analyses and account progress stay in the account. */
export async function logoutEverything(message = "You're logged out. Your saved analyses stay in your account on this computer.") {
  await deleteServerSessions();
  await useAuth.getState().logout();
  useApp.getState().reset();
  await useProgress.getState().setOwner(null);
  useApp.getState().notify(message);
}

/** Start over: clears this analysis. Signed-in users keep their saved analyses and roadmap progress. */
export async function startOver() {
  await deleteServerSessions();
  useApp.getState().reset();
  useAuth.getState().showHistory(false);
}
