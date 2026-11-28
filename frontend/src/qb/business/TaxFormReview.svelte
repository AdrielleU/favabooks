<!--
  qb-fork: check a tax form before it's saved: what was read from the PDF
  (its text, or OCR for a scan) is only a suggestion. Also used to enter or
  edit a form by hand.
-->
<script lang="ts">
  import { notify, notify_err } from "../../notifications.ts";
  import type { QbTaxForm, QbTaxFormRead } from "../api.ts";
  import { legal_file_url, put_qb_tax_form } from "../api.ts";
  import Icon from "../Icon.svelte";
  import { FORM_BOXES, FORM_NOTES, FORM_TYPES } from "./taxforms.ts";

  interface Props {
    /** A fresh read of an uploaded file. */
    read?: QbTaxFormRead | null;
    /** A saved form being edited. */
    saved?: QbTaxForm | null;
    year: number;
    onsaved: () => void;
    oncancel: () => void;
  }

  let { read = null, saved = null, year, onsaved, oncancel }: Props = $props();

  // svelte-ignore state_referenced_locally
  const start = saved ?? read;
  const path = start?.path ?? "";
  const start_form = start?.form ?? "";
  let form = $state(start_form !== "" ? start_form : "W-2");
  let payer = $state(start?.payer ?? "");
  // svelte-ignore state_referenced_locally
  let tax_year = $state(saved?.tax_year ?? read?.tax_year ?? year);
  let fields: Record<string, string> = $state({ ...(start?.fields ?? {}) });
  let busy = $state(false);
  let boxes = $derived(FORM_BOXES[form] ?? []);
  // svelte-ignore state_referenced_locally
  const found = read ? Object.keys(read.fields).length : 0;

  async function save(event: SubmitEvent) {
    event.preventDefault();
    busy = true;
    try {
      const keep = new Set(boxes.map((b) => b.key));
      notify(
        await put_qb_tax_form({
          path,
          tax_year,
          form,
          payer,
          fields: Object.fromEntries(
            Object.entries(fields).filter(([k]) => keep.has(k)),
          ),
          ...(saved ? { entry_hash: saved.entry_hash } : {}),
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

<form class="review" onsubmit={save}>
  <div class="top">
    <h4>
      {saved ? "Edit form" : read ? "Check what was read" : "Enter a form"}
    </h4>
    {#if path}
      <a href={legal_file_url(path)} target="_blank" rel="noopener noreferrer">
        <Icon name="file-text" size={14} />{path}
      </a>
    {/if}
  </div>

  {#if read}
    <p class="note" class:warn={read.method === "none" || found === 0}>
      {#if read.method === "none"}
        No text in this file{read.ocr_available
          ? ""
          : " and OCR isn't installed (tesseract)"}: enter the boxes by hand.
      {:else if found === 0}
        Read the {read.method === "ocr" ? "scan with OCR" : "PDF's text"} but found
        no boxes: check the form type and enter them by hand.
      {:else}
        Read {found} box{found === 1 ? "" : "es"} from the {read.method ===
        "ocr"
          ? "scan with OCR (check every digit)"
          : "PDF's text"}. Compare each one with the form before saving.
      {/if}
    </p>
  {/if}

  <div class="grid">
    <label>
      Form
      <select bind:value={form}>
        {#each FORM_TYPES as type (type)}<option value={type}>
            {type}
          </option>{/each}
      </select>
    </label>
    <label>Employer / payer <input bind:value={payer} /></label>
    <label>
      Tax year <input
        type="number"
        min="2000"
        max="2100"
        bind:value={tax_year}
      />
    </label>
  </div>
  <p class="muted small">{FORM_NOTES[form]}</p>
  <div class="grid">
    {#each boxes as box (box.key)}
      <label>
        {box.label}
        <input
          inputmode="decimal"
          bind:value={fields[box.key]}
          placeholder="0.00"
          class:filled={read?.fields[box.key]}
        />
      </label>
    {/each}
  </div>

  {#if read?.text}
    <details>
      <summary>Text read from the file</summary>
      <pre>{read.text}</pre>
    </details>
  {/if}

  <div class="btns">
    <button type="submit" class="qb-primary" disabled={busy}>Save form</button>
    <button type="button" class="qb-secondary" onclick={oncancel}>
      Cancel
    </button>
  </div>
</form>

<style>
  .review {
    padding: 0.9rem;
    margin: 0.5rem 0 0.75rem;
    background: var(--background);
    border-left: 4px solid var(--qb-accent-strong);
    border-radius: 8px;
  }

  .top {
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem 1rem;
    align-items: baseline;
    justify-content: space-between;
  }

  h4 {
    margin: 0 0 0.4rem;
  }

  .top a {
    display: inline-flex;
    gap: 0.3rem;
    align-items: center;
    font-size: 0.84rem;
    overflow-wrap: anywhere;
  }

  .note {
    padding: 0.45rem 0.6rem;
    margin: 0.3rem 0 0.6rem;
    font-size: 0.86rem;
    background: var(--qb-accent-soft);
    border-radius: 6px;
  }

  .note.warn {
    background: light-dark(hsl(40deg 90% 92%), hsl(40deg 40% 18%));
  }

  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(100%, 14rem), 1fr));
    gap: 0.55rem 0.8rem;
  }

  label {
    display: flex;
    flex-direction: column;
    gap: 0.25rem;
    font-size: 0.82rem;
    font-weight: 600;
  }

  label input,
  label select {
    width: 100%;
    font-weight: 400;
  }

  input.filled {
    background: var(--qb-accent-soft);
  }

  .muted {
    color: var(--qb-muted);
  }

  .small {
    margin: 0.5rem 0;
    font-size: 0.82rem;
  }

  details {
    min-width: 0;
    margin: 0.6rem 0 0;
    border: 0;
  }

  details summary {
    padding: 0.2rem 0 0.2rem 1.4rem;
    font-size: 0.84rem;
    background: none;
  }

  details summary::before {
    left: 0.2rem;
  }

  pre {
    max-height: 16rem;
    padding: 0.6rem;
    overflow: auto;
    font-size: 0.78rem;
    white-space: pre-wrap;
    background: var(--qb-surface);
    border-radius: 6px;
  }

  .btns {
    display: flex;
    gap: 0.5rem;
    margin-top: 0.75rem;
  }
</style>
