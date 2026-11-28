/** Pure helpers for Business filings → Contracts (tested in qb-business-contracts.test.ts). */

import type { QbContract, QbContractTemplate } from "../api.ts";

const words = (s: string) =>
  s
    .toLowerCase()
    .replace(/\.[a-z0-9]+$/, "")
    .replace(/[^a-z0-9]+/g, " ")
    .trim();

/** Common short names in signed file names. */
const ALIASES: [RegExp, RegExp][] = [
  [/\bm?nda\b/, /non disclosure/],
  [/\bbaa\b/, /business associate/],
  [/\bdpa\b/, /data processing/],
  [/\bmsa\b|\bcsa\b/, /cloud service|master service/],
  [/\bpsa\b|\bsow\b/, /professional services/],
];

/**
 * The template a signed file was most likely made from, by its id, its
 * title, or a common abbreviation in the file name ("" if none fits).
 */
export function guess_template(
  file_name: string,
  templates: QbContractTemplate[],
): string {
  const name = words(file_name);
  const by_id = templates.find((t) => name.includes(words(t.id)));
  if (by_id) {
    return by_id.id;
  }
  const by_title = templates
    .filter((t) => name.includes(words(t.title)))
    .sort((a, b) => b.title.length - a.title.length)[0];
  if (by_title) {
    return by_title.id;
  }
  for (const [short, title] of ALIASES) {
    if (short.test(name)) {
      const match = templates.find((t) => title.test(words(t.title)));
      if (match) {
        return match.id;
      }
    }
  }
  return "";
}

export type ContractStatus = "active" | "ended" | "expired" | "renews";

const day_ms = 86_400_000;
const iso = (d: Date) => d.toISOString().slice(0, 10);
const parse = (s: string) => new Date(`${s}T00:00:00Z`);

/** Where a contract stands on `today`. */
export function contract_status(c: QbContract, today: Date): ContractStatus {
  const f = c.fields;
  if (f.status === "ended") {
    return "ended";
  }
  const expires = f.expires;
  if (expires !== undefined && expires !== "" && expires < iso(today)) {
    return f.renewal === "auto" ? "renews" : "expired";
  }
  return "active";
}

export interface Deadline {
  entry_hash: string;
  counterparty: string;
  kind: "notice" | "expires";
  date: string;
  days: number;
}

/**
 * Coming dates for active contracts within `ahead` days: the expiry, and
 * for auto-renewing ones the last day to give notice (expiry − notice days).
 */
export function deadlines(
  contracts: QbContract[],
  today: Date,
  ahead = 120,
): Deadline[] {
  const now = parse(iso(today)).getTime();
  const out: Deadline[] = [];
  for (const c of contracts) {
    const f = c.fields;
    const expires = f.expires;
    if (expires === undefined || expires === "" || f.status === "ended") {
      continue;
    }
    const push = (kind: Deadline["kind"], date: string) => {
      const days = Math.round((parse(date).getTime() - now) / day_ms);
      if (days >= 0 && days <= ahead) {
        out.push({
          entry_hash: c.entry_hash,
          counterparty: f.counterparty ?? "",
          kind,
          date,
          days,
        });
      }
    };
    push("expires", expires);
    const notice = Number(f.notice_days ?? "");
    if (f.renewal === "auto" && notice > 0) {
      push("notice", iso(new Date(parse(expires).getTime() - notice * day_ms)));
    }
  }
  return out.sort((a, b) => a.date.localeCompare(b.date));
}

/** The template a record names, and whether it was signed on an older version. */
export function template_of(
  c: QbContract,
  templates: QbContractTemplate[],
): { template: QbContractTemplate | null; outdated: boolean } {
  const template = templates.find((t) => t.id === c.fields.template) ?? null;
  const signed = c.fields.template_version;
  return {
    template,
    outdated: Boolean(
      template &&
        signed !== undefined &&
        signed !== "" &&
        template.version &&
        signed !== template.version,
    ),
  };
}

/** Templates by group ("services", "software", "" last). */
export function grouped(
  templates: QbContractTemplate[],
): [string, QbContractTemplate[]][] {
  const groups = new Map<string, QbContractTemplate[]>();
  for (const t of templates) {
    groups.set(t.group, [...(groups.get(t.group) ?? []), t]);
  }
  return [...groups.entries()].sort(([a], [b]) =>
    a === "" ? 1 : b === "" ? -1 : a.localeCompare(b),
  );
}

/** "12 KB", "1.4 MB". */
export function file_size(bytes: number): string {
  if (bytes < 1024 * 1024) {
    return `${String(Math.max(1, Math.round(bytes / 1024)))} KB`;
  }
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}
