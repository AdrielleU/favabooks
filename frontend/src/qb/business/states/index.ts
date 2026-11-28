/**
 * State kits offered in the Business filings state picker. Arizona only for
 * now; add another state by writing a kit like ./az.ts and listing it here.
 */

import type { StateKit } from "../types.ts";
import { arizona } from "./az.ts";

export const STATES: readonly StateKit[] = [arizona];

/** The kit for a state code, falling back to the first one. */
export const state_kit = (code: string): StateKit =>
  STATES.find((s) => s.code === code) ?? arizona;
