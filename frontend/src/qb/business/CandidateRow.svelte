<!--
  qb-fork: one bank transaction that looks like an income tax payment, with
  a guess at what it paid (IRS or state, which quarter, which tax year).
-->
<script lang="ts">
  import type { QbTaxCandidate } from "../api.ts";
  import { money, short_date } from "../format.ts";
  import { guess_kind, KIND_LABELS } from "./owed.ts";

  interface Props {
    candidate: QbTaxCandidate;
    currency: string;
    busy: boolean;
    onbook: (choice: {
      jurisdiction: string;
      kind: string;
      tax_year: number;
    }) => void;
    ondismiss: () => void;
  }

  let { candidate: c, currency, busy, onbook, ondismiss }: Props = $props();

  // svelte-ignore state_referenced_locally
  let choice = $state({ jurisdiction: c.jurisdiction, ...guess_kind(c.date) });
</script>

<li>
  <div class="head">
    <strong>{money(c.amount, currency)}</strong>
    <span>{short_date(c.date)} · {c.payee} {c.narration}</span>
    <span class="muted">now in {c.account}</span>
  </div>
  <div class="form">
    <select bind:value={choice.jurisdiction} aria-label="Paid to">
      <option value="federal">IRS</option>
      <option value="AZ">Arizona</option>
    </select>
    <select bind:value={choice.kind} aria-label="Payment for">
      {#each Object.entries(KIND_LABELS) as [k, label] (k)}
        <option value={k}>{label}</option>
      {/each}
    </select>
    <input
      type="number"
      aria-label="Tax year"
      bind:value={choice.tax_year}
      min="2000"
      max="2100"
    />
    <button
      type="button"
      class="qb-primary"
      disabled={busy}
      onclick={() => {
        onbook({ ...choice });
      }}
    >
      Book as income tax
    </button>
    <button
      type="button"
      class="qb-secondary"
      disabled={busy}
      onclick={ondismiss}
    >
      Not income tax
    </button>
  </div>
</li>

<style>
  li {
    padding: 0.6rem 0.75rem;
    border: 1px solid var(--border);
    border-radius: 8px;
  }

  .head {
    display: flex;
    flex-wrap: wrap;
    gap: 0.25rem 0.6rem;
    align-items: baseline;
    margin-bottom: 0.4rem;
  }

  .muted {
    font-size: 0.85rem;
    color: var(--qb-muted);
  }

  .form {
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem;
  }

  .form input {
    width: 5.5rem;
  }
</style>
