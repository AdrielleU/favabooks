import { Route } from "../../reports/route.ts";
import {
  get_qb_contracts,
  get_qb_events,
  get_qb_formation,
  get_qb_taxes,
} from "../api.ts";
import Business from "./Business.svelte";

/**
 * Business filings: forming and keeping an LLC without a paid formation
 * service. Shown full screen with its own bar, apart from the books.
 */
export const qb_business = new Route(
  "qb_business",
  Business,
  async (url) => {
    const [formation, events, taxes, contracts] = await Promise.all([
      get_qb_formation(),
      get_qb_events(),
      get_qb_taxes(),
      get_qb_contracts(),
    ]);
    return {
      formation,
      events,
      taxes,
      contracts,
      tab: url.searchParams.get("tab") ?? "",
      doc: url.searchParams.get("doc") ?? "",
    };
  },
  () => "Business filings",
);
