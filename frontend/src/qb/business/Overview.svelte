<!--
  qb-fork: Business filings → Overview. What the books show was paid for
  legal and formation services, what doing it yourself costs, the current
  statutory agent, and dated reminders.
-->
<script lang="ts">
  import { url_for } from "../../helpers.ts";
  import type { QbEvents, QbFormation } from "../api.ts";
  import { money, short_date } from "../format.ts";
  import Icon from "../Icon.svelte";
  import {
    days_between,
    diy_totals,
    is_agent,
    spend_by_payee,
    type TabId,
  } from "./helpers.ts";
  import type { TaskStatus } from "./taxes.ts";
  import type { StateKit } from "./types.ts";

  interface Props {
    kit: StateKit;
    formation: QbFormation;
    details: Record<string, string>;
    events: QbEvents;
    go: (tab: TabId, doc?: string) => void;
    next_taxes: TaskStatus[];
  }

  let { kit, formation, details, events, go, next_taxes }: Props = $props();

  let spend = $derived(spend_by_payee(formation.rows));
  let paid = $derived(spend.reduce((s, p) => s + p.total, 0));
  let currency = $derived(spend[0]?.currency ?? "USD");
  let diy = $derived(diy_totals(kit.diy));
  let agent = $derived(details["registered-agent"] ?? "");
  let ours = $derived(is_agent(agent, kit.agent.name));
  let upcoming = $derived(
    events.events
      .filter((e) => e.date > events.today)
      .toSorted((a, b) => a.date.getTime() - b.date.getTime())
      .slice(0, 5),
  );
</script>

<section class="hero qb-card">
  <div>
    <h2>Run your {kit.name} LLC's paperwork yourself</h2>
    <p>
      Formation services resell a $50 online state filing, add a yearly agent
      fee, and charge for things that are free (the EIN) or no longer required
      (the BOI report). Here you get the same steps with official links, fees,
      and fill-in templates, with
      <strong>{kit.agent.name}</strong> as your {kit.agent_term} at
      {money(kit.agent.price_per_year, "USD")}/yr.
    </p>
  </div>
  <div class="hero-actions">
    <button
      type="button"
      class="qb-primary"
      onclick={() => {
        go("start");
      }}
    >
      Start an LLC <Icon name="arrow-right" size={16} />
    </button>
    <button
      type="button"
      class="qb-secondary"
      onclick={() => {
        go("templates", "agent-change");
      }}
    >
      Switch my agent
    </button>
    <button
      type="button"
      class="qb-secondary"
      onclick={() => {
        go("templates");
      }}
    >
      Templates
    </button>
  </div>
</section>

<div class="grid">
  <section class="qb-card taxes">
    <h3><Icon name="calendar" size={16} /> Next tax dates</h3>
    {#if next_taxes.length}
      <ul class="plain">
        {#each next_taxes as t (t.id)}
          <li class:late={t.days < 0}>
            <span class="muted">
              {short_date(new Date(`${t.due}T00:00:00Z`))}
            </span>
            {t.title}
            {#if t.days < 0}<strong class="late-tag">late</strong>{/if}
          </li>
        {/each}
      </ul>
    {:else}
      <p class="muted">Nothing open. Nice.</p>
    {/if}
    <button
      type="button"
      class="link"
      onclick={() => {
        go("taxes");
      }}
    >
      Open the tax checklist
    </button>
  </section>

  <section class="qb-card">
    <h3><Icon name="receipt" size={16} /> Paid for legal & formation</h3>
    {#if spend.length}
      <p class="big">{money(paid, currency)}</p>
      <p class="muted small">
        From your books: Expenses:Legal and known formation services.
      </p>
      {#each spend as p (p.payee)}
        <details>
          <summary>
            <span>{p.payee}</span>
            <span class="num">{money(p.total, p.currency)}</span>
          </summary>
          <ul>
            {#each p.rows as r (r.entry_hash)}
              <li>
                <span class="muted">{short_date(r.date)}</span>
                <span class="what">
                  {r.narration}
                  {#if r.document}
                    <span title={r.document}>
                      <Icon name="paperclip" size={13} label="Receipt" />
                    </span>
                  {/if}
                </span>
                <span class="num">{money(r.amount, r.currency)}</span>
              </li>
            {/each}
          </ul>
        </details>
      {/each}
    {:else}
      <p class="muted">
        Nothing yet. Formation costs booked to Expenses:Legal (or paid to
        ZenBusiness, LegalZoom and the like) show here.
      </p>
    {/if}
  </section>

  <section class="qb-card">
    <h3>
      <Icon name="calculator" size={16} /> Doing it yourself in {kit.name}
    </h3>
    <p class="big">
      {money(diy.first_year, "USD")}
      <span class="muted small">
        first year, then {money(diy.yearly, "USD")}/yr
      </span>
    </p>
    <table>
      <tbody>
        {#each kit.diy as c (c.label)}
          <tr>
            <td>{c.label}<br /><span class="muted small">{c.note}</span></td>
            <td class="num">{c.amount ? money(c.amount, "USD") : "Free"}</td>
          </tr>
        {/each}
      </tbody>
    </table>
    {#if paid > diy.first_year}
      <p class="save">
        <Icon name="circle-check" size={16} />
        {money(paid - diy.first_year, currency)} less than you paid.
      </p>
    {/if}
  </section>

  <section class="qb-card">
    <h3><Icon name="scale" size={16} /> Your {kit.agent_term}</h3>
    {#if agent}
      <p class="agent">{agent}</p>
    {:else}
      <p class="muted">Not saved in Business details yet.</p>
    {/if}
    {#if formation.agent_paid_through && !ours}
      <p class="small">
        Paid through <strong>{short_date(formation.agent_paid_through)}</strong>
        ({days_between(formation.today, formation.agent_paid_through) >= 0
          ? `in ${String(days_between(formation.today, formation.agent_paid_through))} days`
          : "expired or auto-renewed; check the provider"}).
      </p>
    {/if}
    {#if !ours}
      <div class="callout">
        <p>
          <strong>{kit.agent.name}</strong>: {money(
            kit.agent.price_per_year,
            "USD",
          )}/yr, Phoenix address, local support.
          {#if agent}Switching costs a $5 state filing.{/if}
        </p>
        <button
          type="button"
          class="qb-primary"
          onclick={() => {
            go("agent");
          }}
        >
          {agent ? "Switch" : "Choose"} agent
        </button>
      </div>
    {:else}
      <p class="save">
        <Icon name="circle-check" size={16} /> You're with {kit.agent.name}.
      </p>
    {/if}
  </section>

  <section class="qb-card">
    <h3><Icon name="bell" size={16} /> Coming up</h3>
    {#if upcoming.length}
      <ul class="plain">
        {#each upcoming as e (e.entry_hash)}
          <li>
            <span class="muted">{short_date(e.date)}</span>
            {e.description}
          </li>
        {/each}
      </ul>
    {:else}
      <p class="muted">
        No reminders. Add renewal dates from the Statutory agent or Yearly
        upkeep tabs.
      </p>
    {/if}
    <a href={$url_for("qb_events/")}>All business details & dates</a>
  </section>
</div>

<style>
  .hero {
    display: flex;
    flex-wrap: wrap;
    gap: 1rem 2rem;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 1.25rem;
    background: linear-gradient(
      120deg,
      var(--qb-accent-soft),
      var(--qb-surface) 70%
    );
  }

  .hero div:first-child {
    flex: 1 1 28rem;
  }

  .hero h2 {
    margin: 0 0 0.4rem;
    font-size: 1.35rem;
  }

  .hero p {
    margin: 0;
    line-height: 1.5;
  }

  .hero-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
  }

  .hero-actions button {
    display: inline-flex;
    gap: 0.35rem;
    align-items: center;
  }

  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 22rem), 1fr));
    gap: 1.25rem;
  }

  h3 {
    display: flex;
    gap: 0.45rem;
    align-items: center;
    margin: 0 0 0.75rem;
    font-size: 1rem;
  }

  .big {
    margin: 0 0 0.25rem;
    font-size: 1.7rem;
    font-weight: 700;
  }

  .small {
    font-size: 0.85rem;
  }

  .muted {
    color: var(--qb-muted);
  }

  .num {
    font-variant-numeric: tabular-nums;
    text-align: right;
    white-space: nowrap;
  }

  details {
    min-width: 0;
    margin: 0;
    border: 0;
    border-top: 1px solid var(--border);
  }

  .grid > section {
    min-width: 0;
  }

  details summary {
    justify-content: space-between;
    padding: 0.5rem 0 0.5rem 1.6rem;
    font-weight: 600;
    background: none;
  }

  details summary::before {
    left: 0.3rem;
  }

  details ul {
    padding: 0;
    margin: 0 0 0.5rem;
    list-style: none;
  }

  details li {
    display: grid;
    grid-template-columns: 6.5rem 1fr auto;
    gap: 0.5rem;
    padding: 0.25rem 0;
    font-size: 0.88rem;
  }

  table {
    width: 100%;
  }

  table {
    table-layout: fixed;
  }

  td {
    padding: 0.4rem 0;
    vertical-align: top;
    overflow-wrap: anywhere;
  }

  td.num {
    width: 5.5rem;
    padding-left: 0.75rem;
  }

  .save {
    display: flex;
    gap: 0.4rem;
    align-items: center;
    margin: 0.75rem 0 0;
    font-weight: 600;
    color: var(--qb-accent);
  }

  .agent {
    font-weight: 600;
  }

  .callout {
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem;
    align-items: center;
    padding: 0.75rem;
    margin-top: 0.75rem;
    background: var(--qb-accent-soft);
    border-radius: 8px;
  }

  .callout p {
    flex: 1 1 14rem;
    margin: 0;
  }

  .plain {
    padding: 0;
    margin: 0 0 0.75rem;
    list-style: none;
  }

  .plain li {
    padding: 0.3rem 0;
  }

  .late-tag {
    margin-left: 0.3rem;
    font-size: 0.78rem;
    color: light-dark(hsl(0deg 70% 42%), hsl(0deg 80% 70%));
  }

  button.link {
    padding: 0;
    color: var(--link-color);
    background: none;
  }

  .plain .muted {
    display: inline-block;
    min-width: 6.5rem;
  }
</style>
