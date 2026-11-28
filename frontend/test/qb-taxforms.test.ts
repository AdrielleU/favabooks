import { deepEqual, equal, ok } from "node:assert/strict";
import { test } from "node:test";

import type { QbTaxBooks, QbTaxForm } from "../src/qb/api.ts";
import { engine_inputs, estimate } from "../src/qb/business/owed.ts";
import { compute } from "../src/qb/business/tax_engine.ts";
import {
  ESTIMATE_KEYS,
  FORM_BOXES,
  FORM_NOTES,
  FORM_TYPES,
  form_totals,
  headline,
} from "../src/qb/business/taxforms.ts";

const books = (income: number, expenses: number): QbTaxBooks => ({
  income,
  expenses,
  uncategorized: 0,
  to_review: 0,
});

const form = (
  type: string,
  fields: Record<string, string>,
  tax_year = 2026,
): QbTaxForm => ({
  entry_hash: `${type}${JSON.stringify(fields)}`,
  date: new Date("2026-02-01T00:00:00Z"),
  path: "",
  form: type,
  payer: "",
  tax_year,
  fields,
});

test("every form has boxes and a note", () => {
  for (const type of FORM_TYPES) {
    ok((FORM_BOXES[type] ?? []).length > 0, type);
    ok(FORM_NOTES[type] !== undefined && FORM_NOTES[type] !== "", type);
  }
  ok(!ESTIMATE_KEYS.has("nec_income"));
  ok(!ESTIMATE_KEYS.has("k_gross"));
});

test("totals and headlines", () => {
  const w2 = form("W-2", { wages: "50000.00", fed_withheld: "5000.00" });
  const forms = [
    w2,
    form("W-2", { wages: "10000.00", fed_withheld: "x" }),
    form("W-2", { wages: "99.00" }, 2025),
    form("1099-NEC", { nec_income: "4500.00" }),
  ];
  deepEqual(form_totals(forms, 2026), {
    wages: 60000,
    fed_withheld: 5000,
    nec_income: 4500,
  });
  equal(headline(w2), 50000);
  equal(headline(form("1099-INT", {})), 0);
  equal(headline(form("W-4", { wages: "1.00" })), 0);
});

test("forms add into the estimate, NEC/K don't", () => {
  const forms = [
    form("W-2", {
      wages: "40000.00",
      fed_withheld: "3000.00",
      ss_wages: "41000.00",
      medicare_wages: "41000.00",
      state_withheld: "800.00",
    }),
    form("1099-INT", { interest: "100.00" }),
    form("1099-NEC", { nec_income: "9999.00" }),
    form("1098-E", { student_loan_interest: "600.00" }),
  ];
  const i = engine_inputs(
    2026,
    books(60000, 10000),
    { wages: "5000" },
    [],
    1,
    forms,
  );
  equal(i.wages, 45000);
  equal(i.fedWithheld, 3000);
  equal(i.ssWages, 41000);
  equal(i.medicareWages, 41000);
  equal(i.stateWithheld, 800);
  equal(i.interest, 100);
  equal(i.studentLoanInterest, 600);
  equal(i.bizGross, 60000);
  // W-2 wages over the SS base reduce SE tax: the estimate uses them.
  const with_forms = estimate(
    2026,
    books(60000, 10000),
    books(0, 0),
    {},
    {},
    [],
    1,
    forms,
  );
  const without = estimate(
    2026,
    books(60000, 10000),
    books(0, 0),
    {},
    {},
    [],
    1,
  );
  ok(with_forms.result.fedTotal > without.result.fedTotal);
  equal(with_forms.result.fedPayments, 3000);

  // Last year's forms make last year's tax computable for the safe harbor.
  const last = [form("W-2", { wages: "30000.00" }, 2025)];
  const prior = estimate(2026, books(1, 0), books(0, 0), {}, {}, [], 1, last);
  equal(prior.prior_source, "books");
  equal(prior.prior_fed, compute({ year: 2025, wages: 30000 }).fedTotal);
});
