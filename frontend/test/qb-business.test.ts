import { deepEqual, equal, ok } from "node:assert/strict";
import { test } from "node:test";

import type { QbEvents, QbFormationRow } from "../src/qb/api.ts";
import {
  current_details,
  days_between,
  diy_totals,
  is_agent,
  next_year,
  old_agent,
  spend_by_payee,
  tab_id,
} from "../src/qb/business/helpers.ts";
import {
  default_profile,
  entity_from_status,
  missing,
  ownership_total,
  type Profile,
  prefill,
} from "../src/qb/business/profile.ts";
import { arizona } from "../src/qb/business/states/az.ts";
import { STATES, state_kit } from "../src/qb/business/states/index.ts";
import {
  books_tasks,
  by_month,
  checklist,
  default_tax_setup,
  due,
  federal_tasks,
  nec_threshold,
  START_TASK,
  type TaxSetup,
  to_ics,
} from "../src/qb/business/taxes.ts";
import {
  blank,
  file_name,
  join_names,
  long_date,
} from "../src/qb/business/text.ts";

const d = (iso: string) => new Date(`${iso}T00:00:00Z`);

const row = (payee: string, amount: number): QbFormationRow => ({
  entry_hash: `${payee}${String(amount)}`,
  date: d("2025-01-03"),
  payee,
  narration: "x",
  amount,
  currency: "USD",
  account: "Expenses:Legal:Startup",
  document: "",
  agent: false,
  paid_through: null,
});

const profile = (over: Partial<Profile> = {}): Profile => ({
  ...default_profile("AZ"),
  company: "Sample Studio LLC",
  principal_address: "1 Main St, Phoenix, AZ 85001",
  agent_name: "Arizona Statutory Agent",
  agent_address: "4539 N. 22nd St., Ste. B, Phoenix, AZ 85016",
  members: [
    { name: "Ann Lee", address: "", percent: "100", contribution: "$500" },
  ],
  ...over,
});

test("tabs", () => {
  equal(tab_id("agent"), "agent");
  equal(tab_id("nope"), "overview");
  equal(tab_id(""), "overview");
});

test("spending by payee", () => {
  const spend = spend_by_payee([
    row("ZenBusiness", 184),
    row("Attorney", 300),
    row("ZenBusiness", 348),
  ]);
  deepEqual(
    spend.map((s) => [s.payee, s.total, s.rows.length]),
    [
      ["ZenBusiness", 532, 2],
      ["Attorney", 300, 1],
    ],
  );
  equal(spend_by_payee([{ ...row("", 5), narration: "Fee" }])[0]?.payee, "Fee");
});

test("old agent from the books", () => {
  const agent = (payee: string) => ({ ...row(payee, 1), agent: true });
  equal(
    old_agent(
      [
        row("Attorney", 5),
        agent("ZenBusiness"),
        agent("Arizona Statutory Agent"),
      ],
      "Arizona Statutory Agent",
    ),
    "ZenBusiness",
  );
  equal(old_agent([row("ZenBusiness", 5)], "Arizona Statutory Agent"), "");
});

test("do-it-yourself totals", () => {
  deepEqual(diy_totals(arizona.diy), { first_year: 99, yearly: 49 });
});

test("dates", () => {
  equal(next_year("2025-01-13"), "2026-01-13");
  equal(days_between(d("2026-01-01"), d("2026-01-11")), 10);
  equal(long_date("2025-01-03"), "January 3, 2025");
  equal(long_date("", "When"), "[When]");
});

test("agent and details", () => {
  ok(is_agent("Arizona Statutory Agent, Phoenix", "arizona statutory agent"));
  ok(!is_agent("ZenBusiness Inc.", "Arizona Statutory Agent"));
  const events = {
    today: d("2026-01-01"),
    types: [
      {
        type: "ein",
        current: {
          entry_hash: "a",
          date: d("2025-01-13"),
          type: "ein",
          description: "12-3456789",
        },
        upcoming: null,
        count: 1,
      },
      { type: "bank", current: null, upcoming: null, count: 1 },
    ],
    events: [],
    suggestions: [],
  } satisfies QbEvents;
  deepEqual(current_details(events), { ein: "12-3456789" });
});

test("prefill from the ledger", () => {
  const p = prefill(default_profile("AZ"), "Books LLC", {
    "registered-agent": "ZenBusiness Inc., 123 Main, Phoenix",
    ein: "12-3456789",
  });
  equal(p.company, "Books LLC");
  equal(p.agent_name, "ZenBusiness Inc.");
  equal(p.agent_address, "123 Main, Phoenix");
  equal(p.ein, "12-3456789");
  const q = prefill(profile({ ein: "" }), "Other", { "registered-agent": "X" });
  equal(q.company, "Sample Studio LLC");
  equal(q.agent_name, "Arizona Statutory Agent");
  const r = prefill(default_profile("AZ"), "", { "registered-agent": "Solo" });
  equal(r.agent_name, "Solo");
  equal(r.agent_address, "");
});

test("profile checks", () => {
  deepEqual(missing(profile()), []);
  deepEqual(missing(default_profile("AZ")), [
    "company name",
    "business address",
    "at least one member",
    "statutory agent",
  ]);
  deepEqual(missing(profile({ management: "manager" })), ["managers"]);
  equal(
    ownership_total(
      profile({
        members: [
          { name: "A", address: "", percent: "60%", contribution: "" },
          { name: "B", address: "", percent: "x", contribution: "" },
          { name: "", address: "", percent: "40", contribution: "" },
        ],
      }),
    ),
    60,
  );
});

test("text helpers", () => {
  equal(blank(" ", "Name"), "[Name]");
  equal(blank("Ann", "Name"), "Ann");
  equal(join_names([]), "");
  equal(join_names(["A"]), "A");
  equal(join_names(["A", "B", "C"]), "A, B and C");
  equal(
    file_name("Sample/Studio LLC", "Operating agreement"),
    "SampleStudio LLC - Operating agreement.txt",
  );
  equal(file_name("", "EIN"), "company - EIN.txt");
});

test("state kits", () => {
  equal(state_kit("AZ"), arizona);
  equal(state_kit("ZZ"), STATES[0]);
  const ids = arizona.templates.map((t) => t.id);
  equal(new Set(ids).size, ids.length);
  for (const step of arizona.steps) {
    if (step.template !== undefined && step.template !== "") {
      ok(ids.includes(step.template), step.id);
    }
  }
  ok(arizona.auto_publish_counties.includes(arizona.agent.county));
});

test("every Arizona template renders, with and without a profile", () => {
  for (const t of arizona.templates) {
    const filled = t.render(profile(), "2026-11-23");
    ok(filled.includes("Sample Studio LLC") || filled.includes("SAMPLE"), t.id);
    ok(!filled.includes("undefined"), t.id);
    const empty = t.render(default_profile("AZ"), "2026-11-23");
    ok(empty.includes("["), t.id);
    ok(!empty.includes("undefined"), t.id);
  }
});

test("Arizona templates follow the structure", () => {
  const by = (id: string) => {
    const t = arizona.templates.find((x) => x.id === id);
    if (!t) {
      throw new Error(id);
    }
    return t;
  };
  const two = profile({
    members: [
      { name: "Ann", address: "1 A St", percent: "50", contribution: "" },
      { name: "Bo", address: "", percent: "50", contribution: "" },
    ],
  });
  const managed = profile({ management: "manager", managers: "Cy\nDee\n" });

  const articles = by("articles");
  ok(articles.render(profile(), "").includes("L041"));
  ok(articles.render(managed, "").includes("L040"));
  ok(articles.render(managed, "").includes("- Cy, [Address]"));
  ok(articles.render(two, "").includes("- Ann, 1 A St"));

  const oa = by("operating-agreement");
  ok(oa.render(profile(), "2026-11-23").includes("disregarded"));
  ok(oa.render(two, "2026-11-23").includes("taxed as a partnership"));
  ok(oa.render(two, "2026-11-23").includes("Ann and Bo"));
  ok(oa.render(managed, "2026-11-23").includes("Cy and Dee"));
  ok(
    oa
      .render(profile({ formed_on: "2025-01-13" }), "2026-11-23")
      .includes("on January 13, 2025"),
  );

  ok(by("ein").render(two, "").includes("Form 1065"));
  ok(by("ein").render(profile(), "").includes("Schedule C"));
  ok(by("banking").render(managed, "2026-11-23").includes("Cy, Manager"));
  ok(
    by("agent-change")
      .render(profile({ old_agent: "ZenBusiness Inc." }), "2026-11-23")
      .includes("ZenBusiness Inc."),
  );
  ok(by("annual-consent").render(profile(), "2026-11-23").includes("2025"));
});

// --- Taxes ------------------------------------------------------------------

const setup = (over: Partial<TaxSetup> = {}): TaxSetup => ({
  ...default_tax_setup(1),
  ...over,
});
const ids = (tasks: { id: string }[]) => tasks.map((t) => t.id);

test("due dates move off weekends", () => {
  equal(due(2026, 4, 15), "2026-04-15"); // Wednesday
  equal(due(2028, 1, 15), "2028-01-17"); // Saturday → Monday
  equal(due(2026, 3, 15), "2026-03-16"); // Sunday → Monday
  equal(due(2027, 1, 31), "2027-02-01"); // Sunday
  equal(nec_threshold(2025), 600);
  equal(nec_threshold(2026), 2000);
});

test("federal tasks follow the setup", () => {
  const single = ids(federal_tasks(setup(), 2026));
  deepEqual(single, [
    "fed-est-q1:2026",
    "fed-est-q2:2026",
    "fed-est-q3:2026",
    "fed-est-q4:2026",
    "fed-1099:2026",
    "fed-1040:2026",
  ]);
  const est = federal_tasks(setup(), 2026);
  equal(est[3]?.due, "2027-01-15");
  ok(est[4]?.body.includes("$2,000") === true);
  ok(federal_tasks(setup(), 2025)[4]?.body.includes("$600") === true);
  ok(est[5]?.body.includes("Schedule C") === true);

  const none = ids(
    federal_tasks(
      setup({ federal_estimates: false, contractors: false }),
      2026,
    ),
  );
  deepEqual(none, ["fed-1040:2026"]);

  const partnership = federal_tasks(
    setup({ entity: "partnership", employees: true }),
    2026,
  );
  ok(ids(partnership).includes("fed-1065:2026"));
  ok(ids(partnership).includes("fed-941-q4:2026"));
  ok(ids(partnership).includes("fed-w2:2026"));
  equal(partnership.find((t) => t.id === "fed-1065:2026")?.due, "2027-03-15");
  ok(partnership.at(-1)?.body.includes("K-1") === true);
  ok(
    ids(federal_tasks(setup({ entity: "s-corp" }), 2026)).includes(
      "fed-1120s:2026",
    ),
  );
  deepEqual(ids(books_tasks(2026)), ["books-close:2026", "books-cpa:2026"]);
});

test("Arizona tax tasks follow the setup", () => {
  deepEqual(ids(arizona.tax_tasks(setup(), 2026)), ["az-140:2026"]);
  const all = arizona.tax_tasks(
    setup({
      entity: "partnership",
      employees: true,
      state_estimates: true,
      tpt: "monthly",
    }),
    2026,
  );
  const got = ids(all);
  for (const id of [
    "az-est-q1:2026",
    "az-a1qrt-q2:2026",
    "az-a1r:2026",
    "az-tpt:2026-01",
    "az-tpt:2026-12",
    "az-tpt-license:2027",
    "az-165:2026",
    "az-140:2026",
  ]) {
    ok(got.includes(id), id);
  }
  equal(all.find((t) => t.id === "az-tpt:2026-12")?.due, "2027-01-20");
  equal(all.find((t) => t.id === "az-tpt:2026-03")?.due, "2026-04-20");
  equal(all.find((t) => t.id === "az-165:2026")?.due, "2027-03-15");
  equal(all.find((t) => t.id === "az-tpt-license:2027")?.due, "2027-01-01");

  const quarterly = ids(arizona.tax_tasks(setup({ tpt: "quarterly" }), 2026));
  deepEqual(quarterly.slice(0, 4), [
    "az-tpt-q1:2026",
    "az-tpt-q2:2026",
    "az-tpt-q3:2026",
    "az-tpt-q4:2026",
  ]);
  ok(
    ids(arizona.tax_tasks(setup({ tpt: "annual" }), 2026)).includes(
      "az-tpt-annual:2026",
    ),
  );
  ok(
    ids(arizona.tax_tasks(setup({ entity: "s-corp" }), 2026)).includes(
      "az-120s:2026",
    ),
  );
  for (const t of all) {
    ok(!t.title.includes("undefined") && !t.body.includes("undefined"), t.id);
  }
});

test("the checklist window, start mark and done marks", () => {
  const today = d("2026-11-23");
  const rules = (year: number) => [
    ...federal_tasks(setup(), year),
    ...arizona.tax_tasks(setup(), year),
  ];
  const plain = checklist(rules, today, []);
  equal(plain.start, "2026-08-25");
  ok(plain.tasks.every((t) => t.due >= "2026-08-25" && t.due <= "2027-12-28"));
  equal(plain.tasks[0]?.id, "fed-est-q3:2026");
  equal(plain.tasks[0].days, -69);
  ok(plain.tasks.some((t) => t.id === "fed-1040:2026"));
  ok(!plain.tasks.some((t) => t.id === "fed-1040:2027"));

  const done = [
    { entry_hash: "s", task: START_TASK, date: d("2026-11-23"), note: "" },
    {
      entry_hash: "a",
      task: "fed-est-q4:2026",
      date: d("2026-12-01"),
      note: "",
    },
  ];
  const tracked = checklist(rules, today, done);
  equal(tracked.start, "2026-11-23");
  ok(!tracked.tasks.some((t) => t.id === "fed-est-q3:2026"));
  equal(
    tracked.tasks.find((t) => t.id === "fed-est-q4:2026")?.done?.entry_hash,
    "a",
  );
  equal(tracked.tasks.find((t) => t.id === "fed-1040:2026")?.done, null);

  const formed = checklist(rules, today, [], { formed_year: 2027, ahead: 800 });
  ok(
    formed.tasks.every((t) => t.id.endsWith(":2027") || t.id.endsWith(":2028")),
  );
  const dup = checklist((y) => [...rules(y), ...rules(y)], today, []);
  equal(dup.tasks.length, plain.tasks.length);

  const groups = by_month(plain.tasks);
  equal(groups[0]?.[0], "2026-09");
  ok(groups.every(([ym, ts]) => ts.every((t) => t.due.startsWith(ym))));
});

test("calendar file", () => {
  const ics = to_ics(
    federal_tasks(
      setup({ contractors: false, federal_estimates: false }),
      2026,
    ),
    "Sample, LLC",
    new Date("2026-11-23T10:00:00.000Z"),
  );
  ok(ics.startsWith("BEGIN:VCALENDAR\r\n"));
  ok(ics.includes("X-WR-CALNAME:Sample\\, LLC taxes"));
  ok(ics.includes("UID:fed-1040:2026@favabooks"));
  ok(ics.includes("DTSTART;VALUE=DATE:20270415"));
  ok(ics.includes("DTEND;VALUE=DATE:20270416"));
  ok(ics.includes("DTSTAMP:20261123T100000Z"));
  ok(ics.includes("TRIGGER:-P7D"));
  ok(ics.endsWith("END:VCALENDAR\r\n"));
  ok(to_ics([], "", new Date()).includes("X-WR-CALNAME:Business taxes"));
});

test("tax status text", () => {
  equal(entity_from_status("Single-member LLC"), "single");
  equal(
    entity_from_status("Multi-member LLC taxed as a partnership"),
    "partnership",
  );
  equal(entity_from_status("LLC taxed as an S corporation"), "s-corp");
  equal(entity_from_status(""), null);
  const p = prefill(default_profile("AZ"), "", {
    "tax-status": "S-corp election",
  });
  equal(p.tax.entity, "s-corp");
  equal(default_tax_setup(2).entity, "partnership");
});
