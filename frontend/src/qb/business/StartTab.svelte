<!--
  qb-fork: Business filings → Start an LLC. The state's formation steps as
  a checklist (ticks are kept in this browser), with fees, form numbers,
  official links and the template that prepares each step.
-->
<script lang="ts">
  import { money } from "../format.ts";
  import Icon from "../Icon.svelte";
  import { load_done, save_done, type TabId } from "./helpers.ts";
  import type { StateKit } from "./types.ts";

  interface Props {
    kit: StateKit;
    storage_key: string;
    go: (tab: TabId, doc?: string) => void;
  }

  let { kit, storage_key, go }: Props = $props();

  // svelte-ignore state_referenced_locally
  let done: string[] = $state(load_done(`${storage_key}:${kit.code}`));
  let total = $derived(kit.steps.reduce((s, step) => s + (step.fee ?? 0), 0));

  function toggle(id: string) {
    done = done.includes(id) ? done.filter((d) => d !== id) : [...done, id];
    save_done(`${storage_key}:${kit.code}`, done);
  }
</script>

<div class="head">
  <div>
    <h2>Form an LLC in {kit.name}</h2>
    <p class="muted">
      {kit.steps.length} steps, about {money(total, "USD")} in fees, usually a few
      business days for the state to approve. You're done with
      {done.filter((d) => kit.steps.some((s) => s.id === d)).length} of
      {kit.steps.length}.
    </p>
  </div>
  <a
    class="button qb-secondary"
    href={kit.agent.formation_url}
    target="_blank"
    rel="noopener noreferrer"
  >
    Or have {kit.agent.name} file it ($100 + state fee)
    <Icon name="external-link" size={14} />
  </a>
</div>

<ol class="steps">
  {#each kit.steps as step, i (step.id)}
    {@const checked = done.includes(step.id)}
    <li class="qb-card" class:checked>
      <label class="tick">
        <input
          type="checkbox"
          {checked}
          onchange={() => {
            toggle(step.id);
          }}
        />
        <span class="n">{i + 1}</span>
      </label>
      <div class="body">
        <h3>
          {step.title}
          {#if step.form}<span class="badge">Form {step.form}</span>{/if}
          {#if step.fee !== undefined}
            <span class="badge fee">
              {step.fee ? money(step.fee, "USD") : "Free"}
            </span>
          {/if}
        </h3>
        <p>{step.body}</p>
        <div class="links">
          {#if step.template}
            {@const template = step.template}
            <button
              type="button"
              class="qb-primary"
              onclick={() => {
                go("templates", template);
              }}
            >
              <Icon name="file-text" size={15} /> Prepare it
            </button>
          {/if}
          {#if step.link}
            <a href={step.link.href} target="_blank" rel="noopener noreferrer">
              {step.link.label}
              <Icon name="external-link" size={13} />
            </a>
          {/if}
        </div>
      </div>
    </li>
  {/each}
</ol>

<style>
  .head {
    display: flex;
    flex-wrap: wrap;
    gap: 1rem;
    align-items: flex-end;
    justify-content: space-between;
    margin-bottom: 1rem;
  }

  .head h2 {
    margin: 0 0 0.25rem;
  }

  .head p {
    margin: 0;
  }

  .head .button {
    display: inline-flex;
    gap: 0.4rem;
    align-items: center;
    font-size: 0.88rem;
    text-decoration: none;
  }

  .muted {
    color: var(--qb-muted);
  }

  h3 {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    align-items: center;
    margin: 0 0 0.3rem;
    font-size: 1rem;
  }

  .steps {
    display: grid;
    gap: 0.75rem;
    padding: 0;
    margin: 0;
    list-style: none;
  }

  .steps li {
    display: flex;
    gap: 1rem;
    align-items: flex-start;
  }

  .steps li.checked {
    opacity: 0.6;
  }

  .steps li.checked h3 {
    text-decoration: line-through;
  }

  .tick {
    display: flex;
    flex-direction: column;
    gap: 0.35rem;
    align-items: center;
    padding-top: 0.15rem;
  }

  .tick input {
    width: 1.15rem;
    height: 1.15rem;
    accent-color: var(--qb-accent-strong);
  }

  .n {
    font-size: 0.8rem;
    font-weight: 700;
    color: var(--qb-muted);
  }

  .body {
    flex: 1;
    min-width: 0;
  }

  .body p {
    margin: 0 0 0.5rem;
    line-height: 1.5;
  }

  .badge {
    padding: 0.1rem 0.5rem;
    font-size: 0.75rem;
    font-weight: 600;
    color: var(--qb-muted);
    background: var(--background-darker);
    border-radius: 999px;
  }

  .badge.fee {
    color: var(--qb-accent);
    background: var(--qb-accent-soft);
  }

  .links {
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem;
    align-items: center;
  }

  .links a,
  .links button {
    display: inline-flex;
    gap: 0.3rem;
    align-items: center;
    font-size: 0.9rem;
  }
</style>
