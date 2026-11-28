<!--
  qb-fork: Business filings → Yearly upkeep. What comes back every year,
  what only comes up when something changes, and what this state doesn't
  require (so nobody sells it to you).
-->
<script lang="ts">
  import { url_for } from "../../helpers.ts";
  import type { QbFormation } from "../api.ts";
  import { money, short_date } from "../format.ts";
  import Icon from "../Icon.svelte";
  import type { StateKit } from "./types.ts";

  interface Props {
    kit: StateKit;
    formation: QbFormation;
  }

  let { kit, formation }: Props = $props();

  let required = $derived(kit.upkeep.filter((u) => u.not_required !== true));
  let skipped = $derived(kit.upkeep.filter((u) => u.not_required === true));
</script>

<h2>Keeping a {kit.name} LLC in good standing</h2>
<p class="muted intro">
  Put dated reminders on
  <a href={$url_for("qb_events/")}>Business details</a>; they show on the
  Overview and as a count next to Business details in the books' menu.
  {#if formation.agent_paid_through}
    Your last agent payment runs to {short_date(formation.agent_paid_through)}.
  {/if}
</p>

<div class="list">
  {#each required as u (u.id)}
    <section class="qb-card item">
      <div class="when"><Icon name="calendar" size={15} />{u.when}</div>
      <h3>
        {u.title}
        {#if u.fee}<span class="fee">{money(u.fee, "USD")}</span>{/if}
      </h3>
      <p>{u.body}</p>
      {#if u.link}
        <a href={u.link.href} target="_blank" rel="noopener noreferrer">
          {u.link.label}
          <Icon name="external-link" size={13} />
        </a>
      {/if}
    </section>
  {/each}
</div>

<h3 class="skip-title">Not required in {kit.name}: don't pay for these</h3>
<div class="list">
  {#each skipped as u (u.id)}
    <section class="qb-card item skipped">
      <div class="when"><Icon name="x" size={15} />{u.when}</div>
      <h3>{u.title}</h3>
      <p>{u.body}</p>
      {#if u.link}
        <a href={u.link.href} target="_blank" rel="noopener noreferrer">
          {u.link.label}
          <Icon name="external-link" size={13} />
        </a>
      {/if}
    </section>
  {/each}
</div>

<style>
  h2 {
    margin: 0 0 0.25rem;
  }

  .intro {
    margin: 0 0 1rem;
  }

  .muted {
    color: var(--qb-muted);
  }

  .list {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(100%, 20rem), 1fr));
    gap: 1rem;
  }

  .item h3 {
    display: flex;
    gap: 0.5rem;
    align-items: center;
    justify-content: space-between;
    margin: 0.35rem 0;
    font-size: 1rem;
  }

  .item p {
    margin: 0 0 0.5rem;
    line-height: 1.5;
  }

  .when {
    display: flex;
    gap: 0.35rem;
    align-items: center;
    font-size: 0.8rem;
    font-weight: 600;
    color: var(--qb-accent);
  }

  .fee {
    padding: 0.1rem 0.5rem;
    font-size: 0.78rem;
    color: var(--qb-accent);
    background: var(--qb-accent-soft);
    border-radius: 999px;
  }

  .skip-title {
    margin: 2rem 0 0.75rem;
    font-size: 1rem;
  }

  .skipped {
    background: transparent;
    box-shadow: none;
  }

  .skipped .when {
    color: var(--qb-muted);
  }
</style>
