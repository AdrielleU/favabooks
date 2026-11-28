<!--
  qb-fork: Business filings → Templates. One business profile fills every
  document for the state; pick a document to preview, print (or save as
  PDF), download or copy. The profile is a draft in this browser; "Save to
  Business details" writes the lasting facts to the ledger as events.
-->
<script lang="ts">
  import { notify, notify_err } from "../../notifications.ts";
  import { router } from "../../router.ts";
  import { put_qb_event } from "../api.ts";
  import Icon from "../Icon.svelte";
  import {
    EVENT_FIELDS,
    empty_member,
    missing,
    ownership_total,
    type Profile,
  } from "./profile.ts";
  import { file_name } from "./text.ts";
  import type { StateKit, TemplateUse } from "./types.ts";

  interface Props {
    kit: StateKit;
    details: Record<string, string>;
    profile: Profile;
    doc: string;
    onpick: (id: string) => void;
  }

  let {
    kit,
    details,
    profile = $bindable(),
    doc = $bindable(),
    onpick,
  }: Props = $props();

  const today = new Date().toISOString().slice(0, 10);
  const USE: Record<TemplateUse, string> = {
    file: "File with the state",
    keep: "Keep in your records",
    bank: "Give to your bank",
    irs: "For the IRS",
  };

  let template = $derived(
    kit.templates.find((t) => t.id === doc) ?? kit.templates[0],
  );
  let text = $derived(template ? template.render(profile, today) : "");
  let gaps = $derived(missing(profile));
  let total = $derived(ownership_total(profile));
  let busy = $state(false);

  /** Profile facts that differ from Business details, as events to add. */
  let changes = $derived(
    Object.entries(EVENT_FIELDS)
      .map(([type, field]) => {
        const value =
          field === "agent_name" && profile.agent_address
            ? `${profile.agent_name}, ${profile.agent_address}`
            : profile[field];
        return { type, value: value.trim() };
      })
      .filter(
        ({ type, value }) => value !== "" && value !== (details[type] ?? ""),
      ),
  );

  async function save_details() {
    busy = true;
    try {
      for (const { type, value } of changes) {
        const date =
          type === "formation-date" && /^\d{4}-\d{2}-\d{2}$/.test(value)
            ? value
            : today;
        await put_qb_event({ date, type, description: value });
      }
      notify(
        `Saved ${String(changes.length)} detail${changes.length === 1 ? "" : "s"}.`,
      );
      router.reload();
    } catch (error) {
      notify_err(error);
    } finally {
      busy = false;
    }
  }

  function print() {
    window.print();
  }

  function download() {
    if (!template) {
      return;
    }
    const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = file_name(profile.company, template.title);
    a.click();
    URL.revokeObjectURL(a.href);
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      notify("Copied.");
    } catch (error) {
      notify_err(error);
    }
  }

  function use_agent() {
    profile.agent_name = kit.agent.name;
    profile.agent_address = kit.agent.address;
  }
</script>

<div class="layout">
  <form
    class="qb-card profile no-print"
    onsubmit={(e) => {
      e.preventDefault();
    }}
  >
    <h3>Business profile</h3>
    <p class="muted small">
      Fills every template. Kept as a draft in this browser.
    </p>

    <label>
      Company name
      <input bind:value={profile.company} placeholder="Example Studio LLC" />
    </label>
    <label>
      Business address
      <input
        bind:value={profile.principal_address}
        placeholder="Street, city, AZ ZIP"
      />
    </label>
    <label>
      County
      <select bind:value={profile.county}>
        <option value="">Choose…</option>
        {#each kit.counties as c (c)}<option>{c}</option>{/each}
      </select>
    </label>
    <label>
      What the business does
      <input bind:value={profile.purpose} />
    </label>

    <fieldset>
      <legend>Who runs it</legend>
      <label class="inline">
        <input type="radio" bind:group={profile.management} value="member" />
        The members (member-managed)
      </label>
      <label class="inline">
        <input type="radio" bind:group={profile.management} value="manager" />
        Named managers (manager-managed)
      </label>
      {#if profile.management === "manager"}
        <label>
          Managers, one per line
          <textarea rows="2" bind:value={profile.managers}></textarea>
        </label>
      {/if}
    </fieldset>

    <fieldset>
      <legend>Members (owners)</legend>
      {#each profile.members as m, i (i)}
        <div class="member">
          <input bind:value={m.name} placeholder="Name" aria-label="Name" />
          <input
            bind:value={m.percent}
            placeholder="%"
            aria-label="Ownership percent"
            class="pct"
          />
          <input
            bind:value={m.address}
            placeholder="Address"
            aria-label="Address"
            class="wide"
          />
          <input
            bind:value={m.contribution}
            placeholder="Contribution, e.g. $1,000 cash"
            aria-label="Initial contribution"
            class="wide"
          />
          {#if profile.members.length > 1}
            <button
              type="button"
              class="remove"
              title="Remove member"
              onclick={() => {
                profile.members.splice(i, 1);
              }}
            >
              <Icon name="x" size={14} label="Remove" />
            </button>
          {/if}
        </div>
      {/each}
      <button
        type="button"
        class="link"
        onclick={() => profile.members.push(empty_member())}
      >
        <Icon name="plus" size={14} /> Add member
      </button>
      {#if total > 0 && Math.abs(total - 100) > 0.001}
        <p class="warn">Ownership adds up to {total}%, not 100%.</p>
      {/if}
    </fieldset>

    <fieldset>
      <legend>
        {kit.agent_term[0]?.toUpperCase()}{kit.agent_term.slice(1)}
      </legend>
      <label>
        Name
        <input bind:value={profile.agent_name} />
      </label>
      <label>
        Arizona street address
        <input bind:value={profile.agent_address} />
      </label>
      <button type="button" class="link" onclick={use_agent}>
        Use {kit.agent.name}
      </button>
      <label>
        Old agent (when switching)
        <input bind:value={profile.old_agent} placeholder="ZenBusiness Inc." />
      </label>
    </fieldset>

    <fieldset>
      <legend>After approval</legend>
      <label>
        Date the state approved it
        <input type="date" bind:value={profile.formed_on} />
      </label>
      <label>
        EIN
        <input bind:value={profile.ein} placeholder="12-3456789" />
      </label>
      <label>
        Bank
        <input bind:value={profile.bank} />
      </label>
      <label>
        Organizer (signs the Articles)
        <input bind:value={profile.organizer} placeholder="First member" />
      </label>
      <label>
        Fiscal year ends
        <input bind:value={profile.fiscal_year_end} />
      </label>
    </fieldset>

    <button
      type="button"
      class="qb-secondary"
      disabled={busy || changes.length === 0}
      onclick={save_details}
      title={changes.map((c) => c.type).join(", ")}
    >
      Save to Business details{changes.length
        ? ` (${String(changes.length)})`
        : ""}
    </button>
  </form>

  <div class="docs">
    <ul class="picker no-print">
      {#each kit.templates as t (t.id)}
        <li>
          <button
            type="button"
            class:active={t.id === template?.id}
            onclick={() => {
              doc = t.id;
              onpick(t.id);
            }}
          >
            <strong>{t.title}</strong>
            <span class="use use-{t.use}">
              {USE[t.use]}{t.form !== undefined && t.form !== ""
                ? ` · ${t.form}`
                : ""}
            </span>
          </button>
        </li>
      {/each}
    </ul>

    {#if template}
      <div class="toolbar no-print">
        <p>{template.summary}</p>
        <div class="btns">
          <button type="button" class="qb-primary" onclick={print}>
            <Icon name="printer" size={15} /> Print or save PDF
          </button>
          <button type="button" class="qb-secondary" onclick={download}>
            <Icon name="download" size={15} /> Download
          </button>
          <button type="button" class="qb-secondary" onclick={copy}>
            <Icon name="copy" size={15} /> Copy
          </button>
          {#if template.link}
            <a
              href={template.link.href}
              target="_blank"
              rel="noopener noreferrer"
            >
              {template.link.label}
              <Icon name="external-link" size={13} />
            </a>
          {/if}
        </div>
        {#if gaps.length}
          <p class="warn">
            Blanks show as [brackets] until you fill in: {gaps.join(", ")}.
          </p>
        {/if}
      </div>
      <pre class="paper">{text}</pre>
    {/if}
  </div>
</div>

<style>
  .layout {
    display: grid;
    grid-template-columns: minmax(0, 22rem) minmax(0, 1fr);
    gap: 1.25rem;
    align-items: start;
  }

  @media (width <= 900px) {
    .layout {
      grid-template-columns: minmax(0, 1fr);
    }
  }

  .profile h3 {
    margin: 0;
  }

  .muted {
    color: var(--qb-muted);
  }

  .small {
    font-size: 0.85rem;
  }

  label {
    display: flex;
    flex-direction: column;
    gap: 0.25rem;
    margin: 0.6rem 0;
    font-size: 0.86rem;
    font-weight: 600;
  }

  label input,
  label select,
  label textarea {
    width: 100%;
    font-weight: 400;
  }

  .member input {
    width: 100%;
  }

  label.inline input {
    width: auto;
  }

  label.inline {
    flex-direction: row;
    gap: 0.5rem;
    align-items: center;
    margin: 0.35rem 0;
    font-weight: 400;
  }

  fieldset {
    padding: 0.5rem 0 0;
    margin: 0.75rem 0;
    border: 0;
    border-top: 1px solid var(--border);
  }

  legend {
    padding-right: 0.5rem;
    font-size: 0.8rem;
    font-weight: 700;
    color: var(--qb-muted);
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }

  .member {
    position: relative;
    display: grid;
    grid-template-columns: 1fr 4rem;
    gap: 0.35rem;
    padding: 0.5rem;
    margin: 0.5rem 0;
    background: var(--background);
    border-radius: 8px;
  }

  .member .wide {
    grid-column: 1 / -1;
  }

  .remove {
    position: absolute;
    top: -0.5rem;
    right: -0.5rem;
    display: grid;
    place-items: center;
    width: 22px;
    height: 22px;
    padding: 0;
    color: var(--text-color);
    background: var(--qb-surface);
    border: 1px solid var(--border-darker);
    border-radius: 50%;
  }

  button.link {
    display: inline-flex;
    gap: 0.25rem;
    align-items: center;
    padding: 0;
    color: var(--link-color);
    background: none;
  }

  .warn {
    margin: 0.5rem 0 0;
    font-size: 0.85rem;
    color: light-dark(hsl(28deg 90% 32%), hsl(38deg 90% 62%));
  }

  .picker {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(100%, 13rem), 1fr));
    gap: 0.5rem;
    padding: 0;
    margin: 0 0 1rem;
    list-style: none;
  }

  .picker button {
    display: flex;
    flex-direction: column;
    gap: 0.2rem;
    align-items: flex-start;
    width: 100%;
    height: 100%;
    padding: 0.65rem 0.8rem;
    color: var(--text-color);
    text-align: left;
    background: var(--qb-surface);
    border: 1px solid var(--border);
    border-radius: 8px;
  }

  .picker button.active {
    border-color: var(--qb-accent);
    box-shadow: 0 0 0 1px var(--qb-accent);
  }

  .use {
    font-size: 0.76rem;
    font-weight: 600;
    color: var(--qb-muted);
  }

  .use-file {
    color: var(--qb-accent);
  }

  .toolbar p {
    margin: 0 0 0.6rem;
  }

  .btns {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    align-items: center;
    margin-bottom: 0.75rem;
  }

  .btns button,
  .btns a {
    display: inline-flex;
    gap: 0.35rem;
    align-items: center;
  }

  .paper {
    padding: 2.5rem 3rem;
    margin: 0;
    font-family: Georgia, "Times New Roman", serif;
    font-size: 0.95rem;
    line-height: 1.55;
    color: #111;
    overflow-wrap: anywhere;
    white-space: pre-wrap;
    background: #fff;
    border: 1px solid var(--border);
    border-radius: 4px;
    box-shadow: var(--qb-shadow);
  }

  @media (width <= 767px) {
    .paper {
      padding: 1.25rem;
    }
  }

  @media print {
    .layout {
      display: block;
    }

    .paper {
      padding: 0;
      border: 0;
      box-shadow: none;
    }
  }
</style>
