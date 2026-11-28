<!--
  qb-fork: record (or edit) a signed document from the legal folder as a
  `custom "contract"` entry: who it's with, which template and version,
  dates, renewal and the e-signature envelope.
-->
<script lang="ts">
  import { notify, notify_err } from "../../notifications.ts";
  import type { QbContract, QbContractTemplate } from "../api.ts";
  import { legal_file_url, put_qb_contract } from "../api.ts";
  import Icon from "../Icon.svelte";
  import { guess_template } from "./contracts.ts";

  interface Props {
    path: string;
    templates: QbContractTemplate[];
    /** The record being edited, if any. */
    contract?: QbContract | null;
    onsaved: () => void;
    oncancel: () => void;
  }

  let { path, templates, contract = null, onsaved, oncancel }: Props = $props();

  const today = new Date().toISOString().slice(0, 10);
  // svelte-ignore state_referenced_locally
  const start = contract?.fields ?? {};
  // svelte-ignore state_referenced_locally
  const guessed = contract ? "" : guess_template(path, templates);
  // svelte-ignore state_referenced_locally
  let date = $state(
    contract ? contract.date.toISOString().slice(0, 10) : today,
  );
  let f = $state({
    counterparty: "",
    title: "",
    template: guessed,
    template_version: "",
    variant: "",
    effective: "",
    expires: "",
    renewal: "",
    notice_days: "",
    status: "active",
    signed_via: "Zoho Sign",
    envelope: "",
    value: "",
    note: "",
    ...start,
  });
  let busy = $state(false);
  let chosen = $derived(templates.find((t) => t.id === f.template));

  // Keep the version in step with the chosen template for new records.
  $effect(() => {
    if (!contract && chosen && !f.template_version) {
      f.template_version = chosen.version;
    }
  });

  async function save(event: SubmitEvent) {
    event.preventDefault();
    busy = true;
    try {
      notify(
        await put_qb_contract({
          path,
          date,
          fields: { ...f },
          ...(contract ? { entry_hash: contract.entry_hash } : {}),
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
  <div class="top">
    <h3>{contract ? "Edit record" : "Record a signed document"}</h3>
    <a href={legal_file_url(path)} target="_blank" rel="noopener noreferrer"
      ><Icon name="file-text" size={14} />{path}</a
    >
  </div>
  <div class="grid">
    <label class="wide">
      With (counterparty)
      <input
        bind:value={f.counterparty}
        required
        placeholder="Acme Dental PLLC"
      />
    </label>
    <label>
      Template
      <select bind:value={f.template}>
        <option value="">Other / none</option>
        {#each templates as t (t.id)}
          <option value={t.id}>{t.id}: {t.title}</option>
        {/each}
      </select>
    </label>
    <label>
      Template version
      <input
        bind:value={f.template_version}
        placeholder={chosen?.version ?? ""}
      />
    </label>
    {#if !f.template}
      <label class="wide">
        Document title
        <input bind:value={f.title} placeholder="e.g. Office lease" />
      </label>
    {/if}
    {#if chosen && chosen.files.length > 1}
      <label>
        Signed as
        <select bind:value={f.variant}>
          <option value="">—</option>
          {#each chosen.files as file (file.variant)}
            <option value={file.variant}
              >{file.variant === "dba"
                ? "d/b/a name"
                : file.variant === "llc"
                  ? "LLC legal name"
                  : file.variant}</option
            >
          {/each}
        </select>
      </label>
    {/if}
    <label>Signed on <input type="date" bind:value={date} required /></label>
    <label>Effective <input type="date" bind:value={f.effective} /></label>
    <label>Expires <input type="date" bind:value={f.expires} /></label>
    <label>
      Renewal
      <select bind:value={f.renewal}>
        <option value="">Doesn't renew</option>
        <option value="auto">Renews automatically</option>
        <option value="manual">Renew by agreement</option>
      </select>
    </label>
    {#if f.renewal === "auto"}
      <label>
        Notice to cancel (days before expiry)
        <input
          inputmode="numeric"
          bind:value={f.notice_days}
          placeholder="30"
        />
      </label>
    {/if}
    <label>
      Status
      <select bind:value={f.status}>
        <option value="active">Active</option>
        <option value="ended">Ended / terminated</option>
      </select>
    </label>
    <label>Signed via <input bind:value={f.signed_via} /></label>
    <label>
      Envelope / request ID
      <input bind:value={f.envelope} placeholder="From Zoho Sign" />
    </label>
    <label
      >Contract value <input
        bind:value={f.value}
        placeholder="$1,200/month"
      /></label
    >
    <label class="wide">Note <input bind:value={f.note} /></label>
  </div>
  <div class="btns">
    <button type="submit" class="qb-primary" disabled={busy}>Save</button>
    <button type="button" class="qb-secondary" onclick={oncancel}>Cancel</button
    >
  </div>
  <p class="muted">
    Saved in the ledger with the file's fingerprint (SHA-256), so a PDF that
    changes after signing is flagged.
  </p>
</form>

<style>
  .form {
    border-top: 4px solid var(--qb-accent-strong);
  }

  .top {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem 1rem;
    align-items: baseline;
    justify-content: space-between;
  }

  h3 {
    margin: 0 0 0.6rem;
    font-size: 1rem;
  }

  .top a {
    display: inline-flex;
    gap: 0.3rem;
    align-items: center;
    font-size: 0.85rem;
    overflow-wrap: anywhere;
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
