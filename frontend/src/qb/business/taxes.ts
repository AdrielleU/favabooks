/**
 * The tax and compliance calendar: dated tasks for one business, built from
 * its tax setup. Federal rules are here; each state kit adds its own
 * (`StateKit.tax_tasks`). Calendar-year businesses only.
 *
 * A task's id is stable ("fed-1040:2025", "az-tpt:2026-03") so a done mark
 * in the ledger (`custom "tax-done" "<id>"`) keeps matching it.
 *
 * Federal dates: IRS estimated tax (Apr 15, Jun 15, Sep 15, Jan 15),
 * Form 1065/1120-S on the 15th of the 3rd month, Form 1040 April 15,
 * Forms 941 at month-end after each quarter, W-2 and 1099-NEC January 31.
 * A date on a weekend moves to the next weekday (holidays are not shifted).
 */

import type { QbTaskDone } from "../api.ts";
import type { Link } from "./types.ts";

export type Entity = "single" | "partnership" | "s-corp";
export type TptFrequency = "none" | "monthly" | "quarterly" | "annual";

export interface TaxSetup {
  entity: Entity;
  contractors: boolean;
  employees: boolean;
  federal_estimates: boolean;
  state_estimates: boolean;
  tpt: TptFrequency;
}

export const default_tax_setup = (members: number): TaxSetup => ({
  entity: members > 1 ? "partnership" : "single",
  contractors: true,
  employees: false,
  federal_estimates: true,
  state_estimates: false,
  tpt: "none",
});

export type Scope = "federal" | "state" | "books";

export interface TaxTask {
  id: string;
  /** ISO due date, already moved off weekends. */
  due: string;
  scope: Scope;
  title: string;
  body: string;
  form?: string;
  link?: Link;
}

/** A state's rules: the tasks for one tax year (calendar year). */
export type StateTaxRules = (setup: TaxSetup, year: number) => TaxTask[];

const IRS_EST: Link = {
  label: "IRS estimated taxes",
  href: "https://www.irs.gov/businesses/small-businesses-self-employed/estimated-taxes",
};
const IRS_PAY: Link = {
  label: "IRS Direct Pay",
  href: "https://www.irs.gov/payments",
};

/** "03" for 3. */
export const pad = (n: number): string => String(n).padStart(2, "0");

/** ISO date for year, month (1-12), day, moved off a weekend. */
export function due(year: number, month: number, day: number): string {
  const d = new Date(Date.UTC(year, month - 1, day));
  const weekday = d.getUTCDay();
  if (weekday === 6) {
    d.setUTCDate(d.getUTCDate() + 2);
  } else if (weekday === 0) {
    d.setUTCDate(d.getUTCDate() + 1);
  }
  return d.toISOString().slice(0, 10);
}

const QUARTERS = ["1st", "2nd", "3rd", "4th"] as const;

/** Estimated payments for tax year `year`: Apr 15, Jun 15, Sep 15, Jan 15. */
export function estimate_dates(year: number): string[] {
  return [
    due(year, 4, 15),
    due(year, 6, 15),
    due(year, 9, 15),
    due(year + 1, 1, 15),
  ];
}

/** Payroll quarter returns: Apr 30, Jul 31, Oct 31, Jan 31. */
export function payroll_quarter_dates(year: number): string[] {
  return [
    due(year, 4, 30),
    due(year, 7, 31),
    due(year, 10, 31),
    due(year + 1, 1, 31),
  ];
}

/** 1099-NEC threshold for payments made in `year`. */
export const nec_threshold = (year: number): number =>
  year >= 2026 ? 2000 : 600;

/** Federal tasks for tax year `year`. */
export function federal_tasks(setup: TaxSetup, year: number): TaxTask[] {
  const y = String(year);
  const out: TaxTask[] = [];

  if (setup.federal_estimates) {
    estimate_dates(year).forEach((date, i) => {
      out.push({
        id: `fed-est-q${String(i + 1)}:${y}`,
        due: date,
        scope: "federal",
        title: `Federal estimated tax, ${QUARTERS[i] ?? ""} quarter ${y}`,
        body: "Pay with Form 1040-ES (IRS Direct Pay or EFTPS). Owed & paid shows how much; recording the payment there ticks this off.",
        form: "1040-ES",
        link: IRS_EST,
      });
    });
  }

  if (setup.contractors) {
    out.push({
      id: `fed-1099:${y}`,
      due: due(year + 1, 1, 31),
      scope: "federal",
      title: `1099-NEC to contractors and the IRS (${y} payments)`,
      body: `Each contractor paid $${nec_threshold(year).toLocaleString("en-US")} or more in ${y} (not corporations, not card payments). File free with IRS IRIS. Expenses → Contractors & 1099s shows who and makes the filing CSV.`,
      form: "1099-NEC",
      link: {
        label: "IRS IRIS",
        href: "https://www.irs.gov/filing/e-file-information-returns-with-iris",
      },
    });
  }

  if (setup.employees) {
    payroll_quarter_dates(year).forEach((date, i) => {
      out.push({
        id: `fed-941-q${String(i + 1)}:${y}`,
        due: date,
        scope: "federal",
        title: `Payroll return Form 941, ${QUARTERS[i] ?? ""} quarter ${y}`,
        body: "Withheld income tax, Social Security and Medicare. Deposits are due monthly or semi-weekly through EFTPS; this is the quarterly return.",
        form: "941",
      });
    });
    out.push({
      id: `fed-w2:${y}`,
      due: due(year + 1, 1, 31),
      scope: "federal",
      title: `W-2s to employees and the SSA, and Form 940 (${y})`,
      body: "W-2/W-3 to the Social Security Administration and copies to employees; Form 940 for federal unemployment tax.",
      form: "W-2, 940",
    });
  }

  if (setup.entity === "partnership") {
    out.push({
      id: `fed-1065:${y}`,
      due: due(year + 1, 3, 15),
      scope: "federal",
      title: `Partnership return Form 1065 and K-1s (${y})`,
      body: "Give each member a Schedule K-1. Need more time? File Form 7004 by this date for 6 more months (September 15). Send your CPA Reports → Export for CPA.",
      form: "1065",
      link: {
        label: "Form 1065 instructions",
        href: "https://www.irs.gov/instructions/i1065",
      },
    });
  } else if (setup.entity === "s-corp") {
    out.push({
      id: `fed-1120s:${y}`,
      due: due(year + 1, 3, 15),
      scope: "federal",
      title: `S corporation return Form 1120-S and K-1s (${y})`,
      body: "Give each owner a Schedule K-1. Form 7004 by this date gives 6 more months (September 15). Owners also need a reasonable salary through payroll.",
      form: "1120-S",
    });
  }

  out.push({
    id: `fed-1040:${y}`,
    due: due(year + 1, 4, 15),
    scope: "federal",
    title: `Your federal income tax return (${y})`,
    body:
      setup.entity === "single"
        ? "Form 1040 with Schedule C (the business's profit) and Schedule SE (self-employment tax). Form 4868 extends filing to October 15, not paying."
        : "Form 1040 with your K-1 income. Form 4868 extends filing to October 15, not paying.",
    form: setup.entity === "single" ? "1040 + Sch. C/SE" : "1040",
    link: IRS_PAY,
  });

  return out;
}

/** Bookkeeping tasks that make the tax dates easy. */
export function books_tasks(year: number): TaxTask[] {
  const y = String(year);
  return [
    {
      id: `books-close:${y}`,
      due: due(year + 1, 1, 20),
      scope: "books",
      title: `Close the books for ${y}`,
      body: "Clear For review, reconcile every account to its December statement, then Settings → Close books.",
    },
    {
      id: `books-cpa:${y}`,
      due: due(year + 1, 2, 15),
      scope: "books",
      title: `Send ${y} to your CPA (or tax software)`,
      body: "Reports → Export for CPA: profit and loss, balance sheet and general ledger for the year.",
    },
  ];
}

export interface TaskStatus extends TaxTask {
  done: QbTaskDone | null;
  /** Days until due (negative when late). */
  days: number;
}

export const START_TASK = "checklist-start";

/**
 * Tasks to show: due on or after the checklist start (or, without one, 90
 * days back) and up to `ahead` days out, oldest first, with done marks.
 * Tax years before the formation year are skipped.
 */
export function checklist(
  tasks_for_year: (year: number) => TaxTask[],
  today: Date,
  done: QbTaskDone[],
  options: { formed_year?: number; ahead?: number } = {},
): { start: string; tasks: TaskStatus[] } {
  const ahead = options.ahead ?? 400;
  const iso_today = today.toISOString().slice(0, 10);
  const start_mark = done.find((d) => d.task === START_TASK);
  const start = start_mark
    ? start_mark.date.toISOString().slice(0, 10)
    : new Date(today.getTime() - 90 * 86_400_000).toISOString().slice(0, 10);
  const until = new Date(today.getTime() + ahead * 86_400_000)
    .toISOString()
    .slice(0, 10);
  const by_task = new Map(done.map((d) => [d.task, d]));
  const this_year = today.getUTCFullYear();
  const seen = new Set<string>();
  const tasks: TaskStatus[] = [];
  for (let year = this_year - 2; year <= this_year + 1; year += 1) {
    if (options.formed_year !== undefined && year < options.formed_year) {
      continue;
    }
    for (const task of tasks_for_year(year)) {
      if (task.due < start || task.due > until || seen.has(task.id)) {
        continue;
      }
      seen.add(task.id);
      const days = Math.round(
        (Date.parse(`${task.due}T00:00:00Z`) -
          Date.parse(`${iso_today}T00:00:00Z`)) /
          86_400_000,
      );
      tasks.push({ ...task, done: by_task.get(task.id) ?? null, days });
    }
  }
  tasks.sort((a, b) => a.due.localeCompare(b.due) || a.id.localeCompare(b.id));
  return { start, tasks };
}

/** Tasks grouped by due month ("2026-04"), in order. */
export function by_month(tasks: TaskStatus[]): [string, TaskStatus[]][] {
  const groups = new Map<string, TaskStatus[]>();
  for (const t of tasks) {
    const key = t.due.slice(0, 7);
    const list = groups.get(key);
    if (list) {
      list.push(t);
    } else {
      groups.set(key, [t]);
    }
  }
  return [...groups.entries()];
}

const ics_text = (s: string) =>
  s
    .replace(/\\/g, "\\\\")
    .replace(/;/g, "\\;")
    .replace(/,/g, "\\,")
    .replace(/\n/g, "\\n");

/** An iCalendar file of tasks (all-day events with a 7-day reminder). */
export function to_ics(tasks: TaxTask[], company: string, stamp: Date): string {
  const now = stamp.toISOString().replace(/[-:]/g, "").replace(/\.\d+/, "");
  const lines = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//Favabooks//Business filings//EN",
    "CALSCALE:GREGORIAN",
    `X-WR-CALNAME:${ics_text(`${company || "Business"} taxes`)}`,
  ];
  for (const t of tasks) {
    const day = t.due.replace(/-/g, "");
    const next = new Date(`${t.due}T00:00:00Z`);
    next.setUTCDate(next.getUTCDate() + 1);
    lines.push(
      "BEGIN:VEVENT",
      `UID:${t.id}@favabooks`,
      `DTSTAMP:${now}`,
      `DTSTART;VALUE=DATE:${day}`,
      `DTEND;VALUE=DATE:${next.toISOString().slice(0, 10).replace(/-/g, "")}`,
      `SUMMARY:${ics_text(t.title)}`,
      `DESCRIPTION:${ics_text(t.body)}`,
      "BEGIN:VALARM",
      "TRIGGER:-P7D",
      "ACTION:DISPLAY",
      `DESCRIPTION:${ics_text(t.title)}`,
      "END:VALARM",
      "END:VEVENT",
    );
  }
  lines.push("END:VCALENDAR");
  return `${lines.join("\r\n")}\r\n`;
}
