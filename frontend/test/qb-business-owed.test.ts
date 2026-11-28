import { deepEqual, equal, ok } from "node:assert/strict";
import { test } from "node:test";

import type { QbTaxBooks, QbTaxPayment } from "../src/qb/api.ts";
import {
  engine_inputs,
  estimate,
  filing_status,
  guess_kind,
  payments_for,
  projection_factor,
  quarter_plan,
  to_number,
} from "../src/qb/business/owed.ts";
import { compute, money } from "../src/qb/business/tax_engine.ts";

const d = (iso: string) => new Date(`${iso}T00:00:00Z`);
const close = (a: number, b: number) => {
  ok(Math.abs(a - b) < 0.005, `${String(a)} ≈ ${String(b)}`);
};

const books = (income: number, expenses: number): QbTaxBooks => ({
  income,
  expenses,
  uncategorized: 0,
  to_review: 0,
});
const pay = (
  date: string,
  amount: number,
  over: Partial<QbTaxPayment> = {},
): QbTaxPayment => ({
  entry_hash: date,
  date: d(date),
  jurisdiction: "federal",
  kind: "est-q1",
  tax_year: 2026,
  task: "",
  amount,
  payee: "IRS",
  narration: "",
  document: "",
  confirmation: "",
  guessed: false,
  ...over,
});

test("engine matches TaxAssistUS reference values", () => {
  // Reference numbers from taxassistus tools/tax_engine.js.
  const a = compute({ year: 2026, bizGross: 60000, bizExpenses: 10000 });
  close(a.fedTotal, 9732.0658);
  close(a.seTax, 7064.775);
  close(a.qbi, 6073.5225);
  close(a.agi, 46467.6125);
  close(a.state.tax, 759.1903125);
  equal(a.marginal, 0.12);
  const b = compute({
    year: 2025,
    status: "mfj",
    wages: 120000,
    fedWithheld: 9000,
    bizGross: 30000,
    bizExpenses: 5000,
    dependents: 2,
    estPayments: 2000,
  });
  close(b.fedTotal, 12519.5374);
  close(b.fedBalance, 1519.5374);
  close(b.state.tax, 2793.34515625);
  ok(b.warnings.some((w) => w.includes("underpayment penalty")));
  const c = compute({ year: 2030 });
  ok(c.fallback);
  equal(c.year, 2026);
  ok(compute({ year: 1990 }).fallback);
  equal(compute({ state: "none", bizGross: 1000 }).state.tax, 0);
  equal(money(-5), "-$5.00");
});

test("engine notes and branches", () => {
  const loss = compute({ bizGross: 1000, bizExpenses: 5000, stGain: -9000 });
  ok(loss.notes.some((n) => n.includes("Business loss")));
  ok(loss.notes.some((n) => n.includes("limited to $3,000")));
  const sli = compute({ wages: 92000, studentLoanInterest: 2500 });
  ok(sli.notes.some((n) => n.includes("phased out")));
  const rich = compute({
    bizGross: 600000,
    interest: 50000,
    ltGain: 100000,
    qualDiv: 20000,
  });
  ok(rich.warnings.some((w) => w.includes("QBI")));
  ok(rich.lines.some(([l, v]) => l === "Net investment income tax" && v > 0));
  const kids = compute({ wages: 20000, dependents: 3 });
  ok(kids.notes.some((n) => n.includes("refundable")));
  const senior = compute({ age65Count: 1, wages: 50000, itemized: 90000 });
  ok(senior.useItemized);
  ok(senior.lines.some(([l]) => l === "Itemized deductions"));
  ok(
    compute({ extraPretax: 1000, wages: 5000 }).lines[0]?.[0].includes(
      "pre-tax",
    ) === true,
  );
  equal(compute({ status: "nope" as "single" }).deduction, 16100);
  ok(compute({ year: 2024 }).notes.every((n) => !n.includes("Arizona 2024")));
});

test("inputs from the books", () => {
  equal(to_number("$60,000"), 60000);
  equal(to_number("(1,200.50)"), -1200.5);
  equal(to_number("abc"), 0);
  equal(to_number(undefined), 0);
  equal(filing_status("mfj"), "mfj");
  equal(filing_status("hoh"), "hoh");
  equal(filing_status("x"), "single");

  equal(projection_factor(2025, d("2026-03-01")), 1);
  close(projection_factor(2026, d("2026-07-02")), 365 / 183);
  close(projection_factor(2026, d("2026-01-05")), 365 / 30);
  close(projection_factor(2028, d("2028-12-31")), 1);

  const payments = [
    pay("2026-04-15", 300),
    pay("2026-05-01", 100, { jurisdiction: "AZ" }),
    pay("2026-04-15", 999, { tax_year: 2025, kind: "balance" }),
  ];
  equal(payments_for(payments, 2026, "federal").length, 1);
  const i = engine_inputs(
    2026,
    books(50000, 10000),
    { status: "mfj", wages: "1,000", biz_adjust: "500", dependents: "2" },
    payments,
    2,
  );
  equal(i.status, "mfj");
  equal(i.bizGross, 100000);
  equal(i.bizExpenses, 21000);
  equal(i.wages, 1000);
  equal(i.dependents, 2);
  equal(i.estPayments, 300);
  equal(i.stateEstPayments, 100);
  equal(i.interest, 0);
});

test("estimate and last year's tax", () => {
  const typed = estimate(
    2026,
    books(60000, 10000),
    books(40000, 5000),
    {
      prior_fed_tax: "4000",
      prior_state_tax: "500",
      prior_agi_over_150k: "yes",
    },
    {},
    [],
    1,
  );
  equal(typed.prior_source, "return");
  equal(typed.prior_fed, 4000);
  equal(typed.prior_state, 500);
  ok(typed.prior_high_income);
  close(typed.result.fedTotal, 9732.0658);

  const books_only = estimate(
    2026,
    books(60000, 10000),
    books(40000, 5000),
    {},
    {},
    [],
    1,
  );
  equal(books_only.prior_source, "none");
  equal(books_only.prior_fed, null);

  const from_books = estimate(
    2026,
    books(60000, 10000),
    books(40000, 5000),
    {},
    { status: "single" },
    [],
    1,
  );
  equal(from_books.prior_source, "books");
  close(
    from_books.prior_fed ?? 0,
    compute({ year: 2025, bizGross: 40000, bizExpenses: 5000 }).fedTotal,
  );
  ok((from_books.prior_state ?? 0) > 0);
  ok(!from_books.prior_high_income);

  const partial = estimate(
    2026,
    books(1, 0),
    books(40000, 5000),
    { prior_fed_tax: "10" },
    { status: "single" },
    [],
    1,
  );
  equal(partial.prior_fed, 10);
  ok((partial.prior_state ?? 0) > 0);

  const none = estimate(2026, books(1000, 0), books(0, 0), {}, {}, [], 1);
  equal(none.prior_source, "none");
  equal(none.prior_fed, null);
  const inputs_only = estimate(
    2026,
    books(0, 0),
    books(0, 0),
    {},
    { wages: "300000" },
    [],
    1,
  );
  ok(inputs_only.prior_high_income);
});

test("quarterly plan", () => {
  // 90% of this year's 10,000 = 9,000; last year 12,000: current is cheaper.
  const cur = quarter_plan(2026, 10000, 12000, false, 1000, [
    pay("2026-04-10", 2000),
    pay("2026-07-01", 1000),
  ]);
  equal(cur.basis, "current");
  equal(cur.required, 9000);
  equal(cur.from_estimates, 8000);
  deepEqual(
    cur.rows.map((r) => [r.due, r.target, r.minimum, r.paid, r.short]),
    [
      ["2026-04-15", 2250, 2000, 2000, 250],
      ["2026-06-15", 4500, 4000, 2000, 2500],
      ["2026-09-15", 6750, 6000, 3000, 3750],
      ["2027-01-15", 9000, 8000, 3000, 6000],
    ],
  );
  equal(cur.full, 9000);
  // Last year 5,000 × 110% = 5,500 < 9,000.
  const prior = quarter_plan(2026, 10000, 5000, true, 0, []);
  equal(prior.basis, "prior");
  close(prior.required, 5500);
  equal(prior.full, 10000);
  // Last year's tax was $0: no penalty either way, but still pace the bill.
  const zero = quarter_plan(2026, 8000, 0, false, 0, []);
  equal(zero.required, 0);
  equal(zero.rows[3]?.target, 8000);
  equal(zero.rows[3].minimum, 0);
  const unknown = quarter_plan(2026, 10000, null, false, 20000, []);
  equal(unknown.basis, "current");
  equal(unknown.from_estimates, 0);
  equal(quarter_plan(2026, -50, -10, false, 0, []).required, 0);
});

test("guessing a payment's quarter", () => {
  deepEqual(guess_kind(d("2026-01-14")), { kind: "est-q4", tax_year: 2025 });
  deepEqual(guess_kind(d("2026-04-15")), { kind: "est-q1", tax_year: 2026 });
  deepEqual(guess_kind(d("2026-06-10")), { kind: "est-q2", tax_year: 2026 });
  deepEqual(guess_kind(d("2026-09-15")), { kind: "est-q3", tax_year: 2026 });
  deepEqual(guess_kind(d("2026-12-20")), { kind: "est-q4", tax_year: 2026 });
});
