/**
 * The business profile the templates are filled from. It is a draft kept in
 * this browser; facts worth keeping (agent, EIN, formation date, address)
 * are saved to the ledger as Business details events from the page.
 */

import { default_tax_setup, type Entity, type TaxSetup } from "./taxes.ts";

export interface Member {
  name: string;
  address: string;
  /** Ownership percentage, as typed ("100"). */
  percent: string;
  /** Initial capital contribution, as typed ("$1,000 cash"). */
  contribution: string;
}

export type Management = "member" | "manager";

export interface Profile {
  state: string;
  company: string;
  county: string;
  principal_address: string;
  management: Management;
  /** Managers, one per line (manager-managed only). */
  managers: string;
  members: Member[];
  organizer: string;
  purpose: string;
  /** ISO date the state approved the Articles. */
  formed_on: string;
  ein: string;
  fiscal_year_end: string;
  agent_name: string;
  agent_address: string;
  /** Agent being replaced, for a change-of-agent filing. */
  old_agent: string;
  bank: string;
  tax: TaxSetup;
}

export const empty_member = (): Member => ({
  name: "",
  address: "",
  percent: "",
  contribution: "",
});

export function default_profile(state: string): Profile {
  return {
    state,
    company: "",
    county: "",
    principal_address: "",
    management: "member",
    managers: "",
    members: [empty_member()],
    organizer: "",
    purpose: "Any lawful business",
    formed_on: "",
    ein: "",
    fiscal_year_end: "December 31",
    agent_name: "",
    agent_address: "",
    old_agent: "",
    bank: "",
    tax: default_tax_setup(1),
  };
}

/** Business details event types the profile reads and writes. */
export const EVENT_FIELDS = {
  address: "principal_address",
  ein: "ein",
  "registered-agent": "agent_name",
  "formation-date": "formed_on",
  "fiscal-year": "fiscal_year_end",
  bank: "bank",
} as const satisfies Record<string, keyof Profile>;

/**
 * Fill empty profile fields from current Business details. A registered
 * agent event reads "Name, address"; the part before the first comma is
 * the name.
 */
export function prefill(
  profile: Profile,
  company: string,
  details: Record<string, string>,
): Profile {
  const next = { ...profile };
  if (!next.company) {
    next.company = company;
  }
  for (const [type, field] of Object.entries(EVENT_FIELDS)) {
    const value = details[type];
    if (value !== undefined && value !== "" && !next[field]) {
      if (field === "agent_name") {
        const comma = value.indexOf(",");
        next.agent_name = comma < 0 ? value : value.slice(0, comma).trim();
        next.agent_address ||= comma < 0 ? "" : value.slice(comma + 1).trim();
      } else {
        next[field] = value;
      }
    }
  }
  // The books' tax status wins: it is what Save setup writes.
  const entity = entity_from_status(details["tax-status"] ?? "");
  if (entity) {
    next.tax = { ...next.tax, entity };
  }
  return next;
}

/** Text for a "tax-status" detail. */
export const ENTITY_STATUS: Record<Entity, string> = {
  single: "Single-member LLC (disregarded entity)",
  partnership: "Multi-member LLC taxed as a partnership",
  "s-corp": "LLC taxed as an S corporation",
};

/** The tax treatment a "tax-status" detail describes, if it says. */
export function entity_from_status(status: string): Entity | null {
  const s = status.toLowerCase();
  if (s.includes("s corp") || s.includes("s-corp") || s.includes("1120")) {
    return "s-corp";
  }
  if (s.includes("partnership") || s.includes("multi")) {
    return "partnership";
  }
  if (s.includes("single") || s.includes("disregarded") || s.includes("sole")) {
    return "single";
  }
  return null;
}

/** Members with a name, for templates. */
export const named_members = (p: Profile): Member[] =>
  p.members.filter((m) => m.name.trim() !== "");

/** Manager names, one per line in the form. */
export const manager_list = (p: Profile): string[] =>
  p.managers
    .split("\n")
    .map((s) => s.trim())
    .filter(Boolean);

/** Total ownership typed in, to warn when it isn't 100. */
export function ownership_total(p: Profile): number {
  return named_members(p).reduce((sum, m) => {
    const n = Number.parseFloat(m.percent.replace("%", ""));
    return sum + (Number.isNaN(n) ? 0 : n);
  }, 0);
}

/** Things a template will show as blanks, in the order of the form. */
export function missing(p: Profile): string[] {
  const out: string[] = [];
  if (!p.company.trim()) {
    out.push("company name");
  }
  if (!p.principal_address.trim()) {
    out.push("business address");
  }
  if (named_members(p).length === 0) {
    out.push("at least one member");
  }
  if (p.management === "manager" && manager_list(p).length === 0) {
    out.push("managers");
  }
  if (!p.agent_name.trim()) {
    out.push("statutory agent");
  }
  return out;
}

const STORAGE_PREFIX = "favabooks-business-profile:";

/** The saved draft for one ledger, or null. */
export function load_profile(key: string): Profile | null {
  try {
    const raw = localStorage.getItem(STORAGE_PREFIX + key);
    if (raw === null) {
      return null;
    }
    const parsed = JSON.parse(raw) as Partial<Profile>;
    const base = default_profile(parsed.state ?? "AZ");
    const members = Array.isArray(parsed.members)
      ? parsed.members.map((m) => ({ ...empty_member(), ...m }))
      : base.members;
    const tax = { ...base.tax, ...parsed.tax };
    return { ...base, ...parsed, members, tax };
  } catch {
    return null;
  }
}

export function save_profile(key: string, profile: Profile): void {
  try {
    localStorage.setItem(STORAGE_PREFIX + key, JSON.stringify(profile));
  } catch {
    // Private windows can block storage; the page still works for this visit.
  }
}
