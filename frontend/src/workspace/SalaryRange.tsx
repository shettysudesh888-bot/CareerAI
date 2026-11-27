import { IndianRupee } from "lucide-react";
import { formatRange, lakhs, useSalary } from "../lib/salary";
import "../styles/salary.css";

/** Typical pay for one job title in one Indian city, from posted salaries in current Adzuna ads.
 *  Shows nothing when salary data isn't set up (the Jobs page shows one note for that instead). */
export function SalaryRange({ title, city }: { title: string; city: string }) {
  const s = useSalary(title, city);

  if (!s) {
    return (
      <div className="salary loading" aria-busy="true">
        <span className="salary-ico" aria-hidden="true">
          <IndianRupee size={16} />
        </span>
        <span className="muted xs">Checking typical pay…</span>
      </div>
    );
  }
  if (s.status === "not_configured") return null;

  if (s.status === "ok" && s.low != null && s.high != null && s.median != null) {
    return (
      <div className="salary ok">
        <span className="salary-ico" aria-hidden="true">
          <IndianRupee size={16} />
        </span>
        <div className="grow">
          <div className="salary-label">Typical pay</div>
          <div className="salary-range">{formatRange(s.low, s.high)}</div>
          <div className="xs muted">
            Median ₹{lakhs(s.median)} LPA · {s.sample_size} ads with posted pay ·{" "}
            <a href={s.source.url} target="_blank" rel="noopener noreferrer" title="Salary data from the Adzuna API">
              Adzuna
            </a>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="salary none">
      <span className="salary-ico" aria-hidden="true">
        <IndianRupee size={16} />
      </span>
      <span className="xs muted">
        {s.status === "no_data" ? "Not enough ads with posted pay for this role here yet." : "Couldn't load pay data right now."}
      </span>
    </div>
  );
}
