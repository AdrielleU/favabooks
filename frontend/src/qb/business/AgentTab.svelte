<!--
  qb-fork: Business filings → Statutory agent. The recommended agent
  service, how to switch to it, and saving it (plus a renewal reminder) to
  Business details.
-->
<script lang="ts">
  import { notify, notify_err } from "../../notifications.ts";
  import { router } from "../../router.ts";
  import type { QbFormation } from "../api.ts";
  import { put_qb_event } from "../api.ts";
  import { money, short_date } from "../format.ts";
  import Icon from "../Icon.svelte";
  import { is_agent, next_year, type TabId } from "./helpers.ts";
  import type { Profile } from "./profile.ts";
  import type { StateKit } from "./types.ts";

  interface Props {
    kit: StateKit;
    formation: QbFormation;
    details: Record<string, string>;
    profile: Profile;
    go: (tab: TabId, doc?: string) => void;
  }

  let { kit, formation, details, profile = $bindable(), go }: Props = $props();

  let current = $derived(details["registered-agent"] ?? "");
  let ours = $derived(is_agent(current, kit.agent.name));
  const today = new Date().toISOString().slice(0, 10);
  let started = $state(today);
  let busy = $state(false);

  /** Use the service in the templates; remember the old agent for L020. */
  function use_agent() {
    if (current && !ours && !profile.old_agent) {
      profile.old_agent = current.split(",")[0]?.trim() ?? current;
    }
    profile.agent_name = kit.agent.name;
    profile.agent_address = kit.agent.address;
  }

  async function save() {
    busy = true;
    try {
      use_agent();
      await put_qb_event({
        date: started,
        type: "registered-agent",
        description: `${kit.agent.name}, ${kit.agent.address}`,
      });
      notify(
        await put_qb_event({
          date: next_year(started),
          type: "agent-renewal",
          description: `Renew ${kit.agent.name} (${money(kit.agent.price_per_year, "USD")}/yr)`,
        }),
      );
      router.reload();
    } catch (error) {
      notify_err(error);
    } finally {
      busy = false;
    }
  }
</script>

<div class="cols">
  <section class="qb-card agent">
    <p class="eyebrow">Recommended {kit.agent_term}</p>
    <h2>{kit.agent.name}</h2>
    <p class="price">
      {money(kit.agent.price_per_year, "USD")}<span>/year</span>
    </p>
    <ul class="includes">
      {#each kit.agent.includes as line (line)}
        <li><Icon name="circle-check" size={16} />{line}</li>
      {/each}
    </ul>
    <p class="contact muted">
      {kit.agent.address}<br />
      {kit.agent.phone} ·
      <a href={kit.agent.site} target="_blank" rel="noopener noreferrer">
        {new URL(kit.agent.site).host}
      </a>
    </p>
    <div class="btns">
      <a
        class="button qb-primary"
        href={kit.agent.order_url}
        target="_blank"
        rel="noopener noreferrer"
      >
        Order agent service <Icon name="external-link" size={14} />
      </a>
      <button type="button" class="qb-secondary" onclick={use_agent}>
        Use in my templates
      </button>
    </div>
  </section>

  <div class="side">
    <section class="qb-card">
      <h3>Now</h3>
      {#if current}
        <p class="strong">{current}</p>
      {:else}
        <p class="muted">No agent saved in Business details.</p>
      {/if}
      {#if formation.agent_paid_through}
        <p class="muted small">
          Last agent payment in the books runs to
          {short_date(formation.agent_paid_through)}. Formation services
          auto-renew (ZenBusiness: $199/yr), so switch before that date.
        </p>
      {/if}
    </section>

    {#if !ours}
      <section class="qb-card">
        <h3>Switch in 4 steps</h3>
        <ol class="switch">
          <li>
            Order {kit.agent.name}; they send the signed
            <strong>Statutory Agent Acceptance (M002)</strong>.
          </li>
          <li>
            File a <strong>Statement of Change (L020)</strong> with the
            Commission: $5.
            <button
              type="button"
              class="link"
              onclick={() => {
                use_agent();
                go("templates", "agent-change");
              }}
            >
              Prepare it
            </button>
          </li>
          <li>
            Once approved, cancel the old service's auto-renewal and ask for
            unused time back.
          </li>
          <li>Save the new agent below.</li>
        </ol>
      </section>
    {/if}

    <section class="qb-card">
      <h3>Save to Business details</h3>
      <p class="muted small">
        Adds a "registered-agent" detail and a renewal reminder a year later.
      </p>
      <label>
        Agent service starts
        <input type="date" bind:value={started} />
      </label>
      <button
        type="button"
        class="qb-primary"
        disabled={busy || !started}
        onclick={save}
      >
        Save {kit.agent.name}
      </button>
    </section>
  </div>
</div>

<style>
  .cols {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 24rem), 1fr));
    gap: 1.25rem;
    align-items: start;
  }

  .side {
    display: grid;
    gap: 1.25rem;
  }

  .agent {
    border-top: 4px solid var(--qb-accent-strong);
  }

  .eyebrow {
    margin: 0;
    font-size: 0.78rem;
    font-weight: 700;
    color: var(--qb-accent);
    text-transform: uppercase;
    letter-spacing: 0.05em;
  }

  h2 {
    margin: 0.2rem 0;
  }

  h3 {
    margin: 0 0 0.6rem;
    font-size: 1rem;
  }

  .price {
    margin: 0 0 1rem;
    font-size: 2rem;
    font-weight: 700;
  }

  .price span {
    font-size: 1rem;
    font-weight: 400;
    color: var(--qb-muted);
  }

  .includes {
    display: grid;
    gap: 0.5rem;
    padding: 0;
    margin: 0 0 1rem;
    list-style: none;
  }

  .includes li {
    display: flex;
    gap: 0.5rem;
    align-items: flex-start;
  }

  .includes :global(svg) {
    flex: none;
    margin-top: 0.15rem;
    color: var(--qb-accent);
  }

  .contact {
    line-height: 1.5;
  }

  .btns {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
  }

  .btns .button {
    display: inline-flex;
    gap: 0.35rem;
    align-items: center;
    color: #fff;
    text-decoration: none;
  }

  .muted {
    color: var(--qb-muted);
  }

  .small {
    font-size: 0.85rem;
  }

  .strong {
    font-weight: 600;
  }

  .switch {
    display: grid;
    gap: 0.5rem;
    padding-left: 1.2rem;
    margin: 0;
    line-height: 1.45;
    list-style: decimal;
  }

  label {
    display: flex;
    flex-direction: column;
    gap: 0.3rem;
    margin-bottom: 0.75rem;
    font-size: 0.88rem;
  }

  label input {
    max-width: 12rem;
  }
</style>
