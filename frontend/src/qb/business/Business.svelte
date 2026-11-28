<!--
  qb-fork: Business filings. A full-screen page with its own bar, apart
  from the books: form and keep an LLC without ZenBusiness or LegalZoom.
  The state kit (./states/) supplies steps, fees and templates; Arizona is
  the only state for now. Links in the bar go back to the books.
-->
<script lang="ts">
  import { url_for } from "../../helpers.ts";
  import { base_url } from "../../stores/index.ts";
  import { ledger_title } from "../../stores/options.ts";
  import type {
    QbContracts,
    QbEvents,
    QbFormation,
    QbTaskDone,
    QbTaxes,
  } from "../api.ts";
  import { money } from "../format.ts";
  import Icon from "../Icon.svelte";
  import AgentTab from "./AgentTab.svelte";
  import ContractsTab from "./ContractsTab.svelte";
  import {
    current_details,
    old_agent,
    TABS,
    type TabId,
    tab_id,
  } from "./helpers.ts";
  import Overview from "./Overview.svelte";
  import OwedTab from "./OwedTab.svelte";
  import {
    default_profile,
    load_profile,
    type Profile,
    prefill,
    save_profile,
  } from "./profile.ts";
  import StartTab from "./StartTab.svelte";
  import { STATES, state_kit } from "./states/index.ts";
  import TaxesTab from "./TaxesTab.svelte";
  import TemplatesTab from "./TemplatesTab.svelte";
  import {
    books_tasks,
    checklist,
    federal_tasks,
    START_TASK,
  } from "./taxes.ts";
  import UpkeepTab from "./UpkeepTab.svelte";

  interface Props {
    formation: QbFormation;
    events: QbEvents;
    taxes: QbTaxes;
    contracts: QbContracts;
    tab: string;
    doc: string;
  }

  let {
    formation,
    events,
    taxes,
    contracts,
    tab: initial_tab,
    doc: initial_doc,
  }: Props = $props();

  // svelte-ignore state_referenced_locally
  let tab: TabId = $state(tab_id(initial_tab));
  // svelte-ignore state_referenced_locally
  let doc = $state(initial_doc);

  let details = $derived(current_details(events));
  const storage_key = $base_url;
  // svelte-ignore state_referenced_locally
  let profile: Profile = $state(
    prefill(
      load_profile(storage_key) ?? default_profile(STATES[0]?.code ?? "AZ"),
      $ledger_title,
      current_details(events),
    ),
  );
  let kit = $derived(state_kit(profile.state));
  // svelte-ignore state_referenced_locally
  profile.old_agent ||= old_agent(formation.rows, kit.agent.name);

  /**
   * Done marks: ticks from the checklist plus recorded estimated payments
   * (a payment with a task id completes it; it has no tick to undo).
   */
  let done_marks: QbTaskDone[] = $derived([
    ...formation.done,
    ...taxes.payments
      .filter(
        (p) => p.task !== "" && !formation.done.some((d) => d.task === p.task),
      )
      .map((p) => ({
        entry_hash: "",
        task: p.task,
        date: p.date,
        note: `Paid ${money(p.amount, "USD")}`,
      })),
  ]);

  /** The rolling tax checklist, with done marks from the books. */
  let tax = $derived(
    checklist(
      (year) => [
        ...books_tasks(year),
        ...federal_tasks(profile.tax, year),
        ...kit.tax_tasks(profile.tax, year),
      ],
      formation.today,
      done_marks,
      /^\d{4}/.test(profile.formed_on)
        ? { formed_year: Number(profile.formed_on.slice(0, 4)) }
        : {},
    ),
  );
  let late = $derived(tax.tasks.filter((t) => !t.done && t.days < 0).length);
  let has_start = $derived(formation.done.some((d) => d.task === START_TASK));

  $effect(() => {
    save_profile(storage_key, $state.snapshot(profile));
  });

  /** Switch tab (and template), keeping the URL shareable. */
  function go(next: TabId, next_doc = "") {
    tab = next;
    if (next_doc) {
      doc = next_doc;
    }
    const url = new URL(window.location.href);
    url.searchParams.set("tab", next);
    if (next === "templates" && doc) {
      url.searchParams.set("doc", doc);
    } else {
      url.searchParams.delete("doc");
    }
    window.history.replaceState(null, "", url);
    document.querySelector("article")?.scrollTo({ top: 0 });
  }
</script>

<div class="qb-standalone biz">
  <header class="bar no-print">
    <div class="brand">
      <span class="logo"><Icon name="briefcase" size={18} /></span>
      <div>
        <strong>Business filings</strong>
        <span class="company">{$ledger_title}</span>
      </div>
    </div>

    <label class="state">
      <span>State</span>
      <select bind:value={profile.state} title="Only Arizona for now">
        {#each STATES as s (s.code)}
          <option value={s.code}>{s.name}</option>
        {/each}
        <option disabled>More states later</option>
      </select>
    </label>

    <nav class="actions" aria-label="Back to the books">
      <a class="button qb-secondary" href={$url_for("qb_events/")}>
        <Icon name="building" size={16} />Business details
      </a>
      <a class="button qb-secondary" href={$url_for("documents/")}>
        <Icon name="folder" size={16} />Receipts
      </a>
      <a class="button qb-primary" href={$url_for("qb_dashboard/")}>
        <Icon name="arrow-left" size={16} />Back to finances
      </a>
    </nav>
  </header>

  <nav class="tabs no-print" aria-label="Business filings sections">
    {#each TABS as t (t.id)}
      <button
        type="button"
        class:active={tab === t.id}
        aria-current={tab === t.id ? "page" : undefined}
        onclick={() => {
          go(t.id);
        }}
      >
        {t.label}{#if t.id === "taxes" && late > 0}<span
            class="badge"
            title="Late tax items"
          >
            {late}
          </span>{/if}{#if t.id === "contracts" && contracts.unrecorded.length > 0}<span
            class="badge info"
            title="Signed files that need details"
          >
            {contracts.unrecorded.length}
          </span>{/if}
      </button>
    {/each}
  </nav>

  <main>
    {#if tab === "overview"}
      <Overview
        {kit}
        {formation}
        {details}
        {events}
        {go}
        next_taxes={tax.tasks.filter((t) => !t.done).slice(0, 4)}
      />
    {:else if tab === "contracts"}
      <ContractsTab data={contracts} />
    {:else if tab === "owed"}
      <OwedTab {kit} {taxes} {profile} />
    {:else if tab === "taxes"}
      <TaxesTab {kit} {details} bind:profile {tax} {has_start} />
    {:else if tab === "start"}
      <StartTab {kit} {storage_key} {go} />
    {:else if tab === "agent"}
      <AgentTab {kit} {formation} {details} bind:profile {go} />
    {:else if tab === "templates"}
      <TemplatesTab
        {kit}
        {details}
        bind:profile
        bind:doc
        onpick={(id: string) => {
          go("templates", id);
        }}
      />
    {:else}
      <UpkeepTab {kit} {formation} />
    {/if}
  </main>

  <footer class="no-print">
    <p>
      {kit.name} fees and forms checked {kit.checked}:
      {#each kit.sources as s, i (s.href)}
        {#if i > 0}<span aria-hidden="true"> · </span>{/if}
        <a href={s.href} target="_blank" rel="noopener noreferrer">{s.label}</a>
      {/each}
    </p>
    <p>
      Favabooks prepares documents and checklists; it isn't a law firm and this
      isn't legal advice. Check fees on the state's site before you pay.
    </p>
  </footer>
</div>

<style>
  .biz {
    min-height: 100%;
    overflow-x: clip;
    background: var(--background);
  }

  .bar {
    position: sticky;
    top: 0;
    z-index: 2;
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem 1.5rem;
    align-items: center;
    padding: 0.75rem 1.5rem;
    color: hsl(220deg 14% 90%);
    background: var(--qb-nav);
  }

  .brand {
    display: flex;
    gap: 0.65rem;
    align-items: center;
    margin-right: auto;
  }

  .brand div {
    display: flex;
    flex-direction: column;
    line-height: 1.2;
  }

  .brand strong {
    font-size: 1.05rem;
    color: #fff;
  }

  .company {
    font-size: 0.82rem;
    opacity: 0.75;
  }

  .logo {
    display: grid;
    place-items: center;
    width: 34px;
    height: 34px;
    color: #fff;
    background: var(--qb-accent-strong);
    border-radius: 9px;
  }

  .state {
    display: flex;
    gap: 0.5rem;
    align-items: center;
    font-size: 0.85rem;
  }

  .state select {
    min-width: 9rem;
  }

  .actions {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
  }

  .actions .button {
    display: inline-flex;
    gap: 0.4rem;
    align-items: center;
    font-size: 0.9rem;
    text-decoration: none;
  }

  .actions .qb-primary {
    color: #fff;
    background: var(--qb-accent-strong);
  }

  .tabs {
    display: flex;
    gap: 0.25rem;
    padding: 0 1.5rem;
    overflow-x: auto;
    background: var(--qb-surface);
    border-bottom: 1px solid var(--border);
  }

  .tabs button {
    padding: 0.85rem 0.9rem 0.7rem;
    font-weight: 600;
    color: var(--qb-muted);
    white-space: nowrap;
    background: none;
    border: 0;
    border-bottom: 3px solid transparent;
    border-radius: 0;
  }

  .tabs button:hover {
    color: var(--text-color);
    filter: none;
  }

  .badge {
    display: inline-block;
    min-width: 1.3rem;
    padding: 0 0.35rem;
    margin-left: 0.35rem;
    font-size: 0.75rem;
    line-height: 1.3rem;
    color: #fff;
    text-align: center;
    background: hsl(0deg 70% 48%);
    border-radius: 999px;
  }

  .badge.info {
    background: hsl(38deg 85% 45%);
  }

  .tabs button.active {
    color: var(--qb-accent);
    border-bottom-color: var(--qb-accent);
  }

  main {
    max-width: 1120px;
    padding: 1.5rem;
    margin: 0 auto;
  }

  footer {
    max-width: 1120px;
    padding: 0 1.5rem 2rem;
    margin: 0 auto;
    font-size: 0.82rem;
    color: var(--qb-muted);
  }

  footer p {
    margin: 0.3rem 0;
  }

  @media (width <= 767px) {
    .bar,
    .tabs,
    main,
    footer {
      padding-right: 1rem;
      padding-left: 1rem;
    }
  }

  @media print {
    .biz :global(.no-print) {
      display: none;
    }

    main {
      max-width: none;
      padding: 0;
    }
  }
</style>
