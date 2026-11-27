// India salary ranges from the backend's /api/salary (real Adzuna job ads with a posted salary).
import { useEffect, useState } from "react";

export type SalaryStatus = "ok" | "no_data" | "not_configured" | "error";

export interface Salary {
  status: SalaryStatus;
  title: string;
  location: string;
  currency: "INR";
  period: "year";
  source: { name: string; label: string; url: string };
  low?: number;
  median?: number;
  high?: number;
  sample_size?: number;
  fetched_at?: number;
}

// One request per title and city for the whole page session. Failed requests are dropped so they can retry.
const cache = new Map<string, Promise<Salary>>();

export function fetchSalary(title: string, city: string): Promise<Salary> {
  const key = `${title.trim().toLowerCase()}|${city.trim().toLowerCase()}`;
  let p = cache.get(key);
  if (!p) {
    const q = new URLSearchParams({ title: title.trim(), city: city.trim() });
    p = fetch(`/api/salary?${q}`).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      return r.json() as Promise<Salary>;
    });
    p.catch(() => cache.delete(key));
    cache.set(key, p);
  }
  return p;
}

/** null while loading. A network failure becomes status "error". */
export function useSalary(title: string | undefined, city: string): Salary | null {
  const [state, setState] = useState<{ key: string; value: Salary } | null>(null);
  const key = `${title ?? ""}|${city}`;
  useEffect(() => {
    if (!title) return;
    let live = true;
    fetchSalary(title, city)
      .then((value) => live && setState({ key, value }))
      .catch(
        () =>
          live &&
          setState({
            key,
            value: { status: "error", title, location: city, currency: "INR", period: "year", source: { name: "Adzuna", label: "", url: "https://www.adzuna.in" } },
          }),
      );
    return () => {
      live = false;
    };
  }, [title, city, key]);
  return state && state.key === key ? state.value : null;
}

/** Rupees per year as lakhs per annum: 525000 -> "5.3", 1450000 -> "15". */
export function lakhs(rupees: number): string {
  const l = rupees / 100_000;
  return l < 10 ? l.toFixed(1).replace(/\.0$/, "") : String(Math.round(l));
}

/** "₹5.3–7.8 LPA" */
export function formatRange(low: number, high: number): string {
  return lakhs(low) === lakhs(high) ? `₹${lakhs(low)} LPA` : `₹${lakhs(low)}–${lakhs(high)} LPA`;
}

/** for tests */
export function resetSalaryCache() {
  cache.clear();
}
