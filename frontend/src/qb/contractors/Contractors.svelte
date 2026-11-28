<!--
  qb-fork: Contractors & 1099s. Who you pay as independent contractors,
  their W-9 and agreement, what you paid them in the tax year (bank and
  check payments count toward the 1099-NEC; card and payment-app payments
  don't), and whether each 1099-NEC is needed and filed.
-->
<script lang="ts">
  import { url_for } from "../../helpers.ts";
  import { notify, notify_err } from "../../notifications.ts";
  import { router } from "../../router.ts";
  import type { QbContract, QbContractor, QbContractors } from "../api.ts";
  import { delete_qb_contractor, legal_file_url } from "../api.ts";
  import { money, short_date } from "../format.ts";
  import Icon from "../Icon.svelte";
  import ContractorForm from "./ContractorForm.svelte";
  import FiledForm from "./FiledForm.svelte";
  import {
    due_date,
    entity_label,
    form_status,
    missing,
    nec_csv,
  } from "./helpers.ts";

  interface Props {
    data: QbContractors;
    agreements: QbContract[];
  }

  let { data, agreements }: Props = $props();

  const IRIS =
    "https://www.irs.gov/filing/e-file-information-returns-with-iris";

  let editing: { contractor: QbContractor | null; name: string } | null =
    $state(null);
  let filing = $state("");
  let open_rows: Record<string, boolean> = $state({});

  let threshold = $derived(data.threshold);
  let statuses = $derived(
    new Map(
      data.contractors.map((c) => [c.entry_hash, form_status(c, threshold)]),
    ),
  );
  let paid = $derived(
    data.contractors.filter(
      (c) => c.nec > 0 || c.other > 0 || c.filed !== null,
    ),
  );
  let needed = $derived(
    data.contractors.filter((c) => statuses.get(c.entry_hash) === "needed"),
  );
  let filed = $derived(
    data.contractors.filter((c) => statuses.get(c.entry_hash) === "filed"),
  );
  let no_w9 = $derived(
    data.contractors.filter(
      (c) =>
        c.fields.status !== "ended" &&
        missing(c).some((m) => m.startsWith("W-")),
    ),
  );
  let due = $derived(due_date(data.year));
  let late = $derived(
    needed.length > 0 && data.today.toISOString().slice(0, 10) > due,
  );

  const STATUS: Record<string, [string, string]> = {
    filed: ["Filed", "ok"],
    needed: ["1099 needed", "warn"],
    below: ["Under threshold", "muted"],
    corporation: ["Corporation: none", "muted"],
    foreign: ["Foreign: no 1099", "muted"],
    none: ["Not paid", "muted"],
  };

  function go_year(year: number) {
    router.navigate($url_for("qb_contractors/", { year: String(year) }));
  }

  function done() {
    editing = null;
    filing = "";
    router.reload();
  }

  async function remove(c: QbContractor) {
    if (
      !window.confirm(
        `Stop tracking ${c.name}? Their payments stay in the books.`,
      )
    ) {
      return;
    }
    try {
      notify(await delete_qb_contractor(c.entry_hash));
      router.reload();
    } catch (error) {
      notify_err(error);
    }
  }

  function download() {
    const blob = new Blob([nec_csv(data.contractors, threshold, data.year)], {
      type: "text/csv;charset=utf-8",
    });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `1099-NEC ${String(data.year)}.csv`;
    a.click();
    URL.revokeObjectURL(a.href);
  }

  const m = (n: number) => money(n, data.currency);
</script>

<div class="head">
  <p class="muted intro">
    A 1099-NEC is due by <strong>
      {short_date(new Date(`${due}T00:00:00Z`))}
    </strong>
    for each contractor (not a corporation) you paid
    <strong>{m(threshold)}</strong> or more in {data.year} by bank, check, ACH or
    Zelle, to the IRS and to the contractor. Card and PayPal payments don't count;
    the card company or app reports them on a 1099-K.
  </p>
  <div class="controls">
    <label>
      Tax year
      <select
        value={data.year}
        onchange={(e) => {
          go_year(Number(e.currentTarget.value));
        }}
      >
        {#each data.years as y (y)}<option value={y}>{y}</option>{/each}
      </select>
    </label>
    <button
      type="button"
      class="qb-primary"
      onclick={() => {
        editing = { contractor: null, name: "" };
      }}
    >
      <Icon name="plus" size={15} /> Add contractor
    </button>
  </div>
</div>

<div class="stats">
  <div class="stat">
    <strong>{data.contractors.length}</strong><span>contractors</span>
  </div>
  <div class="stat" class:alert={needed.length > 0} class:late>
    <strong>{needed.length}</strong><span>
      1099s to file{late ? " (late)" : ""}
    </span>
  </div>
  <div class="stat">
    <strong>{filed.length}</strong><span>filed for {data.year}</span>
  </div>
  <div class="stat" class:alert={no_w9.length > 0}>
    <strong>{no_w9.length}</strong><span>missing a W-9 / W-8BEN</span>
  </div>
</div>

{#if editing}
  <ContractorForm
    contractor={editing.contractor}
    name={editing.name}
    {agreements}
    onsaved={done}
    oncancel={() => {
      editing = null;
    }}
  />
{/if}

<section class="qb-card">
  <div class="title-row">
    <h3><Icon name="file-text" size={16} /> 1099-NEC for {data.year}</h3>
    <div class="links">
      <button
        type="button"
        class="qb-secondary"
        onclick={download}
        disabled={needed.length + filed.length === 0}
      >
        <Icon name="download" size={14} /> CSV for filing
      </button>
      <a href={IRIS} target="_blank" rel="noopener noreferrer">
        File free with IRS IRIS <Icon name="external-link" size={13} />
      </a>
    </div>
  </div>
  {#if paid.length}
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Contractor</th>
            <th class="num">Bank / check</th>
            <th class="num hide-sm">Card / app</th>
            <th>Status</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {#each paid as c (c.entry_hash)}
            {@const s = statuses.get(c.entry_hash) ?? "none"}
            {@const gaps = missing(c)}
            <tr>
              <td>
                <button
                  type="button"
                  class="link name"
                  onclick={() => {
                    open_rows[c.entry_hash] = open_rows[c.entry_hash] !== true;
                  }}
                >
                  <Icon
                    name={open_rows[c.entry_hash] === true
                      ? "chevron-down"
                      : "chevron-right"}
                    size={14}
                  />{c.name}
                </button>
                {#if s === "needed" && gaps.length}
                  <br /><span class="small warn-text">
                    Missing: {gaps.join(", ")}
                  </span>
                {/if}
              </td>
              <td class="num">{m(c.nec)}</td>
              <td class="num hide-sm muted">{m(c.other)}</td>
              <td>
                <span class="badge b-{STATUS[s]?.[1]}">{STATUS[s]?.[0]}</span>
                {#if c.filed}
                  <br /><span class="small muted">
                    {short_date(c.filed.date)} · {c.filed.fields.method ?? ""}
                  </span>
                {/if}
              </td>
              <td class="act">
                {#if s === "needed" || s === "filed" || s === "below"}
                  <button
                    type="button"
                    class="link"
                    onclick={() => {
                      filing = filing === c.entry_hash ? "" : c.entry_hash;
                    }}
                  >
                    {c.filed ? "Edit" : "Mark filed"}
                  </button>
                {/if}
              </td>
            </tr>
            {#if filing === c.entry_hash}
              <tr class="inner">
                <td colspan="5">
                  <FiledForm
                    contractor={c}
                    year={data.year}
                    onsaved={done}
                    oncancel={() => {
                      filing = "";
                    }}
                  />
                </td>
              </tr>
            {/if}
            {#if open_rows[c.entry_hash]}
              <tr class="inner">
                <td colspan="5">
                  <ul class="payments">
                    {#each c.payments as p (p.entry_hash)}
                      <li>
                        <span class="muted">{short_date(p.date)}</span>
                        <span>{p.narration}</span>
                        <span class="num">{p.nec ? m(p.nec) : ""}</span>
                        <span class="num muted">
                          {p.other ? `${m(p.other)} card/app` : ""}
                        </span>
                      </li>
                    {:else}
                      <li class="muted">No payments in {data.year}.</li>
                    {/each}
                  </ul>
                </td>
              </tr>
            {/if}
          {/each}
        </tbody>
      </table>
    </div>
  {:else}
    <p class="muted">No contractor payments in {data.year}.</p>
  {/if}
  <p class="small muted">
    The CSV lists only the last 4 of each TIN; type the full number from the W-9
    when you file. Arizona doesn't need a copy unless you withheld Arizona tax;
    check with your CPA.
  </p>
</section>

<section class="qb-card">
  <h3><Icon name="users" size={16} /> Contractors</h3>
  {#if data.contractors.length}
    <ul class="people">
      {#each data.contractors as c (c.entry_hash)}
        <li class:ended={c.fields.status === "ended"}>
          <div class="who">
            <strong>{c.name}</strong>
            {#if c.fields.business_name}<span class="muted">
                · {c.fields.business_name}
              </span>{/if}
            {#if c.fields.status === "ended"}<span class="badge b-muted">
                Ended
              </span>{/if}
            <span class="small muted">
              {entity_label(c.fields.entity)}{c.fields.tin_last4 !==
                undefined && c.fields.tin_last4 !== ""
                ? ` · ${c.fields.tin_type ?? "TIN"} ••${c.fields.tin_last4}`
                : ""}{c.fields.rate !== undefined && c.fields.rate !== ""
                ? ` · ${c.fields.rate}`
                : ""} · since {short_date(c.start)} · {m(c.total_all_years)} paid
              in all
            </span>
          </div>
          <div class="docs">
            {#if c.fields.w9}
              <a
                href={legal_file_url(c.fields.w9)}
                target="_blank"
                rel="noopener noreferrer"
              >
                <Icon name="circle-check" size={13} /> W-9
              </a>
            {:else if c.fields.w9_date}
              <span class="ok-text">
                <Icon name="circle-check" size={13} /> W-9
              </span>
            {:else}
              <span class="warn-text">
                <Icon name="triangle-alert" size={13} /> No W-9
              </span>
            {/if}
            {#if c.fields.agreement}
              <a
                href={legal_file_url(c.fields.agreement)}
                target="_blank"
                rel="noopener noreferrer"
              >
                <Icon name="circle-check" size={13} /> Agreement
              </a>
            {:else}
              <a
                class="muted"
                href={$url_for("qb_business/", { tab: "contracts" })}
              >
                No agreement
              </a>
            {/if}
            <button
              type="button"
              class="link"
              onclick={() => {
                editing = { contractor: c, name: "" };
              }}
            >
              Edit
            </button>
            <button type="button" class="link" onclick={async () => remove(c)}>
              Remove
            </button>
          </div>
        </li>
      {/each}
    </ul>
  {:else}
    <p class="muted">
      None yet. Add the people and companies you pay for services, or pick from
      the vendors below.
    </p>
  {/if}
</section>

{#if data.payees.length}
  <section class="qb-card">
    <h3>
      <Icon name="search" size={16} /> Paid from the bank in {data.year}, not
      tracked
    </h3>
    <p class="small muted">
      Vendors you paid $100 or more by bank or check. If any did work for you as
      a contractor (not a corporation or a product purchase), track them to
      collect a W-9.
    </p>
    <div class="table-wrap">
      <table>
        <tbody>
          {#each data.payees as p (p.name)}
            <tr>
              <td>
                <strong>{p.name}</strong><br /><span class="small muted">
                  {p.category || "No category"} · {p.payments} payment{p.payments ===
                  1
                    ? ""
                    : "s"}
                </span>
              </td>
              <td class="num">
                {m(p.nec)}
                {#if p.nec >= threshold}<br /><span class="small warn-text">
                    over the threshold
                  </span>{/if}
              </td>
              <td class="act">
                <button
                  type="button"
                  class="link"
                  onclick={() => {
                    editing = { contractor: null, name: p.name };
                    window.scrollTo({ top: 0 });
                  }}
                >
                  Track as contractor
                </button>
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  </section>
{/if}

<style>
  .head {
    display: flex;
    flex-wrap: wrap;
    gap: 1rem;
    align-items: flex-end;
    justify-content: space-between;
  }

  .intro {
    max-width: 48rem;
    margin: 0;
    line-height: 1.5;
  }

  .controls {
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem;
    align-items: center;
  }

  .controls label {
    display: flex;
    gap: 0.4rem;
    align-items: center;
    font-size: 0.88rem;
  }

  .controls button {
    display: inline-flex;
    gap: 0.3rem;
    align-items: center;
  }

  .muted {
    color: var(--qb-muted);
  }

  .small {
    font-size: 0.84rem;
  }

  .warn-text {
    color: light-dark(hsl(28deg 90% 32%), hsl(38deg 90% 62%));
  }

  .ok-text {
    color: var(--qb-accent);
  }

  .stats {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 0.75rem;
    margin: 1rem 0;
  }

  .stat {
    display: flex;
    gap: 0.4rem;
    align-items: baseline;
    padding: 0.7rem 1rem;
    background: var(--qb-surface);
    border: 1px solid var(--border);
    border-radius: var(--qb-radius);
  }

  .stat strong {
    font-size: 1.5rem;
  }

  .stat span {
    font-size: 0.85rem;
    color: var(--qb-muted);
  }

  .stat.alert {
    border-color: hsl(38deg 90% 50%);
  }

  .stat.late {
    border-color: hsl(0deg 70% 50%);
  }

  @media (width <= 900px) {
    .stats {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }

  section {
    margin-top: 1rem;
  }

  h3 {
    display: flex;
    gap: 0.45rem;
    align-items: center;
    margin: 0 0 0.6rem;
    font-size: 1rem;
  }

  .title-row {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    align-items: center;
    justify-content: space-between;
  }

  .links {
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem;
    align-items: center;
    font-size: 0.88rem;
  }

  .links button,
  .links a {
    display: inline-flex;
    gap: 0.3rem;
    align-items: center;
  }

  table {
    width: 100%;
    border-collapse: collapse;
  }

  th {
    font-size: 0.78rem;
    font-weight: 600;
    color: var(--qb-muted);
    text-align: left;
  }

  td,
  th {
    padding: 0.5rem 0.35rem;
    vertical-align: top;
    border-top: 1px solid var(--border);
  }

  tr.inner td {
    border-top: 0;
  }

  .num {
    font-variant-numeric: tabular-nums;
    text-align: right;
    white-space: nowrap;
  }

  .act {
    text-align: right;
    white-space: nowrap;
  }

  .table-wrap {
    overflow-x: auto;
  }

  button.link {
    padding: 0;
    color: var(--link-color);
    background: none;
  }

  button.name {
    display: inline-flex;
    gap: 0.2rem;
    align-items: center;
    font-weight: 600;
    color: var(--text-color);
  }

  .badge {
    display: inline-block;
    padding: 0.05rem 0.5rem;
    font-size: 0.75rem;
    font-weight: 700;
    border-radius: 999px;
  }

  .b-ok {
    color: var(--qb-accent);
    background: var(--qb-accent-soft);
  }

  .b-warn {
    color: light-dark(hsl(28deg 90% 30%), hsl(38deg 90% 65%));
    background: light-dark(hsl(40deg 90% 92%), hsl(40deg 40% 18%));
  }

  .b-muted {
    color: var(--qb-muted);
    background: var(--background-darker);
  }

  ul {
    padding: 0;
    margin: 0;
    list-style: none;
  }

  .payments li {
    display: grid;
    grid-template-columns: 6.5rem minmax(0, 1fr) auto auto;
    gap: 0.6rem;
    padding: 0.2rem 0 0.2rem 1.2rem;
    font-size: 0.86rem;
  }

  .people li {
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem 1rem;
    align-items: center;
    justify-content: space-between;
    padding: 0.6rem 0;
    border-top: 1px solid var(--border);
  }

  .people li:first-child {
    border-top: 0;
  }

  .people li.ended {
    opacity: 0.65;
  }

  .who {
    display: flex;
    flex-direction: column;
    gap: 0.15rem;
  }

  .docs {
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem;
    align-items: center;
    font-size: 0.86rem;
  }

  .docs a,
  .docs span {
    display: inline-flex;
    gap: 0.25rem;
    align-items: center;
  }

  @media (width <= 600px) {
    .hide-sm {
      display: none;
    }

    .act {
      white-space: normal;
    }
  }
</style>
