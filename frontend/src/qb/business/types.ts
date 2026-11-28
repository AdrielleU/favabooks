/**
 * A state kit: everything the Business filings page knows about forming and
 * keeping an LLC in one US state. Add a state by adding a kit to
 * ./states/index.ts; the page itself stays the same.
 */

import type { Profile } from "./profile.ts";
import type { StateTaxRules } from "./taxes.ts";

export interface Link {
  label: string;
  href: string;
}

/** One step of forming the company, in order. */
export interface Step {
  id: string;
  title: string;
  body: string;
  /** Government or service fee for this step, in dollars. */
  fee?: number;
  /** Official form number, e.g. "L010". */
  form?: string;
  link?: Link;
  /** Id of a template on this page that prepares the step. */
  template?: string;
}

/** Something that comes back every year, or whenever a fact changes. */
export interface Upkeep {
  id: string;
  title: string;
  /** When it is due, in words ("Every year on your agent's date"). */
  when: string;
  body: string;
  fee?: number;
  link?: Link;
  /** Not required in this state: shown greyed, so nobody pays for it. */
  not_required?: boolean;
}

/** Where a filled-in template goes. */
export type TemplateUse = "file" | "keep" | "bank" | "irs";

export interface DocTemplate {
  id: string;
  title: string;
  summary: string;
  use: TemplateUse;
  form?: string;
  link?: Link;
  /** Plain text of the document, filled from the profile. */
  render: (profile: Profile, today: string) => string;
}

export interface AgentService {
  name: string;
  address: string;
  /** County of the agent's street address (decides publication). */
  county: string;
  phone: string;
  site: string;
  order_url: string;
  formation_url: string;
  price_per_year: number;
  includes: string[];
}

/** What a do-it-yourself filing costs, line by line. */
export interface DiyCost {
  label: string;
  amount: number;
  note: string;
  /** Paid every year rather than once. */
  yearly?: boolean;
}

export interface StateKit {
  code: string;
  name: string;
  /** What the state calls a registered agent. */
  agent_term: string;
  agency: Link & { phone: string; filing_url: string };
  agent: AgentService;
  counties: string[];
  /** Counties where the state publishes the formation notice for you. */
  auto_publish_counties: string[];
  steps: Step[];
  upkeep: Upkeep[];
  templates: DocTemplate[];
  diy: DiyCost[];
  /** State tax and filing tasks for one tax year. */
  tax_tasks: StateTaxRules;
  /** Short facts shown next to the tax setup (thresholds and such). */
  tax_notes: string[];
  /** When the fees and rules were last checked against the sources. */
  checked: string;
  sources: Link[];
}
