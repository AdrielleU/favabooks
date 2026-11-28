import { deepEqual, equal } from "node:assert/strict";
import { test } from "node:test";

import type { QbContract, QbContractTemplate } from "../src/qb/api.ts";
import {
  contract_status,
  deadlines,
  file_size,
  grouped,
  guess_template,
  template_of,
} from "../src/qb/business/contracts.ts";

const d = (iso: string) => new Date(`${iso}T00:00:00Z`);

const tpl = (
  id: string,
  title: string,
  group = "services",
  version = "1.0",
): QbContractTemplate => ({
  id,
  title,
  version,
  group,
  standard: "",
  signers: [],
  files: [],
});

const TEMPLATES = [
  tpl("SV-MNDA", "Mutual Non-Disclosure Agreement"),
  tpl("SV-BAA", "Business Associate Agreement"),
  tpl(
    "SW-CSA",
    "Cloud Service Agreement with Service Level Agreement",
    "software",
  ),
  tpl("SW-DPA", "Data Processing Agreement", "software", "1.1"),
  tpl("SV-PSA", "Professional Services Agreement"),
  tpl("SV-CPSA", "Contractor Services Agreement"),
  tpl("lease", "Office lease", ""),
];

const contract = (fields: Record<string, string>, hash = "h"): QbContract => ({
  entry_hash: hash,
  date: d("2026-01-01"),
  path: "signed/x.pdf",
  fields: { counterparty: "Acme", ...fields },
  exists: true,
  changed: false,
});

test("guess the template from a file name", () => {
  equal(guess_template("SV-MNDA Acme (signed).pdf", TEMPLATES), "SV-MNDA");
  equal(
    guess_template("Mutual Non-Disclosure Agreement - Acme.pdf", TEMPLATES),
    "SV-MNDA",
  );
  equal(guess_template("acme_nda_completed.pdf", TEMPLATES), "SV-MNDA");
  equal(guess_template("Acme BAA.pdf", TEMPLATES), "SV-BAA");
  equal(guess_template("dpa-acme.pdf", TEMPLATES), "SW-DPA");
  equal(guess_template("Acme MSA.pdf", TEMPLATES), "SW-CSA");
  equal(guess_template("Acme SOW 01.pdf", TEMPLATES), "SV-PSA");
  equal(
    guess_template("Contractor Services Agreement - Jo.pdf", TEMPLATES),
    "SV-CPSA",
  );
  equal(guess_template("random scan.pdf", TEMPLATES), "");
  equal(guess_template("nda.pdf", [tpl("X", "Something")]), "");
});

test("status and deadlines", () => {
  const today = d("2026-11-23");
  equal(contract_status(contract({}), today), "active");
  equal(contract_status(contract({ status: "ended" }), today), "ended");
  equal(contract_status(contract({ expires: "2026-01-01" }), today), "expired");
  equal(
    contract_status(
      contract({ expires: "2026-01-01", renewal: "auto" }),
      today,
    ),
    "renews",
  );
  equal(contract_status(contract({ expires: "2027-01-01" }), today), "active");

  const list = [
    contract(
      { expires: "2027-01-22", renewal: "auto", notice_days: "30" },
      "a",
    ),
    contract({ counterparty: "Beta", expires: "2026-12-01" }, "b"),
    contract({ expires: "2026-12-01", status: "ended" }, "c"),
    contract({ expires: "2030-01-01" }, "d"),
    contract({}, "e"),
    contract({ expires: "2026-01-01" }, "f"),
    contract({ expires: "2026-12-30", renewal: "auto", notice_days: "x" }, "g"),
  ];
  deepEqual(
    deadlines(list, today).map((x) => [x.entry_hash, x.kind, x.date, x.days]),
    [
      ["b", "expires", "2026-12-01", 8],
      ["a", "notice", "2026-12-23", 30],
      ["g", "expires", "2026-12-30", 37],
      ["a", "expires", "2027-01-22", 60],
    ],
  );
  equal(deadlines([contract({ expires: "2026-11-23" })], today)[0]?.days, 0);
  equal(deadlines([contract({ expires: "2027-01-22" })], today, 30).length, 0);
  equal(
    deadlines(
      [
        {
          ...contract({ expires: "2026-12-01" }),
          fields: { expires: "2026-12-01" },
        },
      ],
      today,
    )[0]?.counterparty,
    "",
  );
});

test("templates of records", () => {
  deepEqual(
    template_of(
      contract({ template: "SW-DPA", template_version: "1.0" }),
      TEMPLATES,
    ).outdated,
    true,
  );
  equal(
    template_of(
      contract({ template: "SW-DPA", template_version: "1.1" }),
      TEMPLATES,
    ).outdated,
    false,
  );
  equal(
    template_of(contract({ template: "SW-DPA" }), TEMPLATES).outdated,
    false,
  );
  equal(template_of(contract({ template: "nope" }), TEMPLATES).template, null);
  deepEqual(
    grouped(TEMPLATES).map(([g, ts]) => [g, ts.length]),
    [
      ["services", 4],
      ["software", 2],
      ["", 1],
    ],
  );
  deepEqual(
    grouped([tpl("a", "A", ""), tpl("b", "B", "z")]).map(([g]) => g),
    ["z", ""],
  );
  equal(file_size(10), "1 KB");
  equal(file_size(20480), "20 KB");
  equal(file_size(3 * 1024 * 1024), "3.0 MB");
});
