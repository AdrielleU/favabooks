/** Pure helpers for Contractors & 1099s (tested in qb-contractors.test.ts). */

import type { QbContractor } from "../api.ts";
import { to_csv } from "../docs/periods.ts";

export const ENTITIES: [string, string][] = [
  ["individual", "Individual / sole proprietor"],
  ["llc-single", "Single-member LLC"],
  ["llc-partnership", "LLC taxed as a partnership"],
  ["partnership", "Partnership"],
  ["llc-c", "LLC taxed as a C corporation"],
  ["llc-s", "LLC taxed as an S corporation"],
  ["c-corp", "C corporation"],
  ["s-corp", "S corporation"],
  ["foreign", "Foreign person or company (W-8BEN, works outside the US)"],
  ["other", "Other"],
];

const CORPORATIONS = new Set(["llc-c", "llc-s", "c-corp", "s-corp"]);

export const entity_label = (entity: string | undefined): string =>
  ENTITIES.find(
    ([k]) =>
      k === (entity !== undefined && entity !== "" ? entity : "individual"),
  )?.[1] ??
  entity ??
  "";

/** Corporations generally don't get a 1099-NEC (lawyers are the exception). */
export const is_corporation = (c: QbContractor): boolean =>
  CORPORATIONS.has(c.fields.entity ?? "");

export type FormStatus =
  | "filed"
  | "needed"
  | "below"
  | "corporation"
  | "foreign"
  | "none";

/** Where a contractor's 1099-NEC stands for the year. */
export function form_status(c: QbContractor, threshold: number): FormStatus {
  if (c.filed) {
    return "filed";
  }
  if (c.nec <= 0) {
    return "none";
  }
  if (is_corporation(c)) {
    return "corporation";
  }
  // Payments to a foreign person for work done outside the US: no 1099.
  if (c.fields.entity === "foreign") {
    return "foreign";
  }
  return c.nec >= threshold ? "needed" : "below";
}

/** What's missing to file this contractor's 1099-NEC. */
export function missing(c: QbContractor): string[] {
  const f = c.fields;
  const out: string[] = [];
  const foreign = f.entity === "foreign";
  if ((f.w9 ?? "") === "" && (f.w9_date ?? "") === "") {
    out.push(foreign ? "W-8BEN" : "W-9");
  }
  if ((f.tin_last4 ?? "") === "" && !foreign) {
    out.push("TIN (last 4)");
  }
  if ((f.address ?? "") === "") {
    out.push("address");
  }
  return out;
}

/** Due date of the year's 1099-NEC (January 31, moved off weekends). */
export function due_date(year: number): string {
  const d = new Date(Date.UTC(year + 1, 0, 31));
  const weekday = d.getUTCDay();
  d.setUTCDate(d.getUTCDate() + (weekday === 6 ? 2 : weekday === 0 ? 1 : 0));
  return d.toISOString().slice(0, 10);
}

/**
 * The year's 1099-NEC data as CSV, for IRS IRIS or filing software. The TIN
 * column shows only the last 4: copy the full number from the W-9.
 */
export function nec_csv(
  contractors: QbContractor[],
  threshold: number,
  year: number,
): string {
  const rows = contractors.filter((c) => {
    const s = form_status(c, threshold);
    return s === "needed" || s === "filed";
  });
  return to_csv([
    [
      "Tax year",
      "Recipient name",
      "Business name",
      "Entity",
      "TIN type",
      "TIN (from the W-9)",
      "Address",
      "Email",
      "E-delivery consent",
      "Box 1 nonemployee compensation",
      "Box 4 federal tax withheld",
    ],
    ...rows.map((c) => [
      year,
      c.fields.legal_name !== undefined && c.fields.legal_name !== ""
        ? c.fields.legal_name
        : c.name,
      c.fields.business_name ?? "",
      entity_label(c.fields.entity),
      c.fields.tin_type ?? "",
      c.fields.tin_last4 !== undefined && c.fields.tin_last4 !== ""
        ? `***-**-${c.fields.tin_last4}`
        : "",
      c.fields.address ?? "",
      c.fields.email ?? "",
      c.fields.e_delivery === "yes" ? "yes" : "no",
      c.nec.toFixed(2),
      c.filed?.fields.withheld ?? "0.00",
    ]),
  ]);
}
