/** Pure helpers for the Business filings page (tested in qb-business.test.ts). */

import type { QbEvents, QbFormationRow } from "../api.ts";
import type { DiyCost } from "./types.ts";

export const TABS = [
  { id: "overview", label: "Overview" },
  { id: "taxes", label: "Taxes" },
  { id: "owed", label: "Owed & paid" },
  { id: "contracts", label: "Contracts" },
  { id: "start", label: "Start an LLC" },
  { id: "agent", label: "Statutory agent" },
  { id: "templates", label: "Templates" },
  { id: "upkeep", label: "Yearly upkeep" },
] as const;

export type TabId = (typeof TABS)[number]["id"];

export const tab_id = (value: string): TabId =>
  TABS.find((t) => t.id === value)?.id ?? "overview";

/** Current Business details by type ("registered-agent" → its text). */
export function current_details(events: QbEvents): Record<string, string> {
  const out: Record<string, string> = {};
  for (const t of events.types) {
    if (t.current) {
      out[t.type] = t.current.description;
    }
  }
  return out;
}

export interface ProviderSpend {
  payee: string;
  total: number;
  currency: string;
  rows: QbFormationRow[];
}

/** Spending per payee, biggest first. */
export function spend_by_payee(rows: QbFormationRow[]): ProviderSpend[] {
  const by = new Map<string, ProviderSpend>();
  for (const row of rows) {
    const key = row.payee || row.narration;
    let entry = by.get(key);
    if (!entry) {
      entry = { payee: key, total: 0, currency: row.currency, rows: [] };
      by.set(key, entry);
    }
    entry.total += row.amount;
    entry.rows.push(row);
  }
  return [...by.values()].sort((a, b) => b.total - a.total);
}

/** First-year and later-year do-it-yourself cost. */
export function diy_totals(diy: DiyCost[]): {
  first_year: number;
  yearly: number;
} {
  return {
    first_year: diy.reduce((s, c) => s + c.amount, 0),
    yearly: diy
      .filter((c) => c.yearly === true)
      .reduce((s, c) => s + c.amount, 0),
  };
}

/** Whether the agent text names the given agent service. */
export const is_agent = (current: string, name: string): boolean =>
  current.toLowerCase().includes(name.toLowerCase());

/** The payee of the latest agent payment to another service, or "". */
export function old_agent(rows: QbFormationRow[], ours: string): string {
  const other = rows.filter((r) => r.agent && !is_agent(r.payee, ours));
  return other.at(-1)?.payee ?? "";
}

/** Days from `today` to `day` (negative when past). */
export const days_between = (today: Date, day: Date): number =>
  Math.round((day.getTime() - today.getTime()) / 86_400_000);

/** ISO date one year after an ISO date. */
export function next_year(iso: string): string {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCFullYear(d.getUTCFullYear() + 1);
  return d.toISOString().slice(0, 10);
}

const DONE_PREFIX = "favabooks-business-steps:";

export function load_done(key: string): string[] {
  try {
    const raw = localStorage.getItem(DONE_PREFIX + key);
    const parsed: unknown = raw !== null && raw !== "" ? JSON.parse(raw) : [];
    return Array.isArray(parsed)
      ? parsed.filter((s): s is string => typeof s === "string")
      : [];
  } catch {
    return [];
  }
}

export function save_done(key: string, done: string[]): void {
  try {
    localStorage.setItem(DONE_PREFIX + key, JSON.stringify(done));
  } catch {
    // Storage blocked: the checklist still works for this visit.
  }
}
