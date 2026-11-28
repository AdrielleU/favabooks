<!--
  qb-fork: Business filings → Contracts. The ledger's legal folder:
  templates to send for signature (from a contract build's manifest, or
  loose PDFs), signed PDFs (uploaded here or dropped into legal/signed/),
  and a register of what's signed, with expiry and notice deadlines.
-->
<script lang="ts">
  import { notify, notify_err } from "../../notifications.ts";
  import { router } from "../../router.ts";
  import type { QbContract, QbContracts } from "../api.ts";
  import {
    delete_qb_contract,
    legal_file_url,
    put_qb_contract_upload,
  } from "../api.ts";
  import { short_date } from "../format.ts";
  import Icon from "../Icon.svelte";
  import ContractForm from "./ContractForm.svelte";
  import {
    contract_status,
    deadlines,
    file_size,
    grouped,
    template_of,
  } from "./contracts.ts";

  interface Props {
    data: QbContracts;
  }

  let { data }: Props = $props();

  const ZOHO_SIGN = "https://sign.zoho.com/";
  let editing: { path: string; contract: QbContract | null } | null =
    $state(null);
  let busy = $state(false);
  let show_ended = $state(false);
  let upload_input: HTMLInputElement | undefined = $state();

  let coming = $derived(deadlines(data.contracts, data.today));
  let statuses = $derived(
    new Map(
      data.contracts.map((c) => [c.entry_hash, contract_status(c, data.today)]),
    ),
  );
  let active = $derived(
    data.contracts.filter((c) => statuses.get(c.entry_hash) !== "ended"),
  );
  let shown = $derived(show_ended ? data.contracts : active);
  let problems = $derived(data.contracts.filter((c) => c.changed || !c.exists));

  const STATUS_TEXT = {
    active: "Active",
    renews: "Renewed",
    expired: "Expired",
    ended: "Ended",
  };
  const days_text = (days: number) =>
    days === 0 ? "today" : `in ${String(days)} day${days === 1 ? "" : "s"}`;
  const date_text = (iso: string | undefined) =>
    iso !== undefined && iso !== ""
      ? short_date(new Date(`${iso}T00:00:00Z`))
      : "—";

  function done() {
    editing = null;
    router.reload();
  }

  async function upload(files: FileList | null) {
    const file = files?.[0];
    if (!file) {
      return;
    }
    busy = true;
    try {
      const path = await put_qb_contract_upload(file);
      notify(`Saved to ${data.folder}/${path}.`);
      editing = { path, contract: null };
      router.reload();
    } catch (error) {
      notify_err(error);
    } finally {
      busy = false;
      if (upload_input) {
        upload_input.value = "";
      }
    }
  }

  async function remove(c: QbContract) {
    if (!window.confirm(`Remove the record for ${c.path}? The file stays.`)) {
      return;
    }
    try {
      notify(await delete_qb_contract(c.entry_hash));
      router.reload();
    } catch (error) {
      notify_err(error);
    }
  }

  function ondrop(event: DragEvent) {
    event.preventDefault();
    void upload(event.dataTransfer?.files ?? null);
  }
</script>

<div class="head">
  <div>
    <h2>Contracts</h2>
    <p class="muted">
      Templates and signed documents in <code>{data.folder}/</code>, next to
      your books. Send a template for signature in Zoho Sign, then add the
      signed PDF here.
    </p>
  </div>
  <div class="btns">
    <a
      class="button qb-secondary"
      href={ZOHO_SIGN}
      target="_blank"
      rel="noopener noreferrer"
    >
      Zoho Sign <Icon name="external-link" size={13} />
    </a>
    <label class="button qb-primary upload" class:disabled={busy}>
      <Icon name="upload" size={15} /> Add signed PDF
      <input
        bind:this={upload_input}
        type="file"
        accept=".pdf,.docx,.doc,.png,.jpg"
        disabled={busy}
        onchange={async (e) => upload(e.currentTarget.files)}
      />
    </label>
  </div>
</div>

{#if !data.exists}
  <section class="qb-card empty">
    <h3>No legal folder yet</h3>
    <p>
      Make a <code>{data.folder}/</code> folder next to your main ledger file
      with
      <code>templates/</code> (contract templates; a contract build's
      <code>dist/manifest.json</code> is read if there) and <code>signed/</code> (signed
      PDFs). Or add a signed PDF above and the folder is made for you.
    </p>
  </section>
{/if}

<div class="stats">
  <div class="stat"><strong>{active.length}</strong><span>active</span></div>
  <div class="stat" class:alert={coming.length > 0}>
    <strong>{coming.length}</strong><span>dates in 120 days</span>
  </div>
  <div class="stat" class:alert={data.unrecorded.length > 0}>
    <strong>{data.unrecorded.length}</strong><span>need details</span>
  </div>
  <div class="stat">
    <strong>{data.templates.length}</strong><span>templates</span>
  </div>
</div>

{#if editing}
  <ContractForm
    path={editing.path}
    contract={editing.contract}
    templates={data.templates}
    onsaved={done}
    oncancel={() => {
      editing = null;
    }}
  />
{/if}

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div
  class="columns"
  ondragover={(e) => {
    e.preventDefault();
  }}
  {ondrop}
>
  <div class="main">
    {#if data.unrecorded.length}
      <section class="qb-card">
        <h3><Icon name="inbox" size={16} /> Signed files that need details</h3>
        <ul class="files">
          {#each data.unrecorded as file (file.path)}
            <li>
              <a
                href={legal_file_url(file.path)}
                target="_blank"
                rel="noopener noreferrer"
              >
                <Icon name="file-text" size={14} />{file.name}
              </a>
              <span class="muted small">
                {file.path} · {file_size(file.size)} · {short_date(
                  file.modified,
                )}
              </span>
              <button
                type="button"
                class="qb-primary"
                onclick={() => {
                  editing = { path: file.path, contract: null };
                }}
              >
                Record
              </button>
            </li>
          {/each}
        </ul>
      </section>
    {/if}

    {#if problems.length}
      <section class="qb-card warn">
        <h3><Icon name="triangle-alert" size={16} /> Check these files</h3>
        <ul class="plain">
          {#each problems as c (c.entry_hash)}
            <li>
              <strong>{c.fields.counterparty}</strong>:
              {c.exists
                ? "the PDF changed after it was recorded. Compare it with the copy in Zoho Sign."
                : `the file ${c.path} is missing from the legal folder.`}
            </li>
          {/each}
        </ul>
      </section>
    {/if}

    <section class="qb-card">
      <div class="title-row">
        <h3><Icon name="briefcase" size={16} /> Signed documents</h3>
        <label class="check">
          <input type="checkbox" bind:checked={show_ended} /> Show ended
        </label>
      </div>
      {#if shown.length}
        <table>
          <thead>
            <tr>
              <th>With</th><th>Document</th><th>Signed</th><th>Expires</th><th
              ></th>
            </tr>
          </thead>
          <tbody>
            {#each shown as c (c.entry_hash)}
              {@const t = template_of(c, data.templates)}
              {@const s = statuses.get(c.entry_hash) ?? "active"}
              <tr class="s-{s}">
                <td>
                  <strong>{c.fields.counterparty}</strong>
                  {#if s !== "active"}<span class="badge b-{s}">
                      {STATUS_TEXT[s]}
                    </span>{/if}
                  {#if c.fields.value}<br /><span class="muted small">
                      {c.fields.value}
                    </span>{/if}
                </td>
                <td>
                  {t.template?.title ??
                    c.fields.title ??
                    c.fields.template ??
                    "—"}
                  <br /><span class="muted small">
                    {c.fields.template ?? ""}{c.fields.template_version !==
                      undefined && c.fields.template_version !== ""
                      ? ` v${c.fields.template_version}`
                      : ""}{c.fields.variant !== undefined &&
                    c.fields.variant !== ""
                      ? ` · ${c.fields.variant}`
                      : ""}{c.fields.signed_via !== undefined &&
                    c.fields.signed_via !== ""
                      ? ` · ${c.fields.signed_via}`
                      : ""}
                  </span>
                  {#if t.outdated}<br /><span class="small note">
                      Template is now v{t.template?.version}
                    </span>{/if}
                </td>
                <td class="nowrap">{short_date(c.date)}</td>
                <td class="nowrap">
                  {date_text(c.fields.expires)}
                  {#if c.fields.renewal === "auto"}<br /><span
                      class="muted small"
                    >
                      auto-renews
                    </span>{/if}
                </td>
                <td class="actions">
                  <div>
                    {#if c.exists}
                      <a
                        href={legal_file_url(c.path)}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        Open
                      </a>
                    {/if}
                    <button
                      type="button"
                      class="link"
                      onclick={() => {
                        editing = { path: c.path, contract: c };
                      }}
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      class="link"
                      onclick={async () => remove(c)}
                    >
                      Remove
                    </button>
                  </div>
                </td>
              </tr>
            {/each}
          </tbody>
        </table>
      {:else}
        <p class="muted">
          Nothing recorded yet. Add a signed PDF, or drop one into
          <code>{data.folder}/signed/</code> and record it.
        </p>
      {/if}
    </section>

    <section class="qb-card">
      <h3><Icon name="file-text" size={16} /> Templates</h3>
      {#if data.templates.length}
        {#each grouped(data.templates) as [group, templates] (group)}
          <h4>{group || "Other templates"}</h4>
          <ul class="templates">
            {#each templates as t (t.id)}
              <li>
                <div>
                  <strong>{t.title}</strong>
                  <span class="muted small">
                    {t.id}{t.version ? ` · v${t.version}` : ""}{t.standard
                      ? ` · ${t.standard}`
                      : ""}
                  </span>
                  {#if t.signers.length}
                    <span class="muted small">
                      Signed by {t.signers.join(" and ")}
                    </span>
                  {/if}
                </div>
                <div class="links">
                  {#each t.files as file (file.path)}
                    {#if file.exists}
                      <a
                        href={legal_file_url(file.path)}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        {file.variant === "dba"
                          ? "PDF (d/b/a)"
                          : file.variant === "llc"
                            ? "PDF (LLC)"
                            : "PDF"}
                      </a>
                    {:else}
                      <span class="muted small" title={file.path}>
                        {file.variant}: not built
                      </span>
                    {/if}
                  {/each}
                </div>
              </li>
            {/each}
          </ul>
        {/each}
      {:else}
        <p class="muted">
          No templates in <code>{data.folder}/templates/</code>.
        </p>
      {/if}
    </section>
  </div>

  <div class="side">
    <section class="qb-card">
      <h3><Icon name="bell" size={16} /> Coming dates</h3>
      {#if coming.length}
        <ul class="plain dates">
          {#each coming as d (`${d.entry_hash}${d.kind}`)}
            <li>
              <strong>{date_text(d.date)}</strong>
              <span class="muted small">{days_text(d.days)}</span><br />
              {d.kind === "notice"
                ? `Last day to give notice to cancel: ${d.counterparty}`
                : `${d.counterparty} expires`}
            </li>
          {/each}
        </ul>
      {:else}
        <p class="muted small">
          Nothing expires or needs notice in the next 120 days.
        </p>
      {/if}
    </section>
    <section class="qb-card how">
      <h3>How it works</h3>
      <ol>
        <li>Open a template and send it from Zoho Sign.</li>
        <li>
          When everyone has signed, download the signed PDF (and Zoho's
          completion certificate if you like).
        </li>
        <li>
          Add it with <em>Add signed PDF</em> (it goes to
          <code>signed/&lt;year&gt;/</code>), or copy it into that folder.
        </li>
        <li>Record who it's with, the template and the dates.</li>
      </ol>
    </section>
  </div>
</div>

<style>
  .head {
    display: flex;
    flex-wrap: wrap;
    gap: 1rem;
    align-items: flex-end;
    justify-content: space-between;
  }

  .head h2 {
    margin: 0 0 0.25rem;
  }

  .head p {
    margin: 0;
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
    text-decoration: none;
    cursor: pointer;
  }

  .upload {
    color: #fff;
  }

  .upload input {
    display: none;
  }

  .upload.disabled {
    opacity: 0.6;
  }

  .muted {
    color: var(--qb-muted);
  }

  .small {
    font-size: 0.84rem;
  }

  code {
    font-size: 0.88em;
  }

  .empty {
    margin-top: 1rem;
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

  .columns {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 18rem);
    gap: 1.25rem;
    align-items: start;
    margin-top: 1rem;
  }

  .main,
  .side {
    display: grid;
    gap: 1rem;
  }

  @media (width <= 900px) {
    .stats {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }

    .columns {
      grid-template-columns: minmax(0, 1fr);
    }
  }

  h3 {
    display: flex;
    gap: 0.45rem;
    align-items: center;
    margin: 0 0 0.6rem;
    font-size: 1rem;
  }

  h4 {
    margin: 0.8rem 0 0.3rem;
    font-size: 0.8rem;
    color: var(--qb-muted);
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }

  .title-row {
    display: flex;
    justify-content: space-between;
  }

  label.check {
    display: flex;
    gap: 0.35rem;
    align-items: center;
    font-size: 0.85rem;
  }

  ul {
    padding: 0;
    margin: 0;
    list-style: none;
  }

  .files li,
  .templates li {
    display: flex;
    flex-wrap: wrap;
    gap: 0.3rem 0.8rem;
    align-items: center;
    justify-content: space-between;
    padding: 0.55rem 0;
    border-top: 1px solid var(--border);
  }

  .files li:first-child,
  .templates li:first-child {
    border-top: 0;
  }

  .files a {
    display: inline-flex;
    gap: 0.3rem;
    align-items: center;
    font-weight: 600;
  }

  .templates li > div:first-child {
    display: flex;
    flex-direction: column;
    gap: 0.1rem;
  }

  .links {
    display: flex;
    gap: 0.75rem;
    font-size: 0.88rem;
  }

  .warn {
    background: light-dark(hsl(40deg 90% 95%), hsl(40deg 40% 16%));
  }

  .plain li {
    padding: 0.3rem 0;
  }

  .dates li {
    padding: 0.45rem 0;
    border-top: 1px solid var(--border);
  }

  .dates li:first-child {
    border-top: 0;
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

  .nowrap {
    white-space: nowrap;
  }

  .actions div {
    display: flex;
    flex-wrap: wrap;
    gap: 0.6rem;
    justify-content: flex-end;
  }

  button.link {
    padding: 0;
    color: var(--link-color);
    background: none;
  }

  .badge {
    padding: 0.05rem 0.45rem;
    margin-left: 0.3rem;
    font-size: 0.72rem;
    font-weight: 700;
    border-radius: 999px;
  }

  .b-expired {
    color: light-dark(hsl(0deg 70% 40%), hsl(0deg 80% 72%));
    background: light-dark(hsl(0deg 80% 95%), hsl(0deg 40% 20%));
  }

  .b-ended,
  .b-renews {
    color: var(--qb-muted);
    background: var(--background-darker);
  }

  tr.s-ended td {
    opacity: 0.65;
  }

  .note {
    color: light-dark(hsl(28deg 90% 32%), hsl(38deg 90% 62%));
  }

  .how ol {
    display: grid;
    gap: 0.4rem;
    padding-left: 1.2rem;
    margin: 0;
    font-size: 0.86rem;
    line-height: 1.45;
  }

  @media (width <= 600px) {
    th:nth-child(3),
    td:nth-child(3) {
      display: none;
    }
  }
</style>
