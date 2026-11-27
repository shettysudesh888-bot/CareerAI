// India job-search links for LinkedIn, Indeed, Naukri and Internshala.
// CareerAI only builds search URLs. It never fetches, stores or ranks job postings, so nothing here is a live vacancy.

export type Experience = "any" | "fresher" | "experienced";
export type JobType = "fulltime" | "internship";

export interface City {
  name: string;
  /** LinkedIn location text */
  li: string;
  /** Indeed India location text */
  indeed: string;
  /** Naukri city slug (naukri.com/<role>-jobs-in-<slug>) */
  naukri: string;
}

/** Cities shown as quick filters, then the longer list offered as suggestions. "Remote" is handled separately. */
export const MAIN_CITIES: City[] = [
  { name: "Bengaluru", li: "Bengaluru, Karnataka, India", indeed: "Bengaluru, Karnataka", naukri: "bangalore" },
  { name: "Hyderabad", li: "Hyderabad, Telangana, India", indeed: "Hyderabad, Telangana", naukri: "hyderabad" },
  { name: "Pune", li: "Pune, Maharashtra, India", indeed: "Pune, Maharashtra", naukri: "pune" },
  { name: "Chennai", li: "Chennai, Tamil Nadu, India", indeed: "Chennai, Tamil Nadu", naukri: "chennai" },
  { name: "Mumbai", li: "Mumbai, Maharashtra, India", indeed: "Mumbai, Maharashtra", naukri: "mumbai" },
  { name: "Delhi NCR", li: "Delhi, India", indeed: "Delhi", naukri: "delhi-ncr" },
  { name: "Kolkata", li: "Kolkata, West Bengal, India", indeed: "Kolkata, West Bengal", naukri: "kolkata" },
  { name: "Ahmedabad", li: "Ahmedabad, Gujarat, India", indeed: "Ahmedabad, Gujarat", naukri: "ahmedabad" },
];
export const MORE_CITIES: City[] = [
  { name: "Gurugram", li: "Gurugram, Haryana, India", indeed: "Gurgaon, Haryana", naukri: "gurgaon" },
  { name: "Noida", li: "Noida, Uttar Pradesh, India", indeed: "Noida, Uttar Pradesh", naukri: "noida" },
  { name: "Kochi", li: "Kochi, Kerala, India", indeed: "Kochi, Kerala", naukri: "kochi" },
  { name: "Thiruvananthapuram", li: "Thiruvananthapuram, Kerala, India", indeed: "Thiruvananthapuram, Kerala", naukri: "thiruvananthapuram" },
  { name: "Coimbatore", li: "Coimbatore, Tamil Nadu, India", indeed: "Coimbatore, Tamil Nadu", naukri: "coimbatore" },
  { name: "Jaipur", li: "Jaipur, Rajasthan, India", indeed: "Jaipur, Rajasthan", naukri: "jaipur" },
  { name: "Chandigarh", li: "Chandigarh, India", indeed: "Chandigarh", naukri: "chandigarh" },
  { name: "Indore", li: "Indore, Madhya Pradesh, India", indeed: "Indore, Madhya Pradesh", naukri: "indore" },
  { name: "Lucknow", li: "Lucknow, Uttar Pradesh, India", indeed: "Lucknow, Uttar Pradesh", naukri: "lucknow" },
  { name: "Bhubaneswar", li: "Bhubaneswar, Odisha, India", indeed: "Bhubaneswar, Odisha", naukri: "bhubaneswar" },
  { name: "Nagpur", li: "Nagpur, Maharashtra, India", indeed: "Nagpur, Maharashtra", naukri: "nagpur" },
  { name: "Visakhapatnam", li: "Visakhapatnam, Andhra Pradesh, India", indeed: "Visakhapatnam, Andhra Pradesh", naukri: "visakhapatnam" },
  { name: "Mysuru", li: "Mysuru, Karnataka, India", indeed: "Mysore, Karnataka", naukri: "mysuru" },
  { name: "Mangaluru", li: "Mangaluru, Karnataka, India", indeed: "Mangalore, Karnataka", naukri: "mangalore" },
  { name: "Vadodara", li: "Vadodara, Gujarat, India", indeed: "Vadodara, Gujarat", naukri: "vadodara" },
  { name: "Surat", li: "Surat, Gujarat, India", indeed: "Surat, Gujarat", naukri: "surat" },
  { name: "Bhopal", li: "Bhopal, Madhya Pradesh, India", indeed: "Bhopal, Madhya Pradesh", naukri: "bhopal" },
  { name: "Patna", li: "Patna, Bihar, India", indeed: "Patna, Bihar", naukri: "patna" },
  { name: "Guwahati", li: "Guwahati, Assam, India", indeed: "Guwahati, Assam", naukri: "guwahati" },
  { name: "Dehradun", li: "Dehradun, Uttarakhand, India", indeed: "Dehradun, Uttarakhand", naukri: "dehradun" },
];
export const REMOTE = "Remote";

const ALIASES: Record<string, string> = {
  bangalore: "Bengaluru", bengaluru: "Bengaluru", gurgaon: "Gurugram", delhi: "Delhi NCR", "new delhi": "Delhi NCR", ncr: "Delhi NCR",
  bombay: "Mumbai", madras: "Chennai", calcutta: "Kolkata", mysore: "Mysuru", mangalore: "Mangaluru", trivandrum: "Thiruvananthapuram",
  cochin: "Kochi", vizag: "Visakhapatnam", "wfh": REMOTE, "work from home": REMOTE, remote: REMOTE,
};

const slug = (t: string) => t.toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");

/** A city typed by the person, matched to a known Indian city when possible. Anything else is searched as typed, in India. */
export function resolveCity(input: string): City | null {
  const t = input.trim().replace(/,?\s*india$/i, "").trim();
  if (!t) return null;
  const name = ALIASES[t.toLowerCase()] ?? t;
  if (name === REMOTE) return { name: REMOTE, li: "India", indeed: "Remote", naukri: "" };
  const known = [...MAIN_CITIES, ...MORE_CITIES].find((c) => c.name.toLowerCase() === name.toLowerCase());
  return known ?? { name, li: `${name}, India`, indeed: name, naukri: slug(name) };
}

export const placeLabel = (c: City | null) => (!c ? "All India" : c.name === REMOTE ? "Remote, India" : `${c.name}, India`);

export function linkedinUrl(title: string, city: City | null, exp: Experience, type: JobType): string {
  const q = new URLSearchParams({ keywords: title, location: city && city.name !== REMOTE ? city.li : "India" });
  if (city?.name === REMOTE) q.set("f_WT", "2");
  q.set("f_JT", type === "internship" ? "I" : "F");
  // f_E: 1 internship, 2 entry level, 3 associate, 4 mid-senior
  if (type === "internship") q.set("f_E", "1");
  else if (exp === "fresher") q.set("f_E", "2");
  else if (exp === "experienced") q.set("f_E", "3,4");
  return `https://www.linkedin.com/jobs/search/?${q.toString()}`;
}

export function indeedUrl(title: string, city: City | null, exp: Experience, type: JobType): string {
  const q = new URLSearchParams({ q: title, l: city ? city.indeed : "India" });
  q.set("jt", type === "internship" ? "internship" : "fulltime");
  if (type === "fulltime" && exp === "fresher") q.set("explvl", "entry_level");
  if (type === "fulltime" && exp === "experienced") q.set("explvl", "mid_level");
  return `https://in.indeed.com/jobs?${q.toString()}`;
}

export function naukriUrl(title: string, city: City | null, exp: Experience, type: JobType): string {
  const kw = type === "internship" ? `${title} internship` : title;
  const inCity = city && city.name !== REMOTE && city.naukri ? `-in-${city.naukri}` : "";
  const q = new URLSearchParams({ k: kw });
  if (city && city.name !== REMOTE) q.set("l", city.name);
  if (city?.name === REMOTE) q.set("wfhType", "2");
  if (type === "internship" || exp === "fresher") q.set("experience", "0");
  else if (exp === "experienced") q.set("experience", "3");
  return `https://www.naukri.com/${slug(kw)}-jobs${inCity}?${q.toString()}`;
}

/** Internshala keyword search, India-wide (its city filter is set on the site). */
export function internshalaUrl(title: string, type: JobType): string {
  return `https://internshala.com/${type === "internship" ? "internships" : "jobs"}/keywords-${encodeURIComponent(title.toLowerCase())}/`;
}

/** "Data Analytics Scientists" and "Data Analytic Scientist" are the same search: compare word stems. */
export function titleKey(t: string): string {
  return t
    .toLowerCase()
    .replace(/[^a-z0-9+#]+/g, " ")
    .trim()
    .split(" ")
    .map((w) => w.replace(/(ies)$/, "y").replace(/(ics|ic)$/, "ic").replace(/s$/, ""))
    .join(" ");
}

/** O*NET occupation titles are plural ("Data Scientists"); job boards search better with the singular. */
export function searchTitle(t: string): string {
  const s = t.trim();
  if (/\band\b|,|\//i.test(s)) return s;
  return s.replace(/(\w+?)(ies)$/i, "$1y").replace(/(\w+[^s])s$/i, "$1");
}
