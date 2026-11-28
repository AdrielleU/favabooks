import { Route } from "../../reports/route.ts";
import { get_qb_contractors, get_qb_contracts } from "../api.ts";
import Contractors from "./Contractors.svelte";

/** Contractors & 1099s: who you pay, their W-9s, and 1099-NEC status. */
export const qb_contractors = new Route(
  "qb_contractors",
  Contractors,
  async (url) => {
    const year = Number(url.searchParams.get("year") ?? "") || 0;
    const [data, legal] = await Promise.all([
      get_qb_contractors(year),
      get_qb_contracts(),
    ]);
    return { data, agreements: legal.contracts };
  },
  () => "Contractors & 1099s",
);
