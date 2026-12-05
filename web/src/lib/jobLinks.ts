// Build "find open jobs" links (LinkedIn, Indeed, Google Jobs, careers page)
// for a company + job title + place. No API keys needed: these are normal search links.

// Legal / generic words that job sites don't use. Removed only from the END of a name.
const TAIL_WORDS = new Set([
  "LLC", "LLP", "LP", "INC", "INCORPORATED", "CORP", "CORPORATION", "CO", "COMPANY", "LTD", "LIMITED",
  "PC", "PLLC", "NA", "USA", "US", "AMERICA", "AMERICAS",
  "SERVICES", "SERVICE", "HOLDINGS", "GROUP", "CORPORATE", "MANAGEMENT", "ENTERPRISES",
  "NATIONAL", "ASSOCIATION", "DEVELOPMENT", "CENTER", "SYSTEMS", "TECHNOLOGY", "AND", "&", "OF", "THE",
]);
// Words that make a name "real" even if they also look generic (keep "Bank" in "U.S. Bank")
const KEEP_IF_ALONE = 1;

/** "Fidelity Technology Group, LLC d/b/a Fidelity Investments" -> "Fidelity Investments"
 *  "Amazon.com Services LLC" -> "Amazon"   ·   "U.S. Bank National Association" -> "U.S. Bank" */
export function searchName(name: string): string {
  let n = name;
  const dba = n.match(/\bd\/?b\/?a\b\s*(.+)$/i); // the public "doing business as" name is what job sites use
  if (dba) n = dba[1];
  n = n.replace(/\.com\b/gi, "").replace(/,/g, " ");
  const words = n.split(/\s+/).filter(Boolean);
  const bare = (w: string) => w.toUpperCase().replace(/\./g, "");
  while (
    words.length > KEEP_IF_ALONE &&
    TAIL_WORDS.has(bare(words[words.length - 1])) &&
    bare(words[words.length - 2] ?? "") !== "OF" // keep "Bank of America", "University of Alabama"
  )
    words.pop();
  return words.join(" ").replace(/[.]+$/, "").trim() || name.trim();
}

/** "SOFTWARE DEVELOPMENT ENGINEER II" -> "software development engineer" */
export function searchRole(title: string): string {
  return title
    .toLowerCase()
    .replace(/\(.*?\)/g, " ")
    .replace(/\b(i{1,3}|iv|v|[1-5]|sr\.?|senior|jr\.?|junior|lead|staff|principal)\b/g, " ")
    .replace(/[^a-z0-9+#/& -]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

export interface JobLink {
  site: string;
  url: string;
}

export function jobLinks(company: string, role = "", place = ""): JobLink[] {
  const co = searchName(company);
  const r = searchRole(role);
  const where = place.trim() || "United States";
  const q = (s: string) => encodeURIComponent(s.replace(/\s+/g, " ").trim());

  return [
    {
      site: "LinkedIn",
      url: `https://www.linkedin.com/jobs/search/?keywords=${q(`${co} ${r}`)}&location=${q(where)}`,
    },
    {
      site: "Indeed",
      url: `https://www.indeed.com/jobs?q=${q(`${r} ${co}`)}&l=${q(place)}`,
    },
    {
      site: "Google Jobs",
      url: `https://www.google.com/search?q=${q(`${co} ${r} jobs ${place}`)}&ibp=htl;jobs`,
    },
    {
      site: "Careers page",
      url: `https://www.google.com/search?q=${q(`${co} careers jobs`)}`,
    },
  ];
}
