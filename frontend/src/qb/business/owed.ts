/**
 * Owed vs. paid: turns the books, the personal inputs and the recorded
 * payments into estimate inputs, and works out the quarterly estimated tax
 * plan (the IRS safe harbor: 90% of this year's tax, or 100% of last
 * year's, 110% when last year's AGI was over $150,000).
 */

import type { QbTaxBooks, QbTaxForm, QbTaxPayment } from "../api.ts";
import {
  compute,
  type FilingStatus,
  type TaxInputs,
  type TaxResult,
} from "./tax_engine.ts";
import { estimate_dates } from "./taxes.ts";
import { form_totals } from "./taxforms.ts";

/** Tax-form boxes that add into the estimate, by engine input. */
const FORM_ENGINE: [string, keyof TaxInputs][] = [
  ["wages", "wages"],
  ["fed_withheld", "fedWithheld"],
  ["state_withheld", "stateWithheld"],
  ["ss_wages", "ssWages"],
  ["medicare_wages", "medicareWages"],
  ["interest", "interest"],
  ["ord_div", "ordDiv"],
  ["qual_div", "qualDiv"],
  ["lt_gain", "ltGain"],
  ["other_income", "otherIncome"],
  ["student_loan_interest", "studentLoanInterest"],
];

/** Personal inputs, by the key stored in the ledger. */
export const INPUT_FIELDS = [
  { key: "wages", label: "W-2 wages (box 1), full year", engine: "wages" },
  {
    key: "fed_withheld",
    label: "Federal tax withheld from W-2s",
    engine: "fedWithheld",
  },
  {
    key: "state_withheld",
    label: "Arizona tax withheld from W-2s",
    engine: "stateWithheld",
  },
  { key: "interest", label: "Interest (1099-INT)", engine: "interest" },
  {
    key: "ord_div",
    label: "Ordinary dividends (1099-DIV 1a)",
    engine: "ordDiv",
  },
  {
    key: "qual_div",
    label: "Qualified dividends (1099-DIV 1b)",
    engine: "qualDiv",
  },
  { key: "st_gain", label: "Short-term capital gain (loss)", engine: "stGain" },
  { key: "lt_gain", label: "Long-term capital gain (loss)", engine: "ltGain" },
  { key: "other_income", label: "Other income", engine: "otherIncome" },
  {
    key: "hsa_direct",
    label: "HSA contributions (not through payroll)",
    engine: "hsaDirect",
  },
  {
    key: "student_loan_interest",
    label: "Student loan interest",
    engine: "studentLoanInterest",
  },
  {
    key: "other_adjustments",
    label: "Other adjustments (IRA, ...)",
    engine: "otherAdjustments",
  },
  {
    key: "itemized",
    label: "Itemized deductions (if more than standard)",
    engine: "itemized",
  },
] as const satisfies readonly {
  key: string;
  label: string;
  engine: keyof TaxInputs;
}[];

/** "$60,000" → 60000; blank or junk → 0. */
export function to_number(value: string | undefined): number {
  if (value === undefined || value === "") {
    return 0;
  }
  let s = value.replace(/[$,\s]/g, "");
  if (/^\(.*\)$/.test(s)) {
    s = `-${s.slice(1, -1)}`;
  }
  const n = Number.parseFloat(s);
  return Number.isFinite(n) ? n : 0;
}

export const filing_status = (value: string | undefined): FilingStatus =>
  value === "mfj" || value === "hoh" ? value : "single";

/** Day of the year, 1-366. */
function day_of_year(day: Date): number {
  const start = Date.UTC(day.getUTCFullYear(), 0, 1);
  return Math.floor((day.getTime() - start) / 86_400_000) + 1;
}

/** Full-year factor for a year in progress (1 for a finished year). */
export function projection_factor(year: number, today: Date): number {
  if (year !== today.getUTCFullYear()) {
    return 1;
  }
  const days = year % 4 === 0 ? 366 : 365;
  return days / Math.max(day_of_year(today), 30);
}

/** Payments for one tax year and jurisdiction. */
export const payments_for = (
  payments: QbTaxPayment[],
  year: number,
  jurisdiction: string,
): QbTaxPayment[] =>
  payments.filter(
    (p) => p.tax_year === year && p.jurisdiction === jurisdiction,
  );

const total = (payments: QbTaxPayment[]) =>
  payments.reduce((s, p) => s + p.amount, 0);

/** Estimate inputs for a year from the books, inputs and payments. */
export function engine_inputs(
  year: number,
  books: QbTaxBooks,
  inputs: Record<string, string>,
  payments: QbTaxPayment[],
  factor = 1,
  forms: QbTaxForm[] = [],
): Partial<TaxInputs> {
  const out: Partial<TaxInputs> = {
    year,
    status: filing_status(inputs.status),
    dependents: to_number(inputs.dependents),
    age65Count: to_number(inputs.age65),
    bizGross: books.income * factor,
    bizExpenses: (books.expenses + to_number(inputs.biz_adjust)) * factor,
    estPayments: total(payments_for(payments, year, "federal")),
    stateEstPayments: total(payments_for(payments, year, "AZ")),
    state: "az",
  };
  for (const field of INPUT_FIELDS) {
    out[field.engine] = to_number(inputs[field.key]);
  }
  // Checked W-2s, 1099s and 1098s add to what's typed in.
  const totals = form_totals(forms, year);
  for (const [key, engine] of FORM_ENGINE) {
    const amount = totals[key];
    if (amount !== undefined && amount !== 0) {
      (out as Record<string, unknown>)[engine] =
        ((out[engine] as number | undefined) ?? 0) + amount;
    }
  }
  return out;
}

export interface Estimate {
  result: TaxResult;
  /** Last year's federal and state tax, and where they came from. */
  prior_fed: number | null;
  prior_state: number | null;
  prior_source: "return" | "books" | "none";
  prior_high_income: boolean;
}

/** This year's estimate and last year's tax for the safe harbor. */
export function estimate(
  year: number,
  books: QbTaxBooks,
  prior_books: QbTaxBooks,
  inputs: Record<string, string>,
  prior_inputs: Record<string, string>,
  payments: QbTaxPayment[],
  factor: number,
  forms: QbTaxForm[] = [],
): Estimate {
  const result = compute(
    engine_inputs(year, books, inputs, payments, factor, forms),
  );
  const typed_fed = inputs.prior_fed_tax?.trim();
  const typed_state = inputs.prior_state_tax?.trim();
  let prior_fed: number | null =
    typed_fed !== undefined && typed_fed !== "" ? to_number(typed_fed) : null;
  let prior_state: number | null =
    typed_state !== undefined && typed_state !== ""
      ? to_number(typed_state)
      : null;
  let prior_source: Estimate["prior_source"] =
    prior_fed !== null ? "return" : "none";
  let prior_high_income = inputs.prior_agi_over_150k === "yes";
  // The books alone leave out W-2s and other personal income, so last
  // year's tax is only worked out once last year's inputs are saved.
  const has_prior =
    Object.keys(prior_inputs).length > 0 ||
    forms.some((f) => f.tax_year === year - 1);
  if (has_prior && (prior_fed === null || prior_state === null)) {
    const last = compute(
      engine_inputs(year - 1, prior_books, prior_inputs, payments, 1, forms),
    );
    if (prior_fed === null) {
      prior_fed = last.fedTotal;
      prior_source = "books";
      prior_high_income ||= last.agi > 150_000;
    }
    prior_state ??= last.state.tax;
  }
  return { result, prior_fed, prior_state, prior_source, prior_high_income };
}

export interface QuarterRow {
  quarter: number;
  due: string;
  /** Paid by this date to keep pace with the full estimated tax. */
  target: number;
  /** Least paid by this date to avoid an underpayment penalty. */
  minimum: number;
  /** Paid for the year by this date. */
  paid: number;
  /** Still to pay to keep pace (0 when covered). */
  short: number;
}

export interface QuarterPlan {
  /** Safe-harbor total for the year, withholding included. */
  required: number;
  /** Part of `required` left for estimated payments after withholding. */
  from_estimates: number;
  /** The full estimated tax left after withholding. */
  full: number;
  basis: "prior" | "current";
  rows: QuarterRow[];
}

/**
 * Quarterly targets: pacing toward the full estimated tax (no bill in
 * April), and the cheapest safe harbor (no penalty). `prior` is last year's
 * total tax (null if unknown); `high_income` applies 110%.
 */
export function quarter_plan(
  year: number,
  current: number,
  prior: number | null,
  high_income: boolean,
  withheld: number,
  payments: QbTaxPayment[],
): QuarterPlan {
  const this_year = Math.max(0, 0.9 * current);
  const last_year =
    prior === null ? null : Math.max(0, prior) * (high_income ? 1.1 : 1);
  const use_prior = last_year !== null && last_year < this_year;
  const required = use_prior ? last_year : this_year;
  const from_estimates = Math.max(0, required - withheld);
  const full = Math.max(0, current - withheld);
  const rows = estimate_dates(year).map((due, i) => {
    const target = (full * (i + 1)) / 4;
    const minimum = (from_estimates * (i + 1)) / 4;
    const paid = payments
      .filter((p) => p.date.toISOString().slice(0, 10) <= due)
      .reduce((s, p) => s + p.amount, 0);
    return {
      quarter: i + 1,
      due,
      target,
      minimum,
      paid,
      short: Math.max(0, target - paid),
    };
  });
  return {
    required,
    from_estimates,
    full,
    basis: use_prior ? "prior" : "current",
    rows,
  };
}

/** Guess the kind and tax year of a payment made on `date`. */
export function guess_kind(date: Date): { kind: string; tax_year: number } {
  const y = date.getUTCFullYear();
  const md = date.toISOString().slice(5, 10);
  if (md <= "01-31") {
    return { kind: "est-q4", tax_year: y - 1 };
  }
  if (md <= "04-30") {
    return { kind: "est-q1", tax_year: y };
  }
  if (md <= "06-30") {
    return { kind: "est-q2", tax_year: y };
  }
  if (md <= "09-30") {
    return { kind: "est-q3", tax_year: y };
  }
  return { kind: "est-q4", tax_year: y };
}

export const KIND_LABELS: Record<string, string> = {
  "est-q1": "Estimated, 1st quarter",
  "est-q2": "Estimated, 2nd quarter",
  "est-q3": "Estimated, 3rd quarter",
  "est-q4": "Estimated, 4th quarter",
  balance: "Balance due with the return",
  extension: "Extension payment",
};
