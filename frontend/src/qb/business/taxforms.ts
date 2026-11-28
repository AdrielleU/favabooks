/**
 * Tax forms (W-2, 1099s, 1098s): the boxes each form has, and their totals
 * for the estimate. Keep the keys in step with src/fava/qb_taxforms.py.
 */

import type { QbTaxForm } from "../api.ts";

export interface FormBox {
  key: string;
  label: string;
}

/** Boxes per form, in the order they're printed. */
export const FORM_BOXES: Record<string, FormBox[]> = {
  "W-2": [
    { key: "wages", label: "Box 1 Wages, tips, other compensation" },
    { key: "fed_withheld", label: "Box 2 Federal income tax withheld" },
    { key: "ss_wages", label: "Box 3 Social security wages" },
    { key: "medicare_wages", label: "Box 5 Medicare wages and tips" },
    { key: "state_wages", label: "Box 16 State wages" },
    { key: "state_withheld", label: "Box 17 State income tax" },
  ],
  "1099-INT": [
    { key: "interest", label: "Box 1 Interest income" },
    { key: "fed_withheld", label: "Box 4 Federal income tax withheld" },
  ],
  "1099-DIV": [
    { key: "ord_div", label: "Box 1a Total ordinary dividends" },
    { key: "qual_div", label: "Box 1b Qualified dividends" },
    { key: "lt_gain", label: "Box 2a Total capital gain distributions" },
    { key: "fed_withheld", label: "Box 4 Federal income tax withheld" },
  ],
  "1099 (brokerage)": [
    { key: "interest", label: "Interest income (1099-INT box 1)" },
    { key: "ord_div", label: "Ordinary dividends (1099-DIV 1a)" },
    { key: "qual_div", label: "Qualified dividends (1099-DIV 1b)" },
    { key: "lt_gain", label: "Capital gain distributions (1099-DIV 2a)" },
    { key: "fed_withheld", label: "Federal income tax withheld" },
  ],
  "1099-MISC": [
    { key: "other_income", label: "Box 3 Other income" },
    { key: "fed_withheld", label: "Box 4 Federal income tax withheld" },
  ],
  "1099-G": [
    { key: "other_income", label: "Box 1 Unemployment compensation" },
    { key: "fed_withheld", label: "Box 4 Federal income tax withheld" },
  ],
  "1098-E": [
    { key: "student_loan_interest", label: "Box 1 Student loan interest" },
  ],
  "1099-NEC": [
    { key: "nec_income", label: "Box 1 Nonemployee compensation" },
    { key: "fed_withheld", label: "Box 4 Federal income tax withheld" },
  ],
  "1099-K": [
    { key: "k_gross", label: "Box 1a Gross payment card / network payments" },
    { key: "fed_withheld", label: "Box 4 Federal income tax withheld" },
  ],
  "1098": [{ key: "mortgage_interest", label: "Box 1 Mortgage interest" }],
};

export const FORM_TYPES = Object.keys(FORM_BOXES);

/** What each form is for, for a one-owner LLC's owner. */
export const FORM_NOTES: Record<string, string> = {
  "W-2": "Wages from a job (yours or your spouse's). Added to the estimate.",
  "1099-INT": "Bank and brokerage interest. Added to the estimate.",
  "1099-DIV": "Dividends. Added to the estimate.",
  "1099 (brokerage)":
    "A brokerage's combined statement. Interest and dividends are added; enter sales (1099-B) by hand.",
  "1099-MISC": "Other income, e.g. prizes. Added to the estimate.",
  "1099-G": "Unemployment. Added to the estimate.",
  "1098-E": "Student loan interest you paid. Added as a deduction.",
  "1099-NEC":
    "A client's report of what they paid your business. That income is already in your books, so it's only checked against them, not added again.",
  "1099-K":
    "A card processor's or app's report of payments to your business. Already in your books; checked against them, not added again.",
  "1098":
    "Mortgage interest. Only counts if you itemize; add it to itemized deductions yourself.",
};

/** Box keys added into the estimate (the rest are for reference). */
export const ESTIMATE_KEYS = new Set([
  "wages",
  "fed_withheld",
  "state_withheld",
  "ss_wages",
  "medicare_wages",
  "interest",
  "ord_div",
  "qual_div",
  "lt_gain",
  "other_income",
  "student_loan_interest",
]);

/** Sum of each box across a year's forms. */
export function form_totals(
  forms: QbTaxForm[],
  year: number,
): Record<string, number> {
  const out: Record<string, number> = {};
  for (const form of forms) {
    if (form.tax_year !== year) {
      continue;
    }
    for (const [key, value] of Object.entries(form.fields)) {
      const n = Number(value);
      if (Number.isFinite(n)) {
        out[key] = (out[key] ?? 0) + n;
      }
    }
  }
  return out;
}

/** The main amount of a form, for lists. */
export function headline(form: QbTaxForm): number {
  const first = FORM_BOXES[form.form]?.[0]?.key;
  const value =
    first !== undefined && first !== "" ? form.fields[first] : undefined;
  return Number(value ?? 0) || 0;
}
