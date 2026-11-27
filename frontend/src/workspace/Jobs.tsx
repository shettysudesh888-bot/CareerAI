import { Briefcase, ExternalLink, GraduationCap, MapPin, Search, Sparkles } from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Note, Seg, Spinner, StrengthChip, Summary } from "../components/ui";
import { api } from "../lib/api";
import { shortTitle } from "../lib/format";
import {
  indeedUrl, internshalaUrl, linkedinUrl, MAIN_CITIES, MORE_CITIES, naukriUrl, placeLabel, REMOTE, resolveCity, searchTitle, titleKey,
  type Experience, type JobType,
} from "../lib/jobLinks";
import { useSalary } from "../lib/salary";
import { useApp, useSelectedCareer, workspaceSession } from "../lib/store";
import type { Jobs as JobsT } from "../lib/types";
import { SalaryRange } from "./SalaryRange";

/** CareerAI's job search is India-only. */
const COUNTRY = "in";
const CARD_COUNT = 6;

const STAGE_TO_EXP: Record<string, Experience> = { fresher: "fresher", experienced: "experienced" };

export function Jobs() {
  const sessionId = useApp(workspaceSession);
  const handleError = useApp((s) => s.handleError);
  const prefLocation = useApp((s) => s.analysis?.preferences.location ?? "");
  const stage = useApp((s) => s.analysis?.preferences.experience_stage ?? "");
  const c = useSelectedCareer()!;
  const [city, setCity] = useState(prefLocation);
  const [draft, setDraft] = useState(prefLocation);
  const [exp, setExp] = useState<Experience>(STAGE_TO_EXP[stage] ?? "any");
  const [type, setType] = useState<JobType>("fulltime");
  const [jobs, setJobs] = useState<JobsT | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const place = resolveCity(city);

  // The backend supplies the job titles to search for this career (O*NET titles); the links are built here for India.
  useEffect(() => {
    if (!sessionId) return;
    let live = true;
    setBusy(true);
    setErr(null);
    api
      .jobs(sessionId, c.code, city.trim(), COUNTRY)
      .then((j) => live && setJobs(j))
      .catch((e) => live && setErr(handleError(e)))
      .finally(() => live && setBusy(false));
    return () => {
      live = false;
    };
  }, [sessionId, c.code, city, handleError]);

  // Six distinct titles: the career's own title first, then the backend's searches, then O*NET's other titles.
  const titles = useMemo(() => {
    const seen = new Set<string>();
    const out: { title: string; main: boolean }[] = [];
    const add = (raw: string, main = false) => {
      const title = main ? searchTitle(shortTitle(raw)) : shortTitle(raw).trim();
      const k = titleKey(title);
      if (!k || seen.has(k) || out.length >= CARD_COUNT) return;
      seen.add(k);
      out.push({ title, main });
    };
    add(c.title, true);
    (jobs?.keywords ?? []).forEach((t) => add(t));
    [...c.sample_job_titles, ...(c.custom_analysis?.sample_job_titles ?? [])].forEach((t) => add(t));
    return out;
  }, [jobs, c]);

  const cards = titles.map((t) => ({
    ...t,
    linkedin: linkedinUrl(t.title, place, exp, type),
    indeed: indeedUrl(t.title, place, exp, type),
    naukri: naukriUrl(t.title, place, exp, type),
    internshala: internshalaUrl(t.title, type),
  }));

  const skills = c.evidence.skills_evidenced.slice(0, 4);
  // Same cached lookup as the first card; tells us whether salary data is set up.
  const salaryProbe = useSalary(type === "fulltime" ? cards[0]?.title : undefined, place?.name === REMOTE ? "" : place?.name ?? "");
  const salaryCity = place && place.name !== REMOTE ? place.name : "";

  function apply(e: FormEvent) {
    e.preventDefault();
    const r = resolveCity(draft);
    setCity(r?.name ?? "");
    setDraft(r?.name ?? "");
  }
  const pick = (name: string) => (setCity(name), setDraft(name));
  const isOn = (name: string) => (place?.name ?? "").toLowerCase() === name.toLowerCase();
  const expLabel = exp === "fresher" ? "Fresher" : exp === "experienced" ? "Experienced" : "Any experience";

  return (
    <>
      <Summary
        kicker="Job search · India"
        main={
          <>
            {cards.length} roles to search · {shortTitle(c.title)}
          </>
        }
        meaning={
          <>
            {type === "internship" ? "Internship" : "Full-time"} searches in {placeLabel(place)} ({expLabel.toLowerCase()}) on LinkedIn, Indeed, Naukri and Internshala.
            CareerAI builds the searches; it doesn't store or rank job postings.
          </>
        }
        actions={
          cards[0] ? (
            <a className="btn primary" href={cards[0].naukri} target="_blank" rel="noopener noreferrer">
              Search Naukri <ExternalLink size={14} aria-hidden="true" />
            </a>
          ) : undefined
        }
      />

      <section className="job-filter" aria-label="Job search filters">
        <div className="row gap8 wrap">
          <span className="label row gap6">
            <MapPin size={16} aria-hidden="true" /> City
          </span>
          <div className="city-chips" role="group" aria-label="Cities">
            <button type="button" aria-pressed={!place} onClick={() => pick("")}>
              All India
            </button>
            {MAIN_CITIES.map((x) => (
              <button key={x.name} type="button" aria-pressed={isOn(x.name)} onClick={() => pick(x.name)}>
                {x.name}
              </button>
            ))}
            <button type="button" aria-pressed={isOn(REMOTE)} onClick={() => pick(REMOTE)}>
              Remote
            </button>
          </div>
        </div>
        <form className="row gap8 mt12 wrap" onSubmit={apply}>
          <label htmlFor="job-city" className="sr-only">
            Other Indian city
          </label>
          <input
            id="job-city"
            className="input job-city"
            list="india-cities"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder="Other city, for example Kochi"
            maxLength={60}
          />
          <datalist id="india-cities">
            {MORE_CITIES.map((x) => (
              <option key={x.name} value={x.name} />
            ))}
          </datalist>
          <button type="submit" className="btn" disabled={busy}>
            {busy ? <Spinner label="Updating searches" /> : <Search size={16} aria-hidden="true" />} Apply
          </button>
          <span className="chip ac">Country: India</span>
        </form>
        <div className="job-toggles mt16">
          <div>
            <span className="label">Experience</span>
            <Seg
              label="Experience level"
              value={exp}
              onChange={setExp}
              options={[
                { v: "any", label: "Any" },
                { v: "fresher", label: "Fresher" },
                { v: "experienced", label: "Experienced" },
              ]}
            />
          </div>
          <div>
            <span className="label">Job type</span>
            <Seg
              label="Job type"
              value={type}
              onChange={setType}
              options={[
                { v: "fulltime", label: "Full-time" },
                { v: "internship", label: "Internship" },
              ]}
            />
          </div>
        </div>
      </section>

      {err && (
        <div className="mt12">
          <Note tone="err">{err}</Note>
        </div>
      )}

      <section className="job-context" aria-label="About this career">
        <span className="row gap6">
          <b>{shortTitle(c.title)}</b> <StrengthChip strength={c.strength} />
        </span>
        {c.job_zone && (
          <span className="row gap4 small muted">
            <GraduationCap size={14} aria-hidden="true" /> Job Zone {c.job_zone.zone} of 5
          </span>
        )}
        {skills.length > 0 && (
          <span className="row gap6 wrap small">
            <Sparkles size={13} aria-hidden="true" className="faint" /> Your evidenced skills:
            {skills.map((s) => (
              <span key={s} className="tag">
                {s}
              </span>
            ))}
          </span>
        )}
      </section>

      <section className="job-grid" aria-label="Roles to search" aria-busy={busy}>
        {cards.map((j) => (
          <article key={j.title} className="job-card">
            <div className="row gap12" style={{ alignItems: "flex-start" }}>
              <span className="job-ico" aria-hidden="true">
                <Briefcase size={18} />
              </span>
              <div className="grow min0">
                <h3 className="job-title">{j.title}</h3>
                <div className="xs muted row gap6 mt4 wrap">
                  <span className="row gap4">
                    <MapPin size={12} aria-hidden="true" /> {placeLabel(place)}
                  </span>
                  <span className="tag xs">{j.main ? "Main O*NET title" : "Also called"}</span>
                  <span className="tag xs">{type === "internship" ? "Internship" : expLabel}</span>
                </div>
              </div>
            </div>
            {type === "fulltime" ? (
              <SalaryRange title={j.title} city={salaryCity} />
            ) : (
              <p className="xs muted mt12">Internship stipends are listed on each site. CareerAI doesn't estimate them.</p>
            )}
            <div className="job-acts four">
              <a className="btn sm li" href={j.linkedin} target="_blank" rel="noopener noreferrer" aria-label={`Search LinkedIn for ${j.title} in ${placeLabel(place)} (opens in a new tab)`}>
                LinkedIn <ExternalLink size={13} aria-hidden="true" />
              </a>
              <a className="btn sm ind" href={j.indeed} target="_blank" rel="noopener noreferrer" aria-label={`Search Indeed for ${j.title} in ${placeLabel(place)} (opens in a new tab)`}>
                Indeed <ExternalLink size={13} aria-hidden="true" />
              </a>
              <a className="btn sm nau" href={j.naukri} target="_blank" rel="noopener noreferrer" aria-label={`Search Naukri for ${j.title} in ${placeLabel(place)} (opens in a new tab)`}>
                Naukri <ExternalLink size={13} aria-hidden="true" />
              </a>
              <a className="btn sm ish" href={j.internshala} target="_blank" rel="noopener noreferrer" aria-label={`Search Internshala for ${j.title} across India (opens in a new tab)`}>
                Internshala <ExternalLink size={13} aria-hidden="true" />
              </a>
            </div>
          </article>
        ))}
      </section>
      {type === "fulltime" && salaryProbe?.status === "not_configured" && (
        <div className="mt12">
          <Note>Salary ranges are off. Add a free Adzuna API key to the CareerAI .env file to show typical pay on each card.</Note>
        </div>
      )}
      <p className="xs faint mt16">
        CareerAI generates pre-filtered search queries; it does not store or track job postings, and results are controlled by each site. Internshala opens an India-wide
        keyword search; set the city on Internshala itself. These are searches, not verified vacancies.
      </p>
      {type === "fulltime" && salaryProbe && salaryProbe.status !== "not_configured" && (
        <p className="xs faint mt4">
          Typical pay is the middle half of salaries posted in current India job ads for that title and city, shown in lakhs per year. Ads without a posted salary and
          salary estimates are left out.{" "}
          <a href="https://www.adzuna.in" target="_blank" rel="noopener noreferrer">
            Salary data from the Adzuna API
          </a>
          .
        </p>
      )}
    </>
  );
}
