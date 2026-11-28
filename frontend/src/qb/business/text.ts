/** Small helpers for writing template text. */

import type { Member, Profile } from "./profile.ts";
import { manager_list, named_members } from "./profile.ts";

/** The value, or a visible blank like "[Company name]". */
export const blank = (value: string, label: string): string =>
  value.trim() || `[${label}]`;

/** "January 3, 2025" for an ISO date; a blank for an empty one. */
export function long_date(iso: string, label = "Date"): string {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(iso)) {
    return `[${label}]`;
  }
  return new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-US", {
    month: "long",
    day: "numeric",
    year: "numeric",
    timeZone: "UTC",
  });
}

/** "Ann Lee", "Ann Lee and Bo Park", "Ann Lee, Bo Park and Cy Diaz". */
export function join_names(names: string[]): string {
  if (names.length <= 1) {
    return names[0] ?? "";
  }
  return `${names.slice(0, -1).join(", ")} and ${names.at(-1) ?? ""}`;
}

export const percent = (m: Member): string => {
  const p = m.percent.trim().replace(/%$/, "");
  return p ? `${p}%` : "[__%]";
};

/** Members, or one blank member when none are entered yet. */
export const members_or_blank = (p: Profile): Member[] => {
  const members = named_members(p);
  return members.length
    ? members
    : [{ name: "[Member name]", address: "", percent: "", contribution: "" }];
};

/** Signature lines for every member. */
export function member_signatures(p: Profile, role = "Member"): string {
  return members_or_blank(p)
    .map(
      (m) =>
        `______________________________   Date: ____________\n${m.name}, ${role}`,
    )
    .join("\n\n");
}

/** Who signs for the company: managers if manager-managed, else members. */
export function signers(p: Profile): { names: string[]; role: string } {
  if (p.management === "manager") {
    const managers = manager_list(p);
    return {
      names: managers.length ? managers : ["[Manager name]"],
      role: "Manager",
    };
  }
  return { names: members_or_blank(p).map((m) => m.name), role: "Member" };
}

/** Number lines as "1.", "2." for a list. */
export const numbered = (items: string[]): string =>
  items.map((s, i) => `${String(i + 1)}. ${s}`).join("\n");

/** A file name for a template download. */
export const file_name = (company: string, title: string): string =>
  `${company || "company"} - ${title}`
    .replace(/[^\w\s.-]/g, "")
    .replace(/\s+/g, " ")
    .trim()
    .concat(".txt");
