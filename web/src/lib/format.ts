// Turn numbers into friendly text.

export const num = (n: number | null | undefined) =>
  n === null || n === undefined ? "—" : n.toLocaleString("en-US");

export const money = (n: number | null | undefined) =>
  n === null || n === undefined ? "—" : "$" + Math.round(n).toLocaleString("en-US");

// $162,700 -> "$163K"
export const moneyShort = (n: number | null | undefined) => {
  if (n === null || n === undefined) return "—";
  if (n >= 1_000_000) return `$${(n / 1_000_000).toFixed(1)}M`;
  return `$${Math.round(n / 1000)}K`;
};

export const pct = (n: number | null | undefined) =>
  n === null || n === undefined ? "—" : `${Math.round(n * 100)}%`;

// "GOOGLE LLC" -> "Google LLC" only when the whole name is shouting
export function niceName(name: string) {
  if (name !== name.toUpperCase()) return name;
  const keep = new Set(["LLC", "LLP", "INC", "USA", "US", "IBM", "PC", "LP", "II", "III", "IT"]);
  return name
    .toLowerCase()
    .split(" ")
    .map((w) => (keep.has(w.toUpperCase().replace(/[.,]/g, "")) ? w.toUpperCase() : w.charAt(0).toUpperCase() + w.slice(1)))
    .join(" ");
}

// What does the "new hires" number mean for a student?
export function hiringSignal(share: number | null | undefined): { tone: "good" | "mixed" | "low"; text: string } | null {
  if (share === null || share === undefined) return null;
  if (share >= 0.5)
    return { tone: "good", text: "Hires many brand-new H-1B workers — a good sign for students coming from F-1/OPT." };
  if (share >= 0.15)
    return { tone: "mixed", text: "A mix of new hires and renewals of current H-1B workers." };
  return { tone: "low", text: "Mostly renewals or extensions of current H-1B workers — fewer brand-new hires." };
}

export const US_STATES: [string, string][] = [
  ["AL", "Alabama"], ["AK", "Alaska"], ["AZ", "Arizona"], ["AR", "Arkansas"], ["CA", "California"],
  ["CO", "Colorado"], ["CT", "Connecticut"], ["DE", "Delaware"], ["DC", "District of Columbia"],
  ["FL", "Florida"], ["GA", "Georgia"], ["HI", "Hawaii"], ["ID", "Idaho"], ["IL", "Illinois"],
  ["IN", "Indiana"], ["IA", "Iowa"], ["KS", "Kansas"], ["KY", "Kentucky"], ["LA", "Louisiana"],
  ["ME", "Maine"], ["MD", "Maryland"], ["MA", "Massachusetts"], ["MI", "Michigan"], ["MN", "Minnesota"],
  ["MS", "Mississippi"], ["MO", "Missouri"], ["MT", "Montana"], ["NE", "Nebraska"], ["NV", "Nevada"],
  ["NH", "New Hampshire"], ["NJ", "New Jersey"], ["NM", "New Mexico"], ["NY", "New York"],
  ["NC", "North Carolina"], ["ND", "North Dakota"], ["OH", "Ohio"], ["OK", "Oklahoma"], ["OR", "Oregon"],
  ["PA", "Pennsylvania"], ["RI", "Rhode Island"], ["SC", "South Carolina"], ["SD", "South Dakota"],
  ["TN", "Tennessee"], ["TX", "Texas"], ["UT", "Utah"], ["VT", "Vermont"], ["VA", "Virginia"],
  ["WA", "Washington"], ["WV", "West Virginia"], ["WI", "Wisconsin"], ["WY", "Wyoming"],
  ["PR", "Puerto Rico"], ["GU", "Guam"],
];

export const stateName = (code: string | null | undefined) =>
  US_STATES.find(([c]) => c === code)?.[1] ?? code ?? "";
