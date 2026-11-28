<!--
  qb-fork: Business filings → Taxes. A rolling federal and state tax
  checklist built from the tax setup. Ticking an item writes a
  `custom "tax-done"` entry to the ledger, so the checklist is part of the
  books and the same on every device. "Track from today" hides everything
  due before the day you start.
-->
<script lang="ts">
  import { url_for } from "../../helpers.ts";
  import { notify, notify_err } from "../../notifications.ts";
  import { router } from "../../router.ts";
  import {
    delete_qb_task_done,
    put_qb_event,
    put_qb_task_done,
  } from "../api.ts";
  import { short_date } from "../format.ts";
  import Icon from "../Icon.svelte";
  import { ENTITY_STATUS, type Profile } from "./profile.ts";
  import {
    by_month,
    START_TASK,
    type TaskStatus,
    type TptFrequency,
    to_ics,
  } from "./taxes.ts";
  import type { StateKit } from "./types.ts";

  interface Props {
    kit: StateKit;
    details: Record<string, string>;
    profile: Profile;
    tax: { start: string; tasks: TaskStatus[] };
    has_start: boolean;
  }

  let { kit, details, profile = $bindable(), tax, has_start }: Props = $props();

  const today = new Date().toISOString().slice(0, 10);
  let busy = $state(false);

  let late = $derived(tax.tasks.filter((t) => !t.done && t.days < 0));
  let soon = $derived(
    tax.tasks.filter((t) => !t.done && t.days >= 0 && t.days <= 30),
  );
  let later = $derived(tax.tasks.filter((t) => !t.done && t.days > 30));
  let done = $derived(tax.tasks.filter((t) => t.done));
  let later_by_month = $derived(by_month(later));
  let status_text = $derived(ENTITY_STATUS[profile.tax.entity]);
  let status_saved = $derived(details["tax-status"] === status_text);

  const SCOPE = $derived({
    federal: "Federal",
    state: kit.name,
    books: "Books",
  });
  const TPT: [TptFrequency, string][] = [
    ["none", "No TPT license"],
    ["annual", "Annual (under $2,000 tax/yr)"],
    ["quarterly", "Quarterly ($2,000-$8,000)"],
    ["monthly", "Monthly (over $8,000)"],
  ];

  const month_label = (ym: string) =>
    new Date(`${ym}-01T00:00:00Z`).toLocaleDateString(undefined, {
      month: "long",
      year: "numeric",
      timeZone: "UTC",
    });
  const when = (days: number) =>
    days < 0
      ? `${String(-days)} day${days === -1 ? "" : "s"} late`
      : days === 0
        ? "today"
        : `in ${String(days)} day${days === 1 ? "" : "s"}`;

  async function run(action: () => Promise<string>) {
    busy = true;
    try {
      notify(await action());
      router.reload();
    } catch (error) {
      notify_err(error);
    } finally {
      busy = false;
    }
  }

  const mark = async (task: TaskStatus) =>
    run(async () => put_qb_task_done({ task: task.id, date: today, note: "" }));
  const undo = async (task: TaskStatus) =>
    run(async () => delete_qb_task_done(task.done?.entry_hash ?? ""));
  const start_today = async () =>
    run(async () =>
      put_qb_task_done({
        task: START_TASK,
        date: today,
        note: "Tax checklist tracked from this date",
      }),
    );
  const save_status = async () =>
    run(async () =>
      put_qb_event({
        date: today,
        type: "tax-status",
        description: status_text,
      }),
    );

  function download_calendar() {
    const upcoming = tax.tasks.filter((t) => !t.done && t.days >= 0);
    const blob = new Blob([to_ics(upcoming, profile.company, new Date())], {
      type: "text/calendar;charset=utf-8",
    });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${profile.company || "business"} tax dates.ics`;
    a.click();
    URL.revokeObjectURL(a.href);
  }
</script>

{#snippet row(t: TaskStatus)}
  <li class="task" class:done={t.done} class:late={!t.done && t.days < 0}>
    <input
      type="checkbox"
      checked={t.done !== null}
      disabled={busy || (t.done !== null && t.done.entry_hash === "")}
      title={t.done?.entry_hash === ""
        ? "Done by a recorded payment (see Owed & paid)"
        : undefined}
      aria-label={t.done
        ? `Mark not done: ${t.title}`
        : `Mark done: ${t.title}`}
      onchange={async () => (t.done ? undo(t) : mark(t))}
    />
    <div class="date">
      <strong>{short_date(new Date(`${t.due}T00:00:00Z`))}</strong>
      {#if !t.done}<span>{when(t.days)}</span>{/if}
    </div>
    <div class="what">
      <div class="title">
        <span class="scope scope-{t.scope}">{SCOPE[t.scope]}</span>
        {t.title}
      </div>
      {#if t.done}
        <p class="muted small">
          Done {short_date(t.done.date)}{t.done.note ? ` · ${t.done.note}` : ""}
        </p>
      {:else}
        <p class="muted small">{t.body}</p>
        {#if t.link}
          <a
            class="small"
            href={t.link.href}
            target="_blank"
            rel="noopener noreferrer"
          >
            {t.link.label}
            <Icon name="external-link" size={12} />
          </a>
        {/if}
      {/if}
    </div>
  </li>
{/snippet}

<div class="head">
  <div>
    <h2>Tax checklist</h2>
    <p class="muted">
      Federal and {kit.name} dates for your setup, from
      {short_date(new Date(`${tax.start}T00:00:00Z`))} through the next year. Ticking
      an item saves it in your books.
    </p>
  </div>
  <div class="btns">
    {#if !has_start}
      <button
        type="button"
        class="qb-primary"
        disabled={busy}
        onclick={start_today}
        title="Hide everything due before today"
      >
        Track from today
      </button>
    {/if}
    <button type="button" class="qb-secondary" onclick={download_calendar}>
      <Icon name="calendar" size={15} /> Add to my calendar
    </button>
  </div>
</div>

<div class="stats">
  <div class="stat" class:alert={late.length > 0}>
    <strong>{late.length}</strong><span>late</span>
  </div>
  <div class="stat">
    <strong>{soon.length}</strong><span>due in 30 days</span>
  </div>
  <div class="stat"><strong>{later.length}</strong><span>later</span></div>
  <div class="stat"><strong>{done.length}</strong><span>done</span></div>
</div>

<div class="layout">
  <div class="lists">
    {#if late.length}
      <section class="qb-card">
        <h3 class="alert-text">
          <Icon name="triangle-alert" size={16} /> Late
        </h3>
        <p class="muted small">
          File as soon as you can: penalties and interest grow monthly. Already
          handled? Tick it, or use "Track from today" when you start.
        </p>
        <ul>
          <!-- eslint-disable-next-line @typescript-eslint/no-confusing-void-expression -- local snippets are typed as void functions by svelte-eslint-parser -->
          {#each late as t (t.id)}{@render row(t)}{/each}
        </ul>
      </section>
    {/if}

    <section class="qb-card">
      <h3><Icon name="bell" size={16} /> Next 30 days</h3>
      {#if soon.length}
        <ul>
          <!-- eslint-disable-next-line @typescript-eslint/no-confusing-void-expression -- local snippet, see above -->
          {#each soon as t (t.id)}{@render row(t)}{/each}
        </ul>
      {:else}
        <p class="muted">Nothing due. Next up is below.</p>
      {/if}
    </section>

    {#each later_by_month as [ym, tasks] (ym)}
      <section class="qb-card">
        <h3>{month_label(ym)}</h3>
        <ul>
          <!-- eslint-disable-next-line @typescript-eslint/no-confusing-void-expression -- local snippet, see above -->
          {#each tasks as t (t.id)}{@render row(t)}{/each}
        </ul>
      </section>
    {/each}

    {#if done.length}
      <details class="qb-card done-list">
        <summary>Done ({done.length})</summary>
        <ul>
          <!-- eslint-disable-next-line @typescript-eslint/no-confusing-void-expression -- local snippet, see above -->
          {#each done as t (t.id)}{@render row(t)}{/each}
        </ul>
      </details>
    {/if}
  </div>

  <section class="qb-card setup">
    <h3>Your tax setup</h3>
    <p class="muted small">Changes the checklist straight away.</p>

    <label>
      How the LLC is taxed
      <select bind:value={profile.tax.entity}>
        <option value="single">One owner (Schedule C)</option>
        <option value="partnership">Partnership (Form 1065)</option>
        <option value="s-corp">S corporation (Form 1120-S)</option>
      </select>
    </label>
    {#if !status_saved}
      <button type="button" class="link" disabled={busy} onclick={save_status}>
        Save as the books' tax status
      </button>
    {/if}

    <label class="check">
      <input type="checkbox" bind:checked={profile.tax.federal_estimates} />
      I pay federal estimated tax
    </label>
    <label class="check">
      <input type="checkbox" bind:checked={profile.tax.state_estimates} />
      I pay {kit.name} estimated tax
    </label>
    <label class="check">
      <input type="checkbox" bind:checked={profile.tax.contractors} />
      I pay contractors (1099-NEC)
    </label>
    <label class="check">
      <input type="checkbox" bind:checked={profile.tax.employees} />
      I have employees (payroll)
    </label>
    <label>
      {kit.name} TPT (sales tax) filing
      <select bind:value={profile.tax.tpt}>
        {#each TPT as [value, text] (value)}
          <option {value}>{text}</option>
        {/each}
      </select>
    </label>

    <ul class="notes">
      {#each kit.tax_notes as note (note)}<li>{note}</li>{/each}
      <li>
        Dates on a weekend move to Monday; check holidays. Use
        <a href={$url_for("qb_exports/")}>Export for CPA</a> at year end.
      </li>
    </ul>
  </section>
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

  .btns button {
    display: inline-flex;
    gap: 0.35rem;
    align-items: center;
  }

  .muted {
    color: var(--qb-muted);
  }

  .small {
    font-size: 0.85rem;
  }

  .stats {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 0.75rem;
    margin: 1rem 0 1.25rem;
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
    border-color: var(--error, hsl(0deg 70% 50%));
  }

  .stat.alert strong,
  .alert-text {
    color: light-dark(hsl(0deg 70% 42%), hsl(0deg 80% 70%));
  }

  .layout {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 19rem);
    gap: 1.25rem;
    align-items: start;
  }

  @media (width <= 900px) {
    .stats {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }

    .layout {
      grid-template-columns: minmax(0, 1fr);
    }

    .setup {
      order: -1;
    }
  }

  .lists {
    display: grid;
    gap: 1rem;
  }

  h3 {
    display: flex;
    gap: 0.45rem;
    align-items: center;
    margin: 0 0 0.5rem;
    font-size: 1rem;
  }

  ul {
    padding: 0;
    margin: 0;
    list-style: none;
  }

  li.task {
    display: grid;
    grid-template-columns: auto 7.5rem minmax(0, 1fr);
    gap: 0.75rem;
    align-items: start;
    padding: 0.7rem 0;
    border-top: 1px solid var(--border);
  }

  li.task:first-child {
    border-top: 0;
  }

  li.task input {
    width: 1.15rem;
    height: 1.15rem;
    margin-top: 0.15rem;
    accent-color: var(--qb-accent-strong);
  }

  .date {
    display: flex;
    flex-direction: column;
    font-size: 0.88rem;
  }

  .date span {
    font-size: 0.8rem;
    color: var(--qb-muted);
  }

  li.task.late .date span {
    font-weight: 600;
    color: light-dark(hsl(0deg 70% 42%), hsl(0deg 80% 70%));
  }

  .title {
    font-weight: 600;
  }

  .what p {
    margin: 0.2rem 0 0.25rem;
    line-height: 1.45;
  }

  li.task.done .title {
    color: var(--qb-muted);
    text-decoration: line-through;
  }

  .scope {
    display: inline-block;
    padding: 0.05rem 0.45rem;
    margin-right: 0.3rem;
    font-size: 0.72rem;
    font-weight: 700;
    vertical-align: 0.1em;
    border-radius: 999px;
  }

  .scope-federal {
    color: light-dark(hsl(215deg 60% 35%), hsl(215deg 80% 75%));
    background: light-dark(hsl(215deg 70% 94%), hsl(215deg 40% 20%));
  }

  .scope-state {
    color: light-dark(hsl(20deg 70% 35%), hsl(25deg 85% 70%));
    background: light-dark(hsl(25deg 80% 93%), hsl(20deg 40% 20%));
  }

  .scope-books {
    color: var(--qb-accent);
    background: var(--qb-accent-soft);
  }

  .done-list {
    min-width: 0;
    margin: 0;
  }

  .done-list summary {
    padding: 0.25rem 0 0.25rem 1.6rem;
    font-weight: 600;
    background: none;
  }

  .done-list summary::before {
    left: 0.3rem;
  }

  .setup h3 {
    margin: 0;
  }

  label {
    display: flex;
    flex-direction: column;
    gap: 0.25rem;
    margin: 0.7rem 0;
    font-size: 0.86rem;
    font-weight: 600;
  }

  label.check {
    flex-direction: row;
    gap: 0.5rem;
    align-items: center;
    font-weight: 400;
  }

  label select {
    width: 100%;
  }

  button.link {
    padding: 0;
    font-size: 0.85rem;
    color: var(--link-color);
    background: none;
  }

  .notes {
    display: grid;
    gap: 0.5rem;
    padding-top: 0.75rem;
    margin-top: 0.75rem;
    font-size: 0.82rem;
    color: var(--qb-muted);
    border-top: 1px solid var(--border);
  }

  @media (width <= 600px) {
    li.task {
      grid-template-columns: auto minmax(0, 1fr);
    }

    .what {
      grid-column: 2;
    }
  }
</style>
