<!--
  qb-fork: Business filings → Owed & paid. Estimates federal and Arizona
  income tax from the books (the TaxAssistUS engine, ./tax_engine.ts) plus
  the personal inputs the books don't hold, and sets it against what's been
  paid: payments recorded here (with the confirmation filed as a document)
  or bank-imported IRS / ADOR transactions booked with one click.
-->
<script lang="ts">
  import { put_add_document } from "../../api/index.ts";
  import { url_for } from "../../helpers.ts";
  import { notify, notify_err } from "../../notifications.ts";
  import { router } from "../../router.ts";
  import { documents } from "../../stores/options.ts";
  import type { QbTaxes, QbTaxForm, QbTaxFormRead } from "../api.ts";
  import {
    delete_qb_tax_form,
    get_qb_tax_form_read,
    get_qb_taxes,
    legal_file_url,
    put_qb_contract_upload,
    put_qb_tax_classify,
    put_qb_tax_dismiss,
    put_qb_tax_inputs,
    put_qb_tax_payment,
  } from "../api.ts";
  import { money, short_date } from "../format.ts";
  import Icon from "../Icon.svelte";
  import CandidateRow from "./CandidateRow.svelte";
  import {
    estimate,
    INPUT_FIELDS,
    KIND_LABELS,
    payments_for,
    projection_factor,
    quarter_plan,
  } from "./owed.ts";
  import type { Profile } from "./profile.ts";
  import TaxFormReview from "./TaxFormReview.svelte";
  import { STATUS_LABELS } from "./tax_engine.ts";
  import { ESTIMATE_KEYS, form_totals, headline } from "./taxforms.ts";
  import type { StateKit } from "./types.ts";

  interface Props {
    kit: StateKit;
    taxes: QbTaxes;
    profile: Profile;
  }

  let { kit, taxes, profile }: Props = $props();

  const PERSONAL = "Equity:Owner:Contributions";
  const TAX_ACCOUNT: Record<string, string> = {
    federal: "Equity:Owner:Draws:Taxes:Federal",
    AZ: "Equity:Owner:Draws:Taxes:Arizona",
  };
  const WHO: Record<string, string> = { federal: "IRS", AZ: "Arizona" };
  const today_iso = new Date().toISOString().slice(0, 10);

  // svelte-ignore state_referenced_locally
  let year = $state(taxes.year);
  let other = $state<QbTaxes | null>(null);
  let data = $derived(
    year === taxes.year ? taxes : other?.year === year ? other : taxes,
  );
  let project = $state(true);
  let busy = $state(false);

  $effect(() => {
    if (year !== taxes.year && other?.year !== year) {
      void load(year);
    }
  });

  async function load(y: number) {
    try {
      other = await get_qb_taxes(y);
    } catch (error) {
      notify_err(error);
    }
  }

  let in_progress = $derived(data.year === data.today.getUTCFullYear());
  let factor = $derived(
    in_progress && project ? projection_factor(data.year, data.today) : 1,
  );
  let est = $derived(
    estimate(
      data.year,
      data.books,
      data.prior_books,
      data.inputs,
      data.prior_inputs,
      data.payments,
      factor,
      data.forms,
    ),
  );
  let r = $derived(est.result);
  let year_forms = $derived(data.forms.filter((f) => f.tax_year === data.year));
  let totals = $derived(form_totals(data.forms, data.year));
  /** What clients reported paying the business (already in the books). */
  let reported = $derived((totals.nec_income ?? 0) + (totals.k_gross ?? 0));
  let fed_paid = $derived(payments_for(data.payments, data.year, "federal"));
  let az_paid = $derived(payments_for(data.payments, data.year, "AZ"));
  let fed_plan = $derived(
    quarter_plan(
      data.year,
      r.fedTotal,
      est.prior_fed,
      est.prior_high_income,
      to_withheld(data.inputs.fed_withheld),
      fed_paid,
    ),
  );
  let az_plan = $derived(
    quarter_plan(
      data.year,
      r.state.tax,
      est.prior_state,
      false,
      to_withheld(data.inputs.state_withheld),
      az_paid,
    ),
  );
  let year_payments = $derived(
    data.payments
      .filter((p) => p.tax_year === data.year)
      .toSorted((a, b) => b.date.getTime() - a.date.getTime()),
  );
  let left = $derived(r.fedBalance + r.state.balance);

  function to_withheld(value: string | undefined): number {
    const n = Number.parseFloat((value ?? "").replace(/[$,\s]/g, ""));
    return Number.isFinite(n) ? n : 0;
  }

  // --- Personal inputs -----------------------------------------------------

  // svelte-ignore state_referenced_locally
  let inputs: Record<string, string> = $state({ ...taxes.inputs });
  let inputs_year = $state(0);
  $effect(() => {
    if (inputs_year !== data.year) {
      inputs = { ...data.inputs };
      inputs_year = data.year;
    }
  });
  let inputs_changed = $derived(
    JSON.stringify(clean(inputs)) !== JSON.stringify(clean(data.inputs)),
  );

  function clean(values: Record<string, string>): Record<string, string> {
    return Object.fromEntries(
      Object.entries(values)
        .map(([k, v]): [string, string] => [k, v.trim()])
        .filter(([, v]) => v !== "")
        .sort((x, y) => (x[0] < y[0] ? -1 : 1)),
    );
  }

  async function reload_all() {
    if (year !== taxes.year) {
      await load(year);
    }
    router.reload();
  }

  async function run(action: () => Promise<string>) {
    busy = true;
    try {
      notify(await action());
      await reload_all();
    } catch (error) {
      notify_err(error);
    } finally {
      busy = false;
    }
  }

  const save_inputs = async () =>
    run(async () => put_qb_tax_inputs(data.year, clean(inputs)));

  // --- Tax forms ------------------------------------------------------------

  let reviewing: {
    read: QbTaxFormRead | null;
    saved: QbTaxForm | null;
  } | null = $state(null);
  let form_input: HTMLInputElement | undefined = $state();
  let reading = $state(false);

  async function add_form(files: FileList | null) {
    const file = files?.[0];
    if (!file) {
      return;
    }
    reading = true;
    try {
      const path = await put_qb_contract_upload(file, "tax-forms", data.year);
      reviewing = { read: await get_qb_tax_form_read(path), saved: null };
    } catch (error) {
      notify_err(error);
    } finally {
      reading = false;
      if (form_input) {
        form_input.value = "";
      }
    }
  }

  async function form_saved() {
    reviewing = null;
    await reload_all();
  }

  const remove_form = async (f: QbTaxForm) =>
    run(async () => delete_qb_tax_form(f.entry_hash));

  // --- Record a payment ------------------------------------------------------

  let form_open = $state(false);
  let pay = $state({
    date: today_iso,
    jurisdiction: "federal",
    kind: "est-q1",
    tax_year: new Date().getUTCFullYear(),
    amount: "",
    paid_from: "",
    confirmation: "",
  });
  let files: FileList | undefined = $state();

  function start_payment(jurisdiction: string, kind: string, amount = 0) {
    pay = {
      ...pay,
      date: today_iso,
      jurisdiction,
      kind,
      tax_year: data.year,
      amount: amount > 0 ? amount.toFixed(2) : "",
      paid_from: pay.paid_from || (data.pay_from[0] ?? PERSONAL),
    };
    form_open = true;
    queueMicrotask(() =>
      document.getElementById("tax-pay-form")?.scrollIntoView({
        behavior: "smooth",
        block: "center",
      }),
    );
  }

  async function record(event: SubmitEvent) {
    event.preventDefault();
    busy = true;
    try {
      const { entry_hash } = await put_qb_tax_payment(pay);
      const file = files?.[0];
      const folder = $documents[0];
      if (file !== undefined && folder !== undefined) {
        const form = new FormData();
        form.set("account", TAX_ACCOUNT[pay.jurisdiction] ?? "");
        form.set("hash", entry_hash);
        form.set("folder", folder);
        const name = /^\d{4}-\d{2}-\d{2}/.test(file.name)
          ? file.name
          : `${pay.date} ${file.name}`;
        form.set("file", file, name);
        await put_add_document(form);
      }
      notify(
        `Recorded ${money(Number(pay.amount.replace(/[$,]/g, "")), "USD")} to the ${WHO[pay.jurisdiction] ?? ""}.`,
      );
      form_open = false;
      pay.amount = "";
      pay.confirmation = "";
      files = undefined;
      await reload_all();
    } catch (error) {
      notify_err(error);
    } finally {
      busy = false;
    }
  }

  // --- Bank imports ----------------------------------------------------------

  /** The quarter to pay now: the next one due, or the last one. */
  const current_quarter = (plan: { rows: { due: string }[] }) => {
    const next = plan.rows.findIndex((row) => row.due >= today_iso);
    return next < 0 ? plan.rows.length - 1 : next;
  };

  const pay_from_label = (account: string) =>
    account === PERSONAL ? "My personal money" : account;
  const status_of = (row: { short: number; due: string; target: number }) =>
    row.target === 0
      ? "none"
      : row.short <= 0.5
        ? "paid"
        : row.due < today_iso
          ? "late"
          : "due";
</script>

{#snippet plan_table(
  title: string,
  jurisdiction: string,
  plan: ReturnType<typeof quarter_plan>,
  prior: number | null,
)}
  <h4>{title}</h4>
  <p class="muted small">
    {#if plan.full === 0}
      Nothing to pay ahead: withholding covers the estimated tax for {data.year}.
    {:else}
      To avoid a bill, pay {money(plan.full, "USD")} over the four dates (the estimate
      less withholding).
      {#if plan.from_estimates === 0}
        No penalty either way: {plan.basis === "prior"
          ? `last year's tax was ${money(prior ?? 0, "USD")}`
          : "withholding covers 90% of this year's tax"}.
      {:else if plan.basis === "prior"}
        The penalty-safe minimum is {jurisdiction === "federal" &&
        est.prior_high_income
          ? "110%"
          : "100%"} of last year's {money(prior ?? 0, "USD")} ({est.prior_source ===
        "return"
          ? "from your return"
          : "worked out from last year's books and inputs"}).
      {:else}
        The penalty-safe minimum is 90% of this year's tax{prior === null
          ? " (add last year's tax for a possibly lower one)"
          : ""}.
      {/if}
    {/if}
  </p>
  <table>
    <thead>
      <tr>
        <th>Quarter</th><th>Due</th><th class="num">Paid by then</th><th
          class="num"
        >
          To keep pace
        </th><th class="num min">Penalty-safe</th><th></th>
      </tr>
    </thead>
    <tbody>
      {#each plan.rows as row, i (row.quarter)}
        {@const s = status_of(row)}
        {@const current = i === current_quarter(plan)}
        <tr class="q-{s}">
          <td>Q{row.quarter}</td>
          <td>{short_date(new Date(`${row.due}T00:00:00Z`))}</td>
          <td class="num">{money(row.paid, "USD")}</td>
          <td class="num">{money(row.target, "USD")}</td>
          <td class="num min muted">{money(row.minimum, "USD")}</td>
          <td class="act">
            {#if s === "paid"}
              <span class="ok">
                <Icon name="circle-check" size={14} /> Covered
              </span>
            {:else if s === "none"}
              <span class="muted">—</span>
            {:else if current}
              <button
                type="button"
                class="link"
                onclick={() => {
                  start_payment(
                    jurisdiction,
                    `est-q${String(row.quarter)}`,
                    row.short,
                  );
                }}
              >
                {s === "late" ? "Catch up:" : "Pay"}
                {money(row.short, "USD")}
              </button>
            {:else if s === "late"}
              <span class="short">Short {money(row.short, "USD")}</span>
            {:else}
              <span class="muted">Later</span>
            {/if}
          </td>
        </tr>
      {/each}
    </tbody>
  </table>
{/snippet}

<div class="head">
  <div>
    <h2>Owed & paid</h2>
    <p class="muted">
      Income tax for {data.year} from your books, set against what you've paid. A
      planning estimate: your tax software or CPA has the final word.
    </p>
  </div>
  <div class="controls">
    <label>
      Tax year
      <select bind:value={year}>
        {#each data.years as y (y)}<option value={y}>{y}</option>{/each}
      </select>
    </label>
    {#if in_progress}
      <label class="toggle">
        <input type="checkbox" bind:checked={project} />
        Project to the full year
      </label>
    {/if}
  </div>
</div>

<div class="kpis">
  <div class="kpi">
    <span>Federal tax{in_progress && project ? " (projected)" : ""}</span>
    <strong>{money(r.fedTotal, "USD")}</strong>
    <small>incl. {money(r.seTax, "USD")} self-employment tax</small>
  </div>
  <div class="kpi">
    <span>{kit.name} tax</span>
    <strong>{money(r.state.tax, "USD")}</strong>
    <small>2.5% flat</small>
  </div>
  <div class="kpi">
    <span>Paid so far</span>
    <strong>{money(r.fedPayments + r.state.payments, "USD")}</strong>
    <small>payments and withholding</small>
  </div>
  <div class="kpi" class:owe={left > 0.5} class:refund={left < -0.5}>
    <span>{left >= 0 ? "Left to pay" : "Refund"}</span>
    <strong>{money(Math.abs(left), "USD")}</strong>
    <small>
      federal {money(r.fedBalance, "USD")} · {kit.name}
      {money(r.state.balance, "USD")}
    </small>
  </div>
</div>

{#if data.books.uncategorized > 0 || data.books.to_review > 0 || profile.tax.entity !== "single" || r.warnings.length}
  <div class="alerts">
    {#if data.books.uncategorized > 0 || data.books.to_review > 0}
      <p>
        <Icon name="triangle-alert" size={15} />
        The books aren't finished for {data.year}:
        {#if data.books.uncategorized > 0}{money(
            data.books.uncategorized,
            data.currency,
          )}
          is still uncategorized{/if}{#if data.books.uncategorized > 0 && data.books.to_review > 0}
          and{/if}
        {#if data.books.to_review > 0}{data.books.to_review} transactions need review{/if}.
        <a href={$url_for("qb_review/")}>Review them</a>
      </p>
    {/if}
    {#if profile.tax.entity !== "single"}
      <p>
        <Icon name="triangle-alert" size={15} />
        The estimate treats the business as one owner's Schedule C. For a partnership
        or S corporation it's only a rough guide.
      </p>
    {/if}
    {#each r.warnings as w (w)}<p>
        <Icon name="triangle-alert" size={15} />
        {w}
      </p>{/each}
  </div>
{/if}

<div class="layout">
  <div class="main">
    <section class="qb-card">
      <div class="title-row">
        <h3><Icon name="file-text" size={16} /> Tax forms for {data.year}</h3>
        <div class="btns">
          <button
            type="button"
            class="qb-secondary"
            onclick={() => {
              reviewing = { read: null, saved: null };
            }}
          >
            Enter by hand
          </button>
          <label class="button qb-primary upload" class:disabled={reading}>
            <Icon name="upload" size={14} />
            {reading ? "Reading…" : "Add a W-2 or 1099"}
            <input
              bind:this={form_input}
              type="file"
              accept=".pdf,.png,.jpg"
              disabled={reading}
              onchange={async (e) => add_form(e.currentTarget.files)}
            />
          </label>
        </div>
      </div>
      <p class="muted small">
        PDFs from payroll and brokerage sites are read directly; scans and
        photos with OCR. You check every box before it's saved. Files go to
        <code>legal/tax-forms/{data.year}/</code>.
      </p>
      {#if reviewing}
        <TaxFormReview
          read={reviewing.read}
          saved={reviewing.saved}
          year={data.year}
          onsaved={form_saved}
          oncancel={() => {
            reviewing = null;
          }}
        />
      {/if}
      {#if year_forms.length}
        <table>
          <tbody>
            {#each year_forms as f (f.entry_hash)}
              <tr>
                <td class="nowrap"><span class="form-tag">{f.form}</span></td>
                <td>
                  {f.payer || "—"}
                  {#if !Object.keys(f.fields).some((k) => ESTIMATE_KEYS.has(k))}
                    <br /><span class="muted small">
                      for reference, not added
                    </span>
                  {/if}
                </td>
                <td class="num">{money(headline(f), "USD")}</td>
                <td class="actions-cell">
                  {#if f.path}
                    <a
                      href={legal_file_url(f.path)}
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
                      reviewing = { read: null, saved: f };
                    }}
                  >
                    Edit
                  </button>
                  <button
                    type="button"
                    class="link"
                    disabled={busy}
                    onclick={async () => remove_form(f)}
                  >
                    Remove
                  </button>
                </td>
              </tr>
            {/each}
          </tbody>
        </table>
      {:else if !reviewing}
        <p class="muted">
          No forms for {data.year} yet. They usually arrive by January 31.
        </p>
      {/if}
      {#if reported > 0}
        <p
          class="books-check"
          class:mismatch={reported > data.books.income + 0.5}
        >
          <Icon
            name={reported > data.books.income + 0.5
              ? "triangle-alert"
              : "circle-check"}
            size={14}
          />
          Clients reported {money(reported, "USD")} on 1099-NEC/K; your books show
          {money(data.books.income, data.currency)} of business income.
          {#if reported > data.books.income + 0.5}
            Some income may be missing from the books (or a 1099 is wrong).
          {/if}
        </p>
      {/if}
    </section>

    <section class="qb-card">
      <h3><Icon name="calendar" size={16} /> Quarterly estimated payments</h3>
      <!-- eslint-disable-next-line @typescript-eslint/no-confusing-void-expression -- local snippets are typed as void functions by svelte-eslint-parser -->
      {@render plan_table(
        "Federal (Form 1040-ES)",
        "federal",
        fed_plan,
        est.prior_fed,
      )}
      {#if profile.tax.state_estimates}
        <!-- eslint-disable-next-line @typescript-eslint/no-confusing-void-expression -- local snippet, see above -->
        {@render plan_table(
          `${kit.name} (Form 140ES)`,
          "AZ",
          az_plan,
          est.prior_state,
        )}
      {:else}
        <p class="muted small">
          {kit.name} estimates are off (required above $75,000 single / $150,000 joint
          {kit.name} income). Turn them on in the Taxes tab's setup.
        </p>
      {/if}
    </section>

    <section class="qb-card">
      <div class="title-row">
        <h3><Icon name="receipt" size={16} /> Payments for {data.year}</h3>
        <button
          type="button"
          class="qb-primary"
          onclick={() => {
            start_payment("federal", "est-q1");
          }}
        >
          <Icon name="plus" size={14} /> Record a payment
        </button>
      </div>

      {#if form_open}
        <form id="tax-pay-form" class="pay-form" onsubmit={record}>
          <label>
            Paid on <input type="date" bind:value={pay.date} required />
          </label>
          <label>
            To
            <select bind:value={pay.jurisdiction}>
              <option value="federal">IRS (federal)</option>
              <option value="AZ">Arizona (ADOR)</option>
            </select>
          </label>
          <label>
            For
            <select bind:value={pay.kind}>
              {#each Object.entries(KIND_LABELS) as [k, label] (k)}
                <option value={k}>{label}</option>
              {/each}
            </select>
          </label>
          <label>
            Tax year
            <input
              type="number"
              min="2000"
              max="2100"
              bind:value={pay.tax_year}
            />
          </label>
          <label>
            Amount <input
              bind:value={pay.amount}
              placeholder="1,250.00"
              required
            />
          </label>
          <label>
            Paid from
            <select bind:value={pay.paid_from}>
              {#each data.pay_from as a (a)}<option value={a}>
                  {pay_from_label(a)}
                </option>{/each}
            </select>
          </label>
          <label class="wide">
            Confirmation number
            <input
              bind:value={pay.confirmation}
              placeholder="From Direct Pay or AZTaxes"
            />
          </label>
          <label class="wide">
            Confirmation PDF or screenshot (optional)
            <input type="file" bind:files accept=".pdf,image/*" />
          </label>
          <div class="wide btns">
            <button type="submit" class="qb-primary" disabled={busy}>
              Save payment
            </button>
            <button
              type="button"
              class="qb-secondary"
              onclick={() => {
                form_open = false;
              }}
            >
              Cancel
            </button>
          </div>
          <p class="wide muted small">
            Booked as an owner's draw to {TAX_ACCOUNT[pay.jurisdiction]}: your
            income tax is personal, not a business expense. Paid with personal
            money, it nets out in equity.
          </p>
        </form>
      {/if}

      {#if year_payments.length}
        <table>
          <tbody>
            {#each year_payments as p (p.entry_hash)}
              <tr>
                <td class="nowrap">{short_date(p.date)}</td>
                <td>
                  <span
                    class="scope scope-{p.jurisdiction === 'federal'
                      ? 'federal'
                      : 'state'}"
                  >
                    {WHO[p.jurisdiction] ?? p.jurisdiction}
                  </span>
                  {KIND_LABELS[p.kind] ?? p.narration}
                  {#if p.guessed}<span class="muted small">
                      (year guessed from the date)
                    </span>{/if}
                  {#if p.confirmation}<br /><span class="muted small">
                      Confirmation {p.confirmation}
                    </span>{/if}
                </td>
                <td class="nowrap">
                  {#if p.document}<span title={p.document}>
                      <Icon name="paperclip" size={13} label="Receipt" />
                    </span>{/if}
                </td>
                <td class="num">{money(p.amount, data.currency)}</td>
              </tr>
            {/each}
          </tbody>
        </table>
      {:else if !form_open}
        <p class="muted">No payments for {data.year} yet.</p>
      {/if}
    </section>

    {#if data.candidates.length}
      <section class="qb-card">
        <h3><Icon name="inbox" size={16} /> Found in your bank imports</h3>
        <p class="muted small">
          These look like tax payments but are booked elsewhere. Book them as
          income tax (they move to the owner's tax draw) or dismiss them, e.g.
          payroll tax.
        </p>
        <ul class="cands">
          {#each data.candidates as c (c.entry_hash)}
            <CandidateRow
              candidate={c}
              currency={data.currency}
              {busy}
              onbook={async (choice: {
                jurisdiction: string;
                kind: string;
                tax_year: number;
              }) =>
                run(async () =>
                  put_qb_tax_classify({ entry_hash: c.entry_hash, ...choice }),
                )}
              ondismiss={async () =>
                run(async () => put_qb_tax_dismiss(c.entry_hash))}
            />
          {/each}
        </ul>
      </section>
    {/if}

    <details class="qb-card breakdown">
      <summary>How the estimate adds up</summary>
      <table>
        <tbody>
          {#each r.lines.filter(([, v]) => Math.abs(v) > 0.004) as [label, value] (label)}
            <tr><td>{label}</td><td class="num">{money(value, "USD")}</td></tr>
          {/each}
        </tbody>
      </table>
      <h4>{kit.name}</h4>
      <table>
        <tbody>
          {#each r.state.lines as [label, value] (label)}
            <tr><td>{label}</td><td class="num">{money(value, "USD")}</td></tr>
          {/each}
        </tbody>
      </table>
      {#each r.notes as n (n)}<p class="muted small">{n}</p>{/each}
      <p class="muted small">
        Engine: TaxAssistUS ({r.year} tables). Covers Schedule C, SE tax, QBI, standard
        or itemized deductions and Arizona's 2.5%; not AMT, depreciation, K-1s or
        refundable credits.
      </p>
    </details>
  </div>

  <div class="side">
    <section class="qb-card">
      <h3><Icon name="book-open" size={16} /> From your books</h3>
      <table>
        <tbody>
          <tr>
            <td>Business income</td><td class="num">
              {money(data.books.income, data.currency)}
            </td>
          </tr>
          <tr>
            <td>Business expenses</td><td class="num">
              {money(-data.books.expenses || 0, data.currency)}
            </td>
          </tr>
          <tr class="total">
            <td>Net profit so far</td><td class="num">
              {money(data.books.income - data.books.expenses, data.currency)}
            </td>
          </tr>
          {#if factor !== 1}
            <tr>
              <td>Projected full year</td><td class="num">
                {money(r.bizNet, data.currency)}
              </td>
            </tr>
          {/if}
        </tbody>
      </table>
      <a class="small" href={$url_for("qb_profit_loss/")}>Profit and loss</a>
    </section>

    <form
      class="qb-card inputs"
      onsubmit={(e) => {
        e.preventDefault();
        void save_inputs();
      }}
    >
      <h3><Icon name="pencil" size={16} /> Not in your books</h3>
      <p class="muted small">
        Saved in the ledger for {data.year}. {#if (totals.wages ?? 0) !== 0 || (totals.interest ?? 0) !== 0 || (totals.ord_div ?? 0) !== 0 || (totals.fed_withheld ?? 0) !== 0}
          Amounts from your tax forms are added on top: wages {money(
            totals.wages ?? 0,
            "USD",
          )}, withheld {money(totals.fed_withheld ?? 0, "USD")}; only enter
          what's not on a saved form.{/if}
      </p>
      <label>
        Filing status
        <select
          value={inputs.status !== undefined && inputs.status !== ""
            ? inputs.status
            : "single"}
          onchange={(e) => {
            inputs.status = e.currentTarget.value;
          }}
        >
          {#each Object.entries(STATUS_LABELS) as [k, label] (k)}<option
              value={k}
            >
              {label}
            </option>{/each}
        </select>
      </label>
      <div class="pair">
        <label>
          Children under 17 <input
            inputmode="numeric"
            bind:value={inputs.dependents}
            placeholder="0"
          />
        </label>
        <label>
          People 65+ <input
            inputmode="numeric"
            bind:value={inputs.age65}
            placeholder="0"
          />
        </label>
      </div>
      {#snippet field(f: (typeof INPUT_FIELDS)[number])}
        <label>
          {f.label}
          <input
            inputmode="decimal"
            bind:value={inputs[f.key]}
            placeholder="0"
          />
        </label>
      {/snippet}
      <!-- eslint-disable-next-line @typescript-eslint/no-confusing-void-expression -- local snippet, see above -->
      {#each INPUT_FIELDS.slice(0, 3) as f (f.key)}{@render field(f)}{/each}
      <details
        class="more"
        open={INPUT_FIELDS.slice(3).some((f) => (inputs[f.key] ?? "") !== "")}
      >
        <summary>Investments, adjustments and deductions</summary>
        <!-- eslint-disable-next-line @typescript-eslint/no-confusing-void-expression -- local snippet, see above -->
        {#each INPUT_FIELDS.slice(3) as f (f.key)}{@render field(f)}{/each}
      </details>
      <label>
        Business deductions not in the books
        <input
          inputmode="decimal"
          bind:value={inputs.biz_adjust}
          placeholder="Home office, mileage, ..."
        />
      </label>
      <h4 class="sub">Last year (for the safe harbor)</h4>
      <label>
        Federal total tax (1040 line 24) <input
          inputmode="decimal"
          bind:value={inputs.prior_fed_tax}
          placeholder={est.prior_source === "books"
            ? `≈ ${money(est.prior_fed ?? 0, "USD")} from the books`
            : ""}
        />
      </label>
      <label>
        {kit.name} tax (Form 140)
        <input inputmode="decimal" bind:value={inputs.prior_state_tax} />
      </label>
      <label class="check">
        <input
          type="checkbox"
          checked={inputs.prior_agi_over_150k === "yes"}
          onchange={(e) => {
            inputs.prior_agi_over_150k = e.currentTarget.checked ? "yes" : "";
          }}
        />
        Last year's AGI was over $150,000
      </label>
      <button
        type="submit"
        class="qb-primary"
        disabled={busy || !inputs_changed}
      >
        Save
      </button>
    </form>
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

  .controls {
    display: flex;
    flex-wrap: wrap;
    gap: 1rem;
    align-items: center;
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

  .controls label {
    display: flex;
    flex-direction: row;
    gap: 0.4rem;
    align-items: center;
    font-size: 0.88rem;
  }

  .controls select {
    width: auto;
  }

  .controls input {
    width: auto;
  }

  .muted {
    color: var(--qb-muted);
  }

  .small {
    font-size: 0.85rem;
  }

  .kpis {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 0.75rem;
    margin: 1rem 0;
  }

  .kpi {
    display: flex;
    flex-direction: column;
    gap: 0.15rem;
    padding: 0.8rem 1rem;
    background: var(--qb-surface);
    border: 1px solid var(--border);
    border-radius: var(--qb-radius);
  }

  .kpi span {
    font-size: 0.85rem;
    color: var(--qb-muted);
  }

  .kpi strong {
    font-size: 1.45rem;
    font-variant-numeric: tabular-nums;
  }

  .kpi small {
    font-size: 0.78rem;
    color: var(--qb-muted);
  }

  .kpi.owe strong {
    color: light-dark(hsl(0deg 70% 42%), hsl(0deg 80% 70%));
  }

  .kpi.refund strong {
    color: var(--qb-accent);
  }

  .alerts {
    padding: 0.6rem 1rem;
    margin-bottom: 1rem;
    font-size: 0.88rem;
    background: light-dark(hsl(40deg 90% 94%), hsl(40deg 40% 16%));
    border-radius: 8px;
  }

  .alerts p {
    display: flex;
    flex-wrap: wrap;
    gap: 0.35rem;
    align-items: center;
    margin: 0.25rem 0;
  }

  .layout {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 20rem);
    gap: 1.25rem;
    align-items: start;
  }

  .main,
  .side {
    display: grid;
    gap: 1rem;
  }

  @media (width <= 900px) {
    .kpis {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }

    .layout {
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
    margin: 0.9rem 0 0.2rem;
    font-size: 0.92rem;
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
    padding: 0.4rem 0.3rem;
    vertical-align: top;
  }

  .num {
    font-variant-numeric: tabular-nums;
    text-align: right;
    white-space: nowrap;
  }

  .nowrap {
    white-space: nowrap;
  }

  .act {
    text-align: right;
    white-space: nowrap;
  }

  @media (width <= 600px) {
    .min {
      display: none;
    }
  }

  .short {
    font-size: 0.85rem;
  }

  .ok {
    display: inline-flex;
    gap: 0.25rem;
    align-items: center;
    color: var(--qb-accent);
  }

  tr.q-late td {
    color: light-dark(hsl(0deg 70% 42%), hsl(0deg 80% 70%));
  }

  tr.total td {
    font-weight: 700;
    border-top: 1px solid var(--border);
  }

  button.link {
    padding: 0;
    font-weight: 600;
    color: var(--link-color);
    background: none;
  }

  .title-row {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 0.5rem;
  }

  .title-row h3 {
    margin: 0;
  }

  .title-row button {
    display: inline-flex;
    gap: 0.3rem;
    align-items: center;
  }

  .pay-form {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(100%, 11rem), 1fr));
    gap: 0.6rem 0.8rem;
    padding: 0.9rem;
    margin-bottom: 0.75rem;
    background: var(--background);
    border-radius: 8px;
  }

  .pay-form .wide {
    grid-column: 1 / -1;
  }

  .upload input {
    display: none;
  }

  label.check {
    flex-direction: row;
    gap: 0.5rem;
    align-items: center;
    font-weight: 400;
  }

  label.check input {
    width: auto;
  }

  .btns {
    display: flex;
    gap: 0.5rem;
  }

  .upload {
    display: inline-flex;
    gap: 0.35rem;
    align-items: center;
    color: #fff;
    cursor: pointer;
  }

  .upload.disabled {
    opacity: 0.6;
  }

  .form-tag {
    padding: 0.1rem 0.45rem;
    font-size: 0.76rem;
    font-weight: 700;
    color: var(--qb-accent);
    background: var(--qb-accent-soft);
    border-radius: 999px;
  }

  .actions-cell {
    text-align: right;
    white-space: nowrap;
  }

  .actions-cell a,
  .actions-cell button {
    margin-left: 0.6rem;
  }

  .books-check {
    display: flex;
    flex-wrap: wrap;
    gap: 0.35rem;
    align-items: center;
    padding: 0.5rem 0.7rem;
    margin: 0.7rem 0 0;
    font-size: 0.86rem;
    background: var(--qb-accent-soft);
    border-radius: 6px;
  }

  .books-check.mismatch {
    background: light-dark(hsl(40deg 90% 92%), hsl(40deg 40% 18%));
  }

  .scope {
    display: inline-block;
    padding: 0.05rem 0.45rem;
    margin-right: 0.3rem;
    font-size: 0.72rem;
    font-weight: 700;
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

  .cands {
    display: grid;
    gap: 0.6rem;
    padding: 0;
    margin: 0;
    list-style: none;
  }

  .breakdown {
    min-width: 0;
    margin: 0;
  }

  .breakdown summary {
    padding: 0.25rem 0 0.25rem 1.6rem;
    font-weight: 600;
    background: none;
  }

  .breakdown summary::before {
    left: 0.3rem;
  }

  .inputs {
    display: grid;
    gap: 0.55rem;
  }

  .inputs h3,
  .inputs h4,
  .inputs p {
    margin: 0;
  }

  .more {
    display: grid;
    gap: 0.55rem;
    min-width: 0;
    margin: 0;
    border: 0;
  }

  .more summary {
    padding: 0.2rem 0 0.2rem 1.4rem;
    font-size: 0.86rem;
    font-weight: 600;
    background: none;
  }

  .more summary::before {
    left: 0.2rem;
  }

  .more[open] label {
    margin-top: 0.5rem;
  }

  .pair {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 0.5rem;
  }
</style>
