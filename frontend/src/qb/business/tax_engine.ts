/**
 * Federal (Form 1040) and Arizona income tax estimate.
 *
 * Ported from TaxAssistUS tools/tax_engine.js
 * (https://github.com/AdrielleU/taxassistus, MIT License, Copyright (c) 2026
 * AdrielleU). The formulas and the year tables are the same; the CSV import
 * and the "other state, flat rate" mode are left out, since Favabooks reads
 * the books instead. Keep the two in step when a tax year is added.
 *
 * A planning estimate, not tax software. Covers wages, interest, dividends,
 * capital gains, a Schedule C business with SE tax and the QBI deduction,
 * the student loan phase-out, standard or itemized deductions, 65+, the child
 * tax credit (non-refundable part), Additional Medicare and NIIT. Not covered:
 * married filing separately, AMT, refundable credits, depreciation, K-1s,
 * multi-state or part-year returns.
 */

const RATES = [0.1, 0.12, 0.22, 0.24, 0.32, 0.35, 0.37] as const;

export type FilingStatus = "single" | "mfj" | "hoh";
type ByStatus<T> = Record<FilingStatus, T>;

export interface TaxYearTable {
  source: string;
  standardDeduction: ByStatus<number>;
  additional65: ByStatus<number>;
  /** Upper edge of each bracket except the last (37%). */
  brackets: ByStatus<number[]>;
  ltcg0: ByStatus<number>;
  ltcg15: ByStatus<number>;
  ssWageBase: number;
  studentLoanPhaseout: ByStatus<[number, number]>;
  qbiThreshold: ByStatus<number>;
  childTaxCredit: number;
  seniorBonus: number;
}

export const TAX_YEARS: Record<number, TaxYearTable> = {
  2024: {
    source:
      "Rev. Proc. 2023-34; 2024 Pub 15 wage base; pre-OBBBA $2,000 child tax credit",
    standardDeduction: { single: 14600, mfj: 29200, hoh: 21900 },
    additional65: { single: 1950, mfj: 1550, hoh: 1950 },
    brackets: {
      single: [11600, 47150, 100525, 191950, 243725, 609350],
      mfj: [23200, 94300, 201050, 383900, 487450, 731200],
      hoh: [16550, 63100, 100500, 191950, 243700, 609350],
    },
    ltcg0: { single: 47025, mfj: 94050, hoh: 63000 },
    ltcg15: { single: 518900, mfj: 583750, hoh: 551350 },
    ssWageBase: 168600,
    studentLoanPhaseout: {
      single: [80000, 95000],
      mfj: [165000, 195000],
      hoh: [80000, 95000],
    },
    qbiThreshold: { single: 191950, mfj: 383900, hoh: 191950 },
    childTaxCredit: 2000,
    seniorBonus: 0,
  },
  2025: {
    source:
      "Rev. Proc. 2024-40 as amended by P.L. 119-21 (OBBBA); SSA 2025 wage base",
    standardDeduction: { single: 15750, mfj: 31500, hoh: 23625 },
    additional65: { single: 2000, mfj: 1600, hoh: 2000 },
    brackets: {
      single: [11925, 48475, 103350, 197300, 250525, 626350],
      mfj: [23850, 96950, 206700, 394600, 501050, 751600],
      hoh: [17000, 64850, 103350, 197300, 250500, 626350],
    },
    ltcg0: { single: 48350, mfj: 96700, hoh: 64750 },
    ltcg15: { single: 533400, mfj: 600050, hoh: 566700 },
    ssWageBase: 176100,
    studentLoanPhaseout: {
      single: [85000, 100000],
      mfj: [170000, 200000],
      hoh: [85000, 100000],
    },
    qbiThreshold: { single: 197300, mfj: 394600, hoh: 197300 },
    childTaxCredit: 2200,
    seniorBonus: 6000,
  },
  2026: {
    source: "Rev. Proc. 2025-32 (post-OBBBA); SSA 2026 wage base",
    standardDeduction: { single: 16100, mfj: 32200, hoh: 24150 },
    additional65: { single: 2050, mfj: 1650, hoh: 2050 },
    brackets: {
      single: [12400, 50400, 105700, 201775, 256225, 640600],
      mfj: [24800, 100800, 211400, 403550, 512450, 768700],
      hoh: [17700, 67450, 105700, 201750, 256200, 640600],
    },
    ltcg0: { single: 49450, mfj: 98900, hoh: 66200 },
    ltcg15: { single: 545500, mfj: 613700, hoh: 579600 },
    ssWageBase: 184500,
    studentLoanPhaseout: {
      single: [85000, 100000],
      mfj: [170000, 200000],
      hoh: [85000, 100000],
    },
    qbiThreshold: { single: 201750, mfj: 403500, hoh: 201750 },
    childTaxCredit: 2200,
    seniorBonus: 6000,
  },
};

/** Arizona: 2.5% flat (Form 140). */
export const AZ_RATE = 0.025;

export const STATUS_LABELS: ByStatus<string> = {
  single: "Single",
  mfj: "Married filing jointly",
  hoh: "Head of household",
};

export interface TaxInputs {
  year: number;
  status: FilingStatus;
  dependents: number;
  age65Count: number;
  wages: number;
  medicareWages: number;
  ssWages: number;
  fedWithheld: number;
  stateWithheld: number;
  extraPretax: number;
  hsaDirect: number;
  interest: number;
  ordDiv: number;
  qualDiv: number;
  sec199aDiv: number;
  stGain: number;
  ltGain: number;
  foreignTax: number;
  exemptInt: number;
  bizGross: number;
  bizExpenses: number;
  otherIncome: number;
  studentLoanInterest: number;
  otherAdjustments: number;
  itemized: number;
  otherDeductions: number;
  otherCredits: number;
  estPayments: number;
  stateEstPayments: number;
  /** "az" or "none". */
  state: "az" | "none";
  stateDeduction: number;
}

export const DEFAULT_INPUTS: TaxInputs = {
  year: 2026,
  status: "single",
  dependents: 0,
  age65Count: 0,
  wages: 0,
  medicareWages: 0,
  ssWages: 0,
  fedWithheld: 0,
  stateWithheld: 0,
  extraPretax: 0,
  hsaDirect: 0,
  interest: 0,
  ordDiv: 0,
  qualDiv: 0,
  sec199aDiv: 0,
  stGain: 0,
  ltGain: 0,
  foreignTax: 0,
  exemptInt: 0,
  bizGross: 0,
  bizExpenses: 0,
  otherIncome: 0,
  studentLoanInterest: 0,
  otherAdjustments: 0,
  itemized: 0,
  otherDeductions: 0,
  otherCredits: 0,
  estPayments: 0,
  stateEstPayments: 0,
  state: "az",
  stateDeduction: 0,
};

export type Line = [label: string, amount: number];

export interface StateResult {
  tax: number;
  taxable: number;
  agi: number;
  payments: number;
  /** + owe, − refund. */
  balance: number;
  lines: Line[];
}

export interface TaxResult {
  year: number;
  /** True when the year has no table and another year's was used. */
  fallback: boolean;
  totalIncome: number;
  agi: number;
  deduction: number;
  useItemized: boolean;
  taxable: number;
  bizNet: number;
  seTax: number;
  qbi: number;
  incomeTax: number;
  credits: number;
  fedIncomeTaxNet: number;
  /** Total federal tax (income tax, SE tax, Additional Medicare, NIIT). */
  fedTotal: number;
  fedPayments: number;
  /** + owe, − refund. */
  fedBalance: number;
  state: StateResult;
  marginal: number;
  lines: Line[];
  notes: string[];
  warnings: string[];
}

// `|| 0` keeps NaN (and -0) at 0, as the original `n > 0 ? n : 0` did.
const clamp0 = (n: number) => Math.max(n, 0) || 0;

export function money(n: number): string {
  const s = Math.abs(n).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return (n < 0 ? "-$" : "$") + s;
}

function year_table(year: number): {
  p: TaxYearTable;
  year: number;
  fallback: boolean;
} {
  const exact = TAX_YEARS[year];
  if (exact) {
    return { p: exact, year, fallback: false };
  }
  const tables = Object.entries(TAX_YEARS)
    .map(([y, p]) => ({ year: Number(y), p }))
    .sort((a, b) => a.year - b.year);
  const first = tables[0];
  const last = tables.at(-1);
  if (first === undefined || last === undefined) {
    throw new Error("No tax year tables");
  }
  const use = year > last.year ? last : first;
  return { p: use.p, year: use.year, fallback: true };
}

/** The estimate. Missing inputs take DEFAULT_INPUTS. */
export function compute(raw: Partial<TaxInputs>): TaxResult {
  const i: TaxInputs = { ...DEFAULT_INPUTS, ...raw };
  const status: FilingStatus = i.status in STATUS_LABELS ? i.status : "single";
  const yp = year_table(i.year);
  const P = yp.p;
  const notes: string[] = [];
  const warnings: string[] = [];
  if (yp.fallback) {
    warnings.push(
      `No tax tables for ${String(i.year)} yet; using ${String(yp.year)} values.`,
    );
  }

  const medicareWages = i.medicareWages || i.wages;
  const ssWages = i.ssWages || medicareWages;
  const wages = clamp0(i.wages - i.extraPretax);

  // Business (Schedule C) and self-employment tax (Schedule SE)
  const bizNet = i.bizGross - i.bizExpenses;
  let seBase = bizNet > 0 ? bizNet * 0.9235 : 0;
  if (seBase < 400) {
    seBase = 0;
  }
  const seSS = 0.124 * Math.min(seBase, clamp0(P.ssWageBase - ssWages));
  const seMed = 0.029 * seBase;
  const seTax = seSS + seMed;
  const halfSE = seTax / 2;

  const medThreshold = status === "mfj" ? 250000 : 200000;
  const addlMedicare = 0.009 * clamp0(medicareWages + seBase - medThreshold);

  // Capital gains: net losses offset up to $3,000 of other income
  const capNet = i.stGain + i.ltGain;
  const capAllowed = Math.max(capNet, -3000);
  if (capNet < -3000) {
    notes.push(
      `Net capital loss of ${money(-capNet)} is limited to $3,000 this year; the rest carries forward.`,
    );
  }

  const totalIncome =
    wages + i.interest + i.ordDiv + capAllowed + bizNet + i.otherIncome;

  // Adjustments (Schedule 1, Part II)
  const preSLI = totalIncome - halfSE - i.hsaDirect - i.otherAdjustments;
  const sliPaid = Math.min(i.studentLoanInterest, 2500);
  const [phLo, phHi] = P.studentLoanPhaseout[status];
  const sliFactor =
    preSLI <= phLo ? 1 : preSLI >= phHi ? 0 : (phHi - preSLI) / (phHi - phLo);
  const sliDed = sliPaid * sliFactor;
  if (sliPaid > 0 && sliFactor < 1) {
    notes.push(
      `Student loan interest is phased out above ${money(phLo)} of income: ${String(Math.round(sliFactor * 100))}% of ${money(sliPaid)} is deductible.`,
    );
  }
  const agi = preSLI - sliDed;

  // Deductions
  const stdDed =
    P.standardDeduction[status] + i.age65Count * P.additional65[status];
  const useItemized = i.itemized > stdDed;
  const deduction = useItemized ? i.itemized : stdDed;
  let seniorBonus = 0;
  if (i.age65Count > 0 && i.year >= 2025 && i.year <= 2028) {
    const sThr = status === "mfj" ? 150000 : 75000;
    seniorBonus = clamp0(
      P.seniorBonus * i.age65Count - 0.06 * clamp0(agi - sThr),
    );
  }
  const beforeQBI = clamp0(agi - deduction - i.otherDeductions - seniorBonus);

  const prefIncome = clamp0(i.qualDiv + clamp0(Math.min(i.ltGain, capNet)));
  const qbiBiz = bizNet > 0 ? 0.2 * (bizNet - halfSE) : 0;
  if (qbiBiz > 0 && beforeQBI > P.qbiThreshold[status]) {
    warnings.push(
      `Taxable income is above the QBI threshold (${money(P.qbiThreshold[status])}); the business deduction may be limited. Confirm with Form 8995-A.`,
    );
  }
  const qbi = Math.min(
    qbiBiz + 0.2 * i.sec199aDiv,
    0.2 * clamp0(beforeQBI - prefIncome),
  );
  const taxable = clamp0(beforeQBI - qbi);

  const pref = Math.min(prefIncome, taxable);
  const ordinary = taxable - pref;

  // Ordinary brackets
  const edges = P.brackets[status];
  let ordTax = 0;
  let lo = 0;
  let marginal: number = RATES[0];
  RATES.forEach((rate, b) => {
    const hi = edges[b] ?? Number.POSITIVE_INFINITY;
    const amt = clamp0(Math.min(ordinary, hi) - lo);
    ordTax += amt * rate;
    if (amt > 0) {
      marginal = rate;
    }
    lo = hi;
  });

  // Qualified dividends + long-term gains stack on top of ordinary income
  const at0 = Math.min(pref, clamp0(P.ltcg0[status] - ordinary));
  const at15 = Math.min(pref - at0, clamp0(P.ltcg15[status] - ordinary - at0));
  const at20 = pref - at0 - at15;
  const prefTax = 0.15 * at15 + 0.2 * at20;
  const incomeTax = ordTax + prefTax;

  // Net investment income tax
  const niiThr = status === "mfj" ? 250000 : 200000;
  const nii = i.interest + i.ordDiv + clamp0(capAllowed);
  const niit = 0.038 * Math.min(nii, clamp0(agi - niiThr));

  // Credits (non-refundable portion only, conservative)
  const ctcThr = status === "mfj" ? 400000 : 200000;
  const ctcFull = P.childTaxCredit * i.dependents;
  const ctc = clamp0(ctcFull - 50 * Math.ceil(clamp0(agi - ctcThr) / 1000));
  const ctcUsed = Math.min(ctc, incomeTax);
  if (ctc > ctcUsed) {
    notes.push(
      `Up to ${money(ctc - ctcUsed)} of the child tax credit may be refundable (Additional Child Tax Credit); not counted here.`,
    );
  }
  const otherCr = Math.min(i.foreignTax + i.otherCredits, incomeTax - ctcUsed);
  const credits = ctcUsed + otherCr;

  const fedIncomeTaxNet = incomeTax - credits;
  const fedTotal = fedIncomeTaxNet + seTax + addlMedicare + niit;
  const fedPayments = i.fedWithheld + i.estPayments;
  const fedBalance = fedTotal - fedPayments;

  // State
  const state: StateResult = {
    tax: 0,
    taxable: 0,
    agi: 0,
    payments: i.stateWithheld + i.stateEstPayments,
    balance: 0,
    lines: [],
  };
  if (i.state === "az") {
    const azSub = 0.25 * clamp0(Math.min(i.ltGain, capNet));
    state.agi = agi + i.exemptInt - azSub;
    const azDed = i.stateDeduction || stdDed;
    state.taxable = clamp0(
      state.agi - (useItemized ? Math.max(i.itemized, azDed) : azDed),
    );
    state.tax = AZ_RATE * state.taxable;
    if (yp.year >= 2025) {
      notes.push(
        `Arizona ${String(yp.year)} also has subtractions this estimate leaves out (age 65+, tips, overtime, car-loan interest; U.S. bond interest; Social Security), plus dependent and family credits. Check azdor.gov.`,
      );
    }
    state.lines = [
      ["Federal adjusted gross income", agi],
      ["Addition: out-of-state municipal bond interest", i.exemptInt],
      ["Subtraction: 25% of net long-term capital gain", -azSub],
      ["Deduction", -(state.agi - state.taxable)],
      ["Arizona taxable income", state.taxable],
      ["Tax at 2.5%", state.tax],
    ];
  }
  state.balance = state.tax - state.payments;

  if (fedBalance >= 1000) {
    warnings.push(
      `Projected federal balance due is ${money(fedBalance)}. A balance of $1,000+ can trigger an underpayment penalty unless payments cover 90% of this year's tax or 100% of last year's (110% if AGI is over $150,000).`,
    );
  }
  if (seTax > 0) {
    notes.push(
      `Self-employment tax of ${money(seTax)} isn't withheld from any paycheck. Plan quarterly estimated payments (Form 1040-ES) or extra W-4 withholding.`,
    );
  }
  if (bizNet < 0) {
    notes.push(
      `Business loss of ${money(-bizNet)} offsets other income. Keep evidence the business is run to make a profit.`,
    );
  }

  const lines: Line[] = [
    [
      `W-2 wages (Box 1)${i.extraPretax ? " after extra pre-tax savings" : ""}`,
      wages,
    ],
    ["Taxable interest", i.interest],
    ["Ordinary dividends", i.ordDiv],
    ["Net capital gain (loss)", capAllowed],
    ["Business net profit (loss), Schedule C", bizNet],
    ["Other income", i.otherIncome],
    ["Total income", totalIncome],
    ["Deductible half of self-employment tax", -halfSE],
    ["HSA contributions (not through payroll)", -i.hsaDirect],
    ["Other adjustments", -i.otherAdjustments],
    ["Student loan interest deduction", -sliDed],
    ["Adjusted gross income (AGI)", agi],
    [
      useItemized
        ? "Itemized deductions"
        : `Standard deduction (${STATUS_LABELS[status].toLowerCase()}, ${String(yp.year)})`,
      -deduction,
    ],
    ["Other deductions (tips, overtime, etc.)", -i.otherDeductions],
    ["Senior deduction (65+)", -seniorBonus],
    ["Qualified business income deduction", -qbi],
    ["Taxable income", taxable],
    ["Tax on ordinary income (brackets)", ordTax],
    ["Tax on qualified dividends and long-term gains", prefTax],
    ["Child tax credit", -ctcUsed],
    ["Foreign tax and other credits", -otherCr],
    ["Self-employment tax", seTax],
    ["Additional Medicare tax", addlMedicare],
    ["Net investment income tax", niit],
    ["Total federal tax", fedTotal],
    ["Federal withholding", -i.fedWithheld],
    ["Estimated and extension payments", -i.estPayments],
    [
      fedBalance >= 0 ? "Federal balance due" : "Federal refund",
      Math.abs(fedBalance),
    ],
  ];

  return {
    year: yp.year,
    fallback: yp.fallback,
    totalIncome,
    agi,
    deduction,
    useItemized,
    taxable,
    bizNet,
    seTax,
    qbi,
    incomeTax,
    credits,
    fedIncomeTaxNet,
    fedTotal,
    fedPayments,
    fedBalance,
    state,
    marginal,
    lines,
    notes,
    warnings,
  };
}
