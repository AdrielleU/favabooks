<!--
  qb-fork: record that a contractor's 1099-NEC was filed (or edit it).
-->
<script lang="ts">
  import { notify, notify_err } from "../../notifications.ts";
  import type { QbContractor } from "../api.ts";
  import { delete_qb_1099_filed, put_qb_1099_filed } from "../api.ts";

  interface Props {
    contractor: QbContractor;
    year: number;
    onsaved: () => void;
    oncancel: () => void;
  }

  let { contractor: c, year, onsaved, oncancel }: Props = $props();

  const today = new Date().toISOString().slice(0, 10);
  // svelte-ignore state_referenced_locally
  let date = $state(c.filed ? c.filed.date.toISOString().slice(0, 10) : today);
  // svelte-ignore state_referenced_locally
  let f = $state({
    amount: c.nec.toFixed(2),
    withheld: "",
    method: "IRS IRIS",
    confirmation: "",
    recipient_sent: today,
    note: "",
    ...(c.filed?.fields ?? {}),
  });
  let busy = $state(false);

  async function save(event: SubmitEvent) {
    event.preventDefault();
    busy = true;
    try {
      notify(
        await put_qb_1099_filed({
          name: c.name,
          year,
          date,
          fields: { ...f },
          ...(c.filed ? { entry_hash: c.filed.entry_hash } : {}),
        }),
      );
      onsaved();
    } catch (error) {
      notify_err(error);
    } finally {
      busy = false;
    }
  }

  async function remove() {
    if (!c.filed) {
      return;
    }
    busy = true;
    try {
      notify(await delete_qb_1099_filed(c.filed.entry_hash));
      onsaved();
    } catch (error) {
      notify_err(error);
    } finally {
      busy = false;
    }
  }
</script>

<form class="filed" onsubmit={save}>
  <label>Filed on <input type="date" bind:value={date} required /></label>
  <label>Box 1 amount <input bind:value={f.amount} inputmode="decimal" /></label
  >
  <label
    >Box 4 withheld <input
      bind:value={f.withheld}
      inputmode="decimal"
      placeholder="0.00"
    /></label
  >
  <label>
    Filed with
    <select bind:value={f.method}>
      <option>IRS IRIS</option>
      <option>Tax software</option>
      <option>Accountant</option>
      <option>Paper (Form 1096)</option>
    </select>
  </label>
  <label>Confirmation <input bind:value={f.confirmation} /></label>
  <label
    >Copy sent to contractor <input
      type="date"
      bind:value={f.recipient_sent}
    /></label
  >
  <div class="btns">
    <button type="submit" class="qb-primary" disabled={busy}>Save</button>
    <button type="button" class="qb-secondary" onclick={oncancel}>Cancel</button
    >
    {#if c.filed}
      <button type="button" class="link" disabled={busy} onclick={remove}
        >Not filed after all</button
      >
    {/if}
  </div>
</form>

<style>
  .filed {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(100%, 10rem), 1fr));
    gap: 0.5rem 0.7rem;
    padding: 0.75rem;
    margin: 0.4rem 0 0.2rem;
    background: var(--background);
    border-radius: 8px;
  }

  label {
    display: flex;
    flex-direction: column;
    gap: 0.2rem;
    font-size: 0.82rem;
    font-weight: 600;
  }

  label input,
  label select {
    width: 100%;
    font-weight: 400;
  }

  .btns {
    display: flex;
    flex-wrap: wrap;
    grid-column: 1 / -1;
    gap: 0.5rem;
    align-items: center;
  }

  button.link {
    padding: 0;
    color: var(--link-color);
    background: none;
  }
</style>
