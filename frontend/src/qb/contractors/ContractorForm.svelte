<!--
  qb-fork: add or edit a contractor. The W-9 is uploaded to the ledger's
  private legal folder (legal/w9/<year>/); only the TIN's last 4 digits go
  in the books.
-->
<script lang="ts">
  import { notify, notify_err } from "../../notifications.ts";
  import type { QbContract, QbContractor } from "../api.ts";
  import {
    legal_file_url,
    put_qb_contract_upload,
    put_qb_contractor,
  } from "../api.ts";
  import { ENTITIES } from "./helpers.ts";

  interface Props {
    contractor?: QbContractor | null;
    /** Name to start with (from a suggested payee). */
    name?: string;
    /** Signed documents in the legal folder, to link the agreement. */
    agreements: QbContract[];
    onsaved: () => void;
    oncancel: () => void;
  }

  let {
    contractor = null,
    name: suggested = "",
    agreements,
    onsaved,
    oncancel,
  }: Props = $props();

  const today = new Date().toISOString().slice(0, 10);
  // svelte-ignore state_referenced_locally
  let name = $state(contractor?.name ?? suggested);
  // svelte-ignore state_referenced_locally
  let start = $state(
    contractor ? contractor.start.toISOString().slice(0, 10) : today,
  );
  // svelte-ignore state_referenced_locally
  let f = $state({
    legal_name: "",
    business_name: "",
    entity: "individual",
    tin_type: "SSN",
    tin_last4: "",
    address: "",
    email: "",
    w9: "",
    w9_date: "",
    agreement: "",
    rate: "",
    status: "active",
    aliases: "",
    e_delivery: "",
    note: "",
    ...(contractor?.fields ?? {}),
  });
  let files: FileList | undefined = $state();
  let busy = $state(false);

  async function save(event: SubmitEvent) {
    event.preventDefault();
    busy = true;
    try {
      const file = files?.[0];
      if (file) {
        f.w9 = await put_qb_contract_upload(file, "w9");
        f.w9_date ||= today;
      }
      notify(
        await put_qb_contractor({
          name,
          start,
          fields: { ...f },
          ...(contractor ? { entry_hash: contractor.entry_hash } : {}),
        }),
      );
      onsaved();
    } catch (error) {
      notify_err(error);
    } finally {
      busy = false;
    }
  }
</script>

<form class="qb-card form" onsubmit={save}>
  <h3>{contractor ? `Edit ${contractor.name}` : "Add a contractor"}</h3>
  <div class="grid">
    <label class="wide">
      Name (as it appears on payments)
      <input bind:value={name} required />
    </label>
    <label>Started <input type="date" bind:value={start} required /></label>
    <label>
      Status
      <select bind:value={f.status}>
        <option value="active">Active</option>
        <option value="ended">Ended</option>
      </select>
    </label>
    <label class="wide">
      Other names in bank imports (separate with ;)
      <input bind:value={f.aliases} placeholder="ZELLE JO SMITH; Smith IT" />
    </label>

    <h4 class="wide">From the W-9 (or W-8BEN for someone outside the US)</h4>
    <label>Legal name (line 1) <input bind:value={f.legal_name} /></label>
    <label>Business name (line 2) <input bind:value={f.business_name} /></label>
    <label>
      Tax classification
      <select bind:value={f.entity}>
        {#each ENTITIES as [value, label] (value)}<option {value}>
            {label}
          </option>{/each}
      </select>
    </label>
    <label>
      TIN type
      <select bind:value={f.tin_type}>
        <option>SSN</option>
        <option>EIN</option>
      </select>
    </label>
    <label>
      TIN, last 4 digits only
      <input
        bind:value={f.tin_last4}
        inputmode="numeric"
        maxlength="4"
        pattern={"[0-9]{4}"}
        placeholder="1234"
      />
    </label>
    <label class="wide">Address <input bind:value={f.address} /></label>
    <label>Email <input type="email" bind:value={f.email} /></label>
    <label>
      Forms by email?
      <select bind:value={f.e_delivery}>
        <option value="">Not agreed (mail)</option>
        <option value="yes">Agreed to e-delivery</option>
      </select>
    </label>
    <label class="wide">
      W-9 / W-8BEN PDF {#if f.w9}(on file: <a
          href={legal_file_url(f.w9)}
          target="_blank"
          rel="noopener noreferrer"
        >
          {f.w9}
        </a>){/if}
      <input type="file" bind:files accept=".pdf,image/*" />
    </label>
    <label>W-9 received <input type="date" bind:value={f.w9_date} /></label>

    <h4 class="wide">Agreement and pay</h4>
    <label class="wide">
      Signed agreement
      <select bind:value={f.agreement}>
        <option value="">None linked</option>
        {#each agreements as a (a.entry_hash)}
          <option value={a.path}>
            {a.fields.counterparty}: {[a.fields.template, a.fields.title].find(
              (s) => s !== undefined && s !== "",
            ) ?? a.path}
          </option>
        {/each}
      </select>
    </label>
    <label>Rate <input bind:value={f.rate} placeholder="$60/hour" /></label>
    <label class="wide">Note <input bind:value={f.note} /></label>
  </div>
  <div class="btns">
    <button type="submit" class="qb-primary" disabled={busy}>Save</button>
    <button type="button" class="qb-secondary" onclick={oncancel}>
      Cancel
    </button>
  </div>
  <p class="muted">
    The full SSN or EIN stays on the W-9 in your private legal folder; the books
    keep only the last 4.
  </p>
</form>

<style>
  .form {
    border-top: 4px solid var(--qb-accent-strong);
  }

  h3 {
    margin: 0 0 0.6rem;
    font-size: 1rem;
  }

  h4 {
    margin: 0.4rem 0 0;
    font-size: 0.8rem;
    color: var(--qb-muted);
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }

  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(100%, 13rem), 1fr));
    gap: 0.6rem 0.8rem;
  }

  .wide {
    grid-column: 1 / -1;
  }

  label {
    display: flex;
    flex-direction: column;
    gap: 0.25rem;
    font-size: 0.84rem;
    font-weight: 600;
  }

  label input,
  label select {
    width: 100%;
    font-weight: 400;
  }

  .btns {
    display: flex;
    gap: 0.5rem;
    margin-top: 0.9rem;
  }

  .muted {
    margin: 0.6rem 0 0;
    font-size: 0.82rem;
    color: var(--qb-muted);
  }
</style>
