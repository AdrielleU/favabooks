import { deepEqual, equal, ok } from "node:assert/strict";
import { test } from "node:test";

import type { QbContractor } from "../src/qb/api.ts";
import {
  due_date,
  entity_label,
  form_status,
  is_corporation,
  missing,
  nec_csv,
} from "../src/qb/contractors/helpers.ts";

const contractor = (
  over: Partial<QbContractor> = {},
  fields: Record<string, string> = {},
): QbContractor => ({
  entry_hash: "h",
  name: "Jo Smith",
  start: new Date("2025-01-01T00:00:00Z"),
  fields,
  nec: 0,
  other: 0,
  payments: [],
  total_all_years: 0,
  filed: null,
  ...over,
});

test("1099 status", () => {
  equal(form_status(contractor({ nec: 2500 }), 2000), "needed");
  equal(form_status(contractor({ nec: 2000 }), 2000), "needed");
  equal(form_status(contractor({ nec: 1999.99 }), 2000), "below");
  equal(form_status(contractor({ nec: 0, other: 900 }), 600), "none");
  equal(
    form_status(contractor({ nec: 5000 }, { entity: "s-corp" }), 600),
    "corporation",
  );
  equal(
    form_status(
      contractor({
        nec: 10,
        filed: { entry_hash: "f", date: new Date(), fields: {} },
      }),
      600,
    ),
    "filed",
  );
  equal(
    form_status(contractor({ nec: 9000 }, { entity: "foreign" }), 600),
    "foreign",
  );
  deepEqual(missing(contractor({}, { entity: "foreign", address: "x" })), [
    "W-8BEN",
  ]);
  ok(is_corporation(contractor({}, { entity: "llc-c" })));
  ok(!is_corporation(contractor({}, { entity: "llc-single" })));
  ok(!is_corporation(contractor()));
});

test("missing details and labels", () => {
  deepEqual(missing(contractor()), ["W-9", "TIN (last 4)", "address"]);
  deepEqual(
    missing(
      contractor(
        {},
        { w9_date: "2025-01-02", tin_last4: "1234", address: "x" },
      ),
    ),
    [],
  );
  deepEqual(missing(contractor({}, { w9: "w9/a.pdf" })), [
    "TIN (last 4)",
    "address",
  ]);
  equal(entity_label(undefined), "Individual / sole proprietor");
  equal(entity_label("c-corp"), "C corporation");
  equal(entity_label("robot"), "robot");
});

test("due date moves off weekends", () => {
  equal(due_date(2025), "2026-02-02"); // Jan 31, 2026 is a Saturday
  equal(due_date(2026), "2027-02-01"); // Sunday
  equal(due_date(2027), "2028-01-31"); // Monday
});

test("filing CSV", () => {
  const csv = nec_csv(
    [
      contractor(
        { nec: 2500 },
        {
          legal_name: "Jo Q. Smith",
          business_name: "Smith IT, LLC",
          entity: "llc-single",
          tin_type: "SSN",
          tin_last4: "1234",
          address: "1 Main St, Phoenix, AZ",
          email: "jo@example.com",
          e_delivery: "yes",
        },
      ),
      contractor({ name: "Small", nec: 100 }),
      contractor({ name: "Corp", nec: 9000 }, { entity: "c-corp" }),
      contractor({
        name: "Filed Co",
        nec: 700,
        filed: {
          entry_hash: "f",
          date: new Date(),
          fields: { withheld: "12.00" },
        },
      }),
    ],
    2000,
    2026,
  );
  const lines = csv.trim().split("\n");
  equal(lines.length, 3);
  ok(lines[0]?.startsWith("Tax year,Recipient name") === true);
  equal(
    lines[1],
    '2026,Jo Q. Smith,"Smith IT, LLC",Single-member LLC,SSN,***-**-1234,"1 Main St, Phoenix, AZ",jo@example.com,yes,2500.00,0.00',
  );
  equal(
    lines[2],
    "2026,Filed Co,,Individual / sole proprietor,,,,,no,700.00,12.00",
  );
});
