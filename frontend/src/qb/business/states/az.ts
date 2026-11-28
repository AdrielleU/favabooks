/**
 * Arizona LLC kit. Fees and forms checked 2026-11-23 against the Arizona
 * Corporation Commission's LLC fee schedule (Rev. 3.2026), the L010
 * instructions and the LLC forms page; agent prices against
 * arizonastatutoryagent.net. Recheck them before relying on a number.
 */

import type { Profile } from "../profile.ts";
import { manager_list, named_members } from "../profile.ts";
import {
  due,
  estimate_dates,
  pad,
  payroll_quarter_dates,
  type TaxSetup,
  type TaxTask,
} from "../taxes.ts";
import {
  blank,
  join_names,
  long_date,
  member_signatures,
  members_or_blank,
  numbered,
  percent,
  signers,
} from "../text.ts";
import type { DocTemplate, StateKit } from "../types.ts";

const ACC_FORMS = "https://azcc.gov/corporations/forms/llc-forms";
const ABC = "https://arizonabusinesscenter.azcc.gov/";
const AGENT_ORDER =
  "https://www.arizonastatutoryagent.net/available-services/statutory-agent";

const NOT_ADVICE =
  "This is a template, not legal advice. Have an Arizona attorney review it if you have partners, investors or unusual terms.";

const is_single = (p: Profile) => named_members(p).length <= 1;

// --- Templates ----------------------------------------------------------------

const articles: DocTemplate = {
  id: "articles",
  title: "Articles of Organization answers",
  summary:
    "Your answers for form L010, ready to type into the Arizona Business Center. Files with the state; $50.",
  use: "file",
  form: "L010",
  link: { label: "File online (Arizona Business Center)", href: ABC },
  render: (p) => {
    const members = members_or_blank(p);
    const managers = manager_list(p);
    const structure =
      p.management === "manager"
        ? "Manager-managed: attach the Manager Structure Attachment (L040)."
        : "Member-managed: attach the Member Structure Attachment (L041).";
    return `ARTICLES OF ORGANIZATION: ANSWERS FOR FORM L010
Arizona Corporation Commission, Corporations Division

Prepare these, then file online at arizonabusinesscenter.azcc.gov
(or by mail with the paper forms and a Cover Sheet).
Fee: $50.00, or $85.00 expedited.

1. Entity type: Limited Liability Company (not a professional LLC)

2. Entity name: ${blank(p.company, "Company name")}
   The name must end in "LLC", "L.L.C." or "Limited Liability Company"
   and differ from names already on file (search the ACC's entity list).

3. Principal address (Arizona or elsewhere):
   ${blank(p.principal_address, "Business address")}

4. Statutory agent:
   ${blank(p.agent_name, "Statutory agent name")}
   ${blank(p.agent_address, "Agent's Arizona street address")}
   The agent signs the Statutory Agent Acceptance (M002), which must be
   submitted with these Articles.

5. Management structure:
   ${structure}

6. ${p.management === "manager" ? "Managers" : "Members"} (name and address of each):
${(p.management === "manager"
  ? managers.length
    ? managers.map((m) => ({ name: m, address: "" }))
    : [{ name: "[Manager name]", address: "" }]
  : members
)
  .map((m) => `   - ${m.name}${m.address ? `, ${m.address}` : ", [Address]"}`)
  .join("\n")}
${
  p.management === "manager"
    ? `
   Members owning 20% or more must also be listed on the attachment:
${members
  .map((m) => `   - ${m.name}${m.address ? `, ${m.address}` : ", [Address]"}`)
  .join("\n")}
`
    : ""
}
7. Organizer (who signs; need not be a member):
   ${blank(p.organizer || (members[0]?.name ?? ""), "Organizer name")}

8. Effective date: on filing, unless you pick a later date.

Checklist before you submit:
[ ] Name searched and available
[ ] M002 Statutory Agent Acceptance signed by the agent
[ ] ${p.management === "manager" ? "L040 Manager" : "L041 Member"} Structure Attachment completed
[ ] Cover Sheet (paper filings)
[ ] $50 fee ($85 expedited)

Publication: if your statutory agent's street address is in Maricopa or
Pima county, the Commission publishes the notice on its website for you.
Otherwise publish the notice in a newspaper in that county (see the
Commission's instructions; it's required by A.R.S. § 29-3201).
`;
  },
};

const operating_agreement: DocTemplate = {
  id: "operating-agreement",
  title: "Operating agreement",
  summary:
    "The LLC's internal rules: ownership, who decides, money in and out, leaving and closing. Kept in your records, not filed. Banks often ask for it.",
  use: "keep",
  render: (p, today) => {
    const members = members_or_blank(p);
    const single = is_single(p);
    const company = blank(p.company, "Company name");
    const managers = manager_list(p);
    const who = single ? "the Member" : "the Members";
    const management =
      p.management === "manager"
        ? `The Company is manager-managed. The Manager${managers.length > 1 ? "s" : ""}, ${join_names(managers.length ? managers : ["[Manager name]"])}, run${managers.length > 1 ? "" : "s"} the day-to-day business and may sign contracts, open accounts and hire on the Company's behalf. Managers serve until they resign or are removed by Members holding a majority of the ownership. The following need approval of Members holding a majority of the ownership: selling all or most of the Company's assets, borrowing more than [$ amount], admitting a Member, amending this Agreement, and dissolving the Company.`
        : single
          ? "The Company is member-managed. The Member makes all decisions and may sign contracts, open accounts, borrow and hire on the Company's behalf."
          : "The Company is member-managed. Each Member may act for the Company in the ordinary course of business. Decisions outside the ordinary course need approval of Members holding a majority of the ownership, except that admitting a new Member, amending this Agreement, selling all or most of the Company's assets, and dissolving the Company need the approval of all Members.";
    const tax = single
      ? "The Company is a single-member LLC and, unless the Member elects otherwise, is disregarded as separate from the Member for federal income tax purposes."
      : "Unless the Members elect otherwise, the Company is taxed as a partnership. Profits, losses and credits are allocated in proportion to ownership, and the Company will give each Member a Schedule K-1 each year.";
    return `OPERATING AGREEMENT OF ${company.toUpperCase()}
An Arizona Limited Liability Company

Effective date: ${long_date(p.formed_on || today, "Effective date")}

${NOT_ADVICE}

This Operating Agreement is made by ${join_names(members.map((m) => m.name))} (${single ? 'the "Member"' : 'each a "Member"'}) of ${company} (the "Company"), under the Arizona Limited Liability Company Act, A.R.S. Title 29, Chapter 7 (the "Act").

1. FORMATION
1.1 Name. The Company's name is ${company}.
1.2 Formation. The Company was formed by filing Articles of Organization with the Arizona Corporation Commission${p.formed_on ? ` on ${long_date(p.formed_on)}` : ""}.
1.3 Principal office. ${blank(p.principal_address, "Business address")}, or another place ${who} choose.
1.4 Statutory agent. ${blank(p.agent_name, "Statutory agent")}, ${blank(p.agent_address, "Agent address")}. ${single ? "The Member" : "The Members"} may change the agent by filing a Statement of Change with the Commission.
1.5 Purpose. ${blank(p.purpose, "Purpose")}, and any other lawful business.
1.6 Term. The Company continues until dissolved under Section 9.

2. MEMBERS AND OWNERSHIP
${members
  .map(
    (m) =>
      `- ${m.name}${m.address ? `, ${m.address}` : ""}: ${percent(m)} ownership; initial contribution ${m.contribution.trim() || "[contribution]"}`,
  )
  .join("\n")}
2.1 No Member must contribute more capital unless ${single ? "the Member decides" : "all Members agree"} in writing.
2.2 No interest is paid on contributions, and no Member may withdraw a contribution except through distributions under Section 4.

3. MANAGEMENT
${management}
3.1 Officers. ${single ? "The Member" : "The Members"} may give titles such as President or Treasurer to any person, with the authority stated when the title is given.
3.2 Other business. A Member may have other business interests, but may not use Company property or confidential information for them.

4. MONEY
4.1 Bank accounts. Company money is kept in accounts in the Company's name${p.bank ? ` (initially at ${p.bank})` : ""} and is not mixed with any Member's personal money.
4.2 Distributions. ${single ? "The Member" : "The Members"} decide${single ? "s" : ""} when to distribute cash. Distributions are made in proportion to ownership, and never when they would leave the Company unable to pay its debts as they come due.
4.3 Tax. ${tax}
4.4 Fiscal year. The fiscal year ends ${blank(p.fiscal_year_end, "Fiscal year end")}.

5. BOOKS AND RECORDS
The Company keeps complete books of account, this Agreement, its Articles, tax returns and a current list of Members at its principal office. ${single ? "" : "Each Member may inspect and copy them on reasonable notice. "}The books are kept in Favabooks (plain-text Beancount files) or another system ${who} choose.

6. LIMITED LIABILITY AND INDEMNITY
6.1 No Member or Manager is personally liable for the Company's debts, obligations or liabilities solely because of being a Member or Manager.
6.2 The Company will indemnify each Member and Manager against claims arising from acting for the Company in good faith, except for fraud, intentional misconduct or a knowing violation of law.

7. TRANSFERS AND NEW MEMBERS
7.1 ${single ? "The Member may transfer all or part of the ownership, and may admit new Members on terms the Member sets in writing." : "A Member may not sell, give or pledge any ownership without the written consent of the other Members. The other Members have the first right to buy, at the price and terms offered by a good-faith outside buyer, within 30 days of written notice."}
7.2 A new Member is admitted only by signing this Agreement or a joinder to it.

8. DEATH, DISABILITY OR WITHDRAWAL
${
  single
    ? `8.1 If the Member dies or becomes incapacitated, the Member's ownership passes to the Member's heirs or estate, who may continue the Company.
8.2 Successor: [name of person to act for the Company if the Member cannot].`
    : `8.1 If a Member dies, becomes incapacitated or withdraws, the Company or the other Members may buy that Member's ownership at fair market value, agreed or set by an independent appraiser, paid within [__] months.
8.2 Until bought, the ownership carries the right to distributions but not to vote.`
}

9. DISSOLUTION
The Company dissolves when ${single ? "the Member decides" : "Members holding a majority of the ownership decide"}, or as the Act requires. The Company then winds up, pays its debts, distributes what's left to Members in proportion to ownership, and files Articles of Termination with the Commission.

10. GENERAL
10.1 This Agreement is governed by Arizona law.
10.2 It may be amended only in writing signed by ${single ? "the Member" : "all Members"}.
10.3 If any provision is unenforceable, the rest stays in effect.
10.4 This is the entire agreement about the Company's operation.

SIGNATURES

${member_signatures(p)}
`;
  },
};

const agent_change: DocTemplate = {
  id: "agent-change",
  title: "Change of statutory agent",
  summary:
    "Switch agents (for example from ZenBusiness or LegalZoom to Arizona Statutory Agent): Statement of Change L020 plus the new agent's M002. $5.",
  use: "file",
  form: "L020",
  link: { label: "LLC forms (azcc.gov)", href: ACC_FORMS },
  render: (
    p,
    today,
  ) => `STATEMENT OF CHANGE OF STATUTORY AGENT: ANSWERS FOR FORM L020
Arizona Corporation Commission, Corporations Division

File online in the Arizona Business Center (Entity > Statement of
Change), or by mail with form L020 and a Cover Sheet.
Fee: $5.00, or $40.00 expedited.

1. Entity name: ${blank(p.company, "Company name")}
   ACC entity ID: [from the Commission's entity search]

2. Change: Statutory agent

3. Current (old) agent: ${blank(p.old_agent, "Old agent, e.g. ZenBusiness Inc.")}

4. New statutory agent:
   ${blank(p.agent_name, "New agent name")}
   ${blank(p.agent_address, "New agent's Arizona street address")}
   Use the exact legal name the new agent gives you for the M002.

5. Attach: Statutory Agent Acceptance (M002), signed by the new agent.

6. Signed by: ${join_names(signers(p).names)} (${signers(p).role})
   Date: ${long_date(today)}

Afterwards:
[ ] Cancel the old agent's auto-renewal (ZenBusiness/LegalZoom accounts
    renew yearly; ask for a refund of unused time if you can)
[ ] Save the new agent in Favabooks > Business details
[ ] Put the new agent's renewal date on the calendar
`,
};

const ein: DocTemplate = {
  id: "ein",
  title: "EIN application answers",
  summary:
    "Answers for the IRS's free online EIN application. Do it after the state approves your Articles. Free (formation services charge $70-$150).",
  use: "irs",
  link: {
    label: "Apply for an EIN (irs.gov)",
    href: "https://www.irs.gov/businesses/small-businesses-self-employed/get-an-employer-identification-number",
  },
  render: (p) => {
    const members = members_or_blank(p);
    const responsible = members[0]?.name ?? "[Member name]";
    return `EIN APPLICATION: ANSWERS FOR THE IRS ONLINE ASSISTANT
irs.gov/ein. Free. Open Monday to Friday, 7am to 10pm Eastern.
The EIN is issued at the end; download the confirmation letter (CP 575)
straight away, it is only offered once.

Type of entity:         Limited Liability Company (LLC)
Number of members:      ${String(named_members(p).length || 1)}
State where organized:  Arizona
Reason for applying:    Started a new business
Responsible party:      ${responsible} (needs an SSN or ITIN)
Legal name:             ${blank(p.company, "Company name")}
Physical address:       ${blank(p.principal_address, "Business address")}
Date business started:  ${long_date(p.formed_on, "Date the ACC approved the Articles")}
Closing month of accounting year: ${/^[^ ]+/.exec(p.fiscal_year_end)?.[0] ?? "December"}
Employees in the next 12 months:  [0 if none]
Principal activity:     ${blank(p.purpose, "What the business does")}

${
  named_members(p).length <= 1
    ? "A single-member LLC is a disregarded entity by default: income goes on the owner's Form 1040, Schedule C."
    : "A multi-member LLC is taxed as a partnership by default: Form 1065 is due March 15, with a K-1 for each member."
}

Afterwards: save the EIN in Favabooks > Business details, and file the
CP 575 letter on the Receipts & documents page.
`;
  },
};

const banking: DocTemplate = {
  id: "banking",
  title: "Bank account resolution",
  summary:
    "Authorizes opening a business bank account and names who may sign. Bring it with the Articles, EIN letter and operating agreement.",
  use: "bank",
  render: (p, today) => {
    const { names, role } = signers(p);
    return `RESOLUTION OF THE ${role.toUpperCase()}${names.length > 1 ? "S" : ""} OF ${blank(p.company, "Company name").toUpperCase()}
An Arizona Limited Liability Company
EIN: ${blank(p.ein, "EIN")}

The undersigned, being ${names.length > 1 ? `all the ${role}s` : `the sole ${role}`} of ${blank(p.company, "Company name")} (the "Company"), adopt the following resolution by written consent, effective ${long_date(today)}:

RESOLVED, that the Company open and keep checking, savings and card accounts in the Company's name with ${blank(p.bank, "Bank name")} (the "Bank"), on the Bank's standard terms;

RESOLVED, that the following person${names.length > 1 ? "s are each" : " is"} authorized to open, operate and close those accounts, sign checks and withdrawals, arrange online banking and debit or credit cards, and sign any document the Bank needs for them:
${names.map((n) => `   - ${n}, ${role}`).join("\n")}

RESOLVED, that the Bank may rely on this resolution until it receives written notice that it has been changed.

${names
  .map(
    (n) => `______________________________   Date: ____________\n${n}, ${role}`,
  )
  .join("\n\n")}
`;
  },
};

const annual_consent: DocTemplate = {
  id: "annual-consent",
  title: "Annual written consent",
  summary:
    "A yearly record that the members reviewed the business: approves the books, confirms the agent and address. Not required in Arizona, but it helps keep the company separate from you.",
  use: "keep",
  render: (p, today) => {
    const year = today.slice(0, 4);
    return `ANNUAL WRITTEN CONSENT OF THE MEMBERS
${blank(p.company, "Company name")}, an Arizona Limited Liability Company
For the year ${year}

The undersigned, being all the Members of the Company, consent to the
following without a meeting:

${numbered([
  `The Company's books for ${String(Number(year) - 1)}, kept in Favabooks, are reviewed and approved, including the profit and loss and balance sheet.`,
  `The statutory agent remains ${blank(p.agent_name, "Statutory agent")}, ${blank(p.agent_address, "Agent address")}.`,
  `The principal address remains ${blank(p.principal_address, "Business address")}.`,
  `Ownership remains: ${members_or_blank(p)
    .map((m) => `${m.name} ${percent(m)}`)
    .join("; ")}.`,
  "Distributions made during the year are ratified.",
  "[Any other decision: a new contract, a loan, a new bank, ...]",
])}

${member_signatures(p)}
`;
  },
};

// --- Taxes ----------------------------------------------------------------------
// Checked 2026-11-23 on azdor.gov: estimated payments and thresholds, Form
// 204 and federal extensions, Form 165 (15th day of the 3rd month), TPT
// deadlines and license renewal, A1-QRT and A1-R. The Form 120S and the
// annual TPT return dates were not on the pages read: confirm them.

const AZTAXES = { label: "AZTaxes.gov", href: "https://www.aztaxes.gov/" };
const QUARTER = ["1st", "2nd", "3rd", "4th"] as const;
const MONTHS = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
] as const;
const TPT_BODY =
  "Due the 20th. Filed and paid on AZTaxes.gov it's on time through the last business day of the month. File a $0 return when nothing was sold.";

function tpt_tasks(setup: TaxSetup, year: number): TaxTask[] {
  const y = String(year);
  const out: TaxTask[] = [];
  if (setup.tpt === "monthly") {
    for (let m = 1; m <= 12; m += 1) {
      out.push({
        id: `az-tpt:${y}-${pad(m)}`,
        due: m === 12 ? due(year + 1, 1, 20) : due(year, m + 1, 20),
        scope: "state",
        title: `Arizona TPT return, ${MONTHS[m - 1] ?? ""} ${y}`,
        body: TPT_BODY,
        form: "TPT-2",
        link: AZTAXES,
      });
    }
  } else if (setup.tpt === "quarterly") {
    const dates = [
      due(year, 4, 20),
      due(year, 7, 20),
      due(year, 10, 20),
      due(year + 1, 1, 20),
    ];
    dates.forEach((date, i) => {
      out.push({
        id: `az-tpt-q${String(i + 1)}:${y}`,
        due: date,
        scope: "state",
        title: `Arizona TPT return, ${QUARTER[i] ?? ""} quarter ${y}`,
        body: TPT_BODY,
        form: "TPT-2",
        link: AZTAXES,
      });
    });
  } else if (setup.tpt === "annual") {
    out.push({
      id: `az-tpt-annual:${y}`,
      due: due(year + 1, 1, 20),
      scope: "state",
      title: `Arizona TPT annual return (${y})`,
      body: "For less than $2,000 of tax a year. Confirm the date in your AZTaxes.gov account.",
      form: "TPT-2",
      link: AZTAXES,
    });
  }
  if (setup.tpt !== "none") {
    out.push({
      id: `az-tpt-license:${String(year + 1)}`,
      due: due(year + 1, 1, 1),
      scope: "state",
      title: `Renew the TPT license for ${String(year + 1)}`,
      body: "Renew at AZTaxes.gov by January 1; late after the last business day of January. No state fee; city fees vary (Phoenix $50).",
      link: AZTAXES,
    });
  }
  return out;
}

function arizona_tax_tasks(setup: TaxSetup, year: number): TaxTask[] {
  const y = String(year);
  const out: TaxTask[] = [];

  if (setup.state_estimates) {
    estimate_dates(year).forEach((date, i) => {
      out.push({
        id: `az-est-q${String(i + 1)}:${y}`,
        due: date,
        scope: "state",
        title: `Arizona estimated tax, ${QUARTER[i] ?? ""} quarter ${y}`,
        body: "Form 140ES. Required when your Arizona gross income was over $75,000 (single) or $150,000 (married filing jointly) this year or last. Record it under Owed & paid to tick this off.",
        form: "140ES",
        link: {
          label: "ADOR estimated payments",
          href: "https://azdor.gov/individuals/individual-estimated-tax-payments",
        },
      });
    });
  }

  if (setup.employees) {
    payroll_quarter_dates(year).forEach((date, i) => {
      out.push({
        id: `az-a1qrt-q${String(i + 1)}:${y}`,
        due: date,
        scope: "state",
        title: `Arizona withholding return A1-QRT, ${QUARTER[i] ?? ""} quarter ${y}`,
        body: "Quarterly Arizona withholding. Ten extra days if every payment last quarter was on time.",
        form: "A1-QRT",
        link: AZTAXES,
      });
    });
    out.push({
      id: `az-a1r:${y}`,
      due: due(year + 1, 1, 31),
      scope: "state",
      title: `Arizona withholding reconciliation A1-R and W-2s (${y})`,
      body: "Annual reconciliation with the state copies of W-2s, filed electronically.",
      form: "A1-R",
      link: AZTAXES,
    });
  }

  out.push(...tpt_tasks(setup, year));

  if (setup.entity === "partnership") {
    out.push({
      id: `az-165:${y}`,
      due: due(year + 1, 3, 15),
      scope: "state",
      title: `Arizona partnership return Form 165 (${y})`,
      body: "Due the 15th day of the 3rd month. A valid federal or Arizona extension moves it to the extended date.",
      form: "165",
      link: { label: "ADOR Form 165", href: "https://azdor.gov/node/11229" },
    });
  } else if (setup.entity === "s-corp") {
    out.push({
      id: `az-120s:${y}`,
      due: due(year + 1, 3, 15),
      scope: "state",
      title: `Arizona S corporation return Form 120S (${y})`,
      body: "Usually due with the federal 1120-S; confirm on azdor.gov. Extensions run up to 6 months.",
      form: "120S",
      link: {
        label: "ADOR corporate forms",
        href: "https://azdor.gov/forms/corporate-tax-forms",
      },
    });
  }

  out.push({
    id: `az-140:${y}`,
    due: due(year + 1, 4, 15),
    scope: "state",
    title: `Your Arizona income tax return (${y})`,
    body: "Form 140 (140PY or 140NR if not a full-year resident). A federal extension covers Arizona: check box 82F. Otherwise file Form 204 by this date. Pay at least 90% by this date either way.",
    form: "140",
    link: AZTAXES,
  });

  return out;
}

// --- Kit ------------------------------------------------------------------------

export const arizona: StateKit = {
  code: "AZ",
  name: "Arizona",
  agent_term: "statutory agent",
  agency: {
    label: "Arizona Corporation Commission",
    href: "https://azcc.gov/corporations/home",
    phone: "(602) 542-3026",
    filing_url: ABC,
  },
  agent: {
    name: "Arizona Statutory Agent",
    address: "4539 N. 22nd St., Ste. B, Phoenix, AZ 85016",
    county: "Maricopa",
    phone: "(520) 422-2279",
    site: "https://www.arizonastatutoryagent.net/",
    order_url: AGENT_ORDER,
    formation_url:
      "https://www.arizonastatutoryagent.net/available-services/company-formation",
    price_per_year: 49,
    includes: [
      "Statutory agent for one year, signs your M002",
      "A Phoenix business address to keep your home address off public records",
      "Online account with scanned legal notices",
      "Maricopa County address: the Commission publishes your notice for you",
    ],
  },
  counties: [
    "Apache",
    "Cochise",
    "Coconino",
    "Gila",
    "Graham",
    "Greenlee",
    "La Paz",
    "Maricopa",
    "Mohave",
    "Navajo",
    "Pima",
    "Pinal",
    "Santa Cruz",
    "Yavapai",
    "Yuma",
  ],
  auto_publish_counties: ["Maricopa", "Pima"],
  steps: [
    {
      id: "name",
      title: "Pick and check the name",
      body: 'Search the Commission\'s entity list; the name must end in "LLC" and be distinguishable from others. Reserving it is optional ($10, 120 days).',
      link: { label: "Entity search", href: ABC },
    },
    {
      id: "agent",
      title: "Hire a statutory agent",
      body: "Arizona Statutory Agent, $49 a year. They sign the Statutory Agent Acceptance (M002) that goes in with your Articles. Their Phoenix address also means no newspaper notice.",
      fee: 49,
      form: "M002",
      link: { label: "Order agent service", href: AGENT_ORDER },
    },
    {
      id: "articles",
      title: "File the Articles of Organization",
      body: "Online in the Arizona Business Center, with the Member (L041) or Manager (L040) Structure Attachment and the M002. $50; $85 expedited.",
      fee: 50,
      form: "L010",
      link: { label: "Arizona Business Center", href: ABC },
      template: "articles",
    },
    {
      id: "publish",
      title: "Publication",
      body: "Agent's street address in Maricopa or Pima county: the Commission publishes the notice on its website, nothing to do. Elsewhere: publish in a newspaper in that county.",
    },
    {
      id: "ein",
      title: "Get the EIN",
      body: "Free at irs.gov once the Articles are approved. Download the CP 575 letter when it's offered.",
      fee: 0,
      link: {
        label: "irs.gov EIN",
        href: "https://www.irs.gov/businesses/small-businesses-self-employed/get-an-employer-identification-number",
      },
      template: "ein",
    },
    {
      id: "agreement",
      title: "Sign the operating agreement",
      body: "Not filed with the state, but banks ask for it and it keeps your liability protection on solid ground.",
      fee: 0,
      template: "operating-agreement",
    },
    {
      id: "bank",
      title: "Open the business bank account",
      body: "Bring the Articles, the EIN letter, the operating agreement and the bank resolution. Then add the account in Favabooks.",
      fee: 0,
      template: "banking",
    },
    {
      id: "licenses",
      title: "Licenses and tax registrations",
      body: "Arizona has no general state business license. Selling taxable goods or services needs a TPT license from the Department of Revenue; some cities need their own license. Check your city's site; no need to pay for a license report.",
      link: { label: "AZTaxes.gov (TPT)", href: "https://www.aztaxes.gov/" },
    },
    {
      id: "record",
      title: "Record it in Favabooks",
      body: "Save the agent, EIN, formation date and address to Business details, and file the approval letter, EIN letter and signed agreement on Receipts & documents.",
    },
  ],
  upkeep: [
    {
      id: "agent-renewal",
      title: "Renew the statutory agent",
      when: "Every year, on the agent's renewal date",
      body: "Arizona Statutory Agent is $49/yr. If another service is still your agent, switch with the change-of-agent template before it renews.",
      fee: 49,
    },
    {
      id: "taxes",
      title: "Tax deadlines",
      when: "All year",
      body: "Federal and Arizona dates for your setup are on the Taxes tab, as a checklist you tick off.",
    },
    {
      id: "annual-report",
      title: "Annual report",
      when: "Not required for Arizona LLCs",
      body: "Arizona LLCs don't file an annual report (corporations do, $45). Skip any service that charges you for one.",
      not_required: true,
    },
    {
      id: "boi",
      title: "Beneficial ownership (BOI) report",
      when: "Not required for U.S. companies",
      body: "FinCEN's final rule (effective August 14, 2026) exempts companies formed in the U.S. Formation services charged $149 for this.",
      not_required: true,
      link: { label: "fincen.gov/boi", href: "https://www.fincen.gov/boi" },
    },
    {
      id: "changes",
      title: "Report a new address or agent",
      when: "Whenever either changes",
      body: "Statement of Change (L020), $5. Member or manager address changes use L021, also $5.",
      fee: 5,
      link: { label: "LLC forms", href: ACC_FORMS },
    },
    {
      id: "good-standing",
      title: "Certificate of good standing",
      when: "Only when a bank or lender asks",
      body: "$10 from the Commission.",
      fee: 10,
    },
    {
      id: "consent",
      title: "Annual written consent",
      when: "Once a year, after closing the books",
      body: "Optional record that the members reviewed the year. Use the template.",
    },
  ],
  templates: [
    articles,
    operating_agreement,
    agent_change,
    ein,
    banking,
    annual_consent,
  ],
  diy: [
    { label: "Articles of Organization", amount: 50, note: "$85 expedited" },
    {
      label: "Statutory agent",
      amount: 49,
      note: "Arizona Statutory Agent, per year",
      yearly: true,
    },
    { label: "EIN", amount: 0, note: "free at irs.gov" },
    { label: "Operating agreement", amount: 0, note: "template on this page" },
    { label: "BOI report", amount: 0, note: "U.S. companies exempt" },
    { label: "Business license research", amount: 0, note: "city website" },
  ],
  tax_tasks: arizona_tax_tasks,
  tax_notes: [
    "Arizona estimated payments are required when Arizona gross income was over $75,000 (single) or $150,000 (joint), this year or last.",
    "TPT (Arizona's sales tax) applies only if you sell taxable goods or services. Filing frequency: annual under $2,000 of tax a year, quarterly $2,000-$8,000, monthly above.",
    "A federal extension also extends your Arizona return; neither extends the time to pay.",
  ],
  checked: "2026-11-23",
  sources: [
    {
      label: "ACC LLC fee schedule",
      href: "https://azcc.gov/corporations/fee-and-payment-info",
    },
    { label: "ACC LLC forms", href: ACC_FORMS },
    {
      label: "ACC: 10 steps to starting a business",
      href: "https://azcc.gov/corporations/10-steps-to-starting-a-business-in-arizona",
    },
    {
      label: "Arizona Statutory Agent services",
      href: "https://www.arizonastatutoryagent.net/services",
    },
    { label: "FinCEN BOI", href: "https://www.fincen.gov/boi" },
    {
      label: "ADOR filing extensions",
      href: "https://azdor.gov/making-payments-late-payments-and-filing-extensions",
    },
    {
      label: "ADOR TPT due dates",
      href: "https://azdor.gov/business/transaction-privilege-tax/due-dates",
    },
    {
      label: "ADOR withholding",
      href: "https://azdor.gov/business/withholding-tax/employer-withholding-filing-obligations",
    },
  ],
};
