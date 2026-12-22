<script>
  import { loadRules, rulesFor, hasRulesChapter, sectionOf } from '../lib/data.js';
  import { href } from '../lib/router.svelte.js';
  import ClauseList from './ClauseList.svelte';

  let { q, open = false } = $props();

  let isOpen = $state(false);
  let rules = $state(undefined); // undefined = not loaded yet, null = unavailable
  $effect.pre(() => {
    isOpen = open;
  });

  const applicable = $derived(hasRulesChapter(q));
  const chapterN = $derived(sectionOf(q)?.pdr_chapter);
  const info = $derived(rules ? rulesFor(q, rules) : null);

  $effect(() => {
    if (isOpen && applicable && rules === undefined) {
      loadRules().then((r) => (rules = r));
    }
  });

  const link = $derived(
    info?.specific ? `/rules/${info.chapter.n}/${info.clauses[0].id}` : `/rules/${info?.chapter?.n ?? chapterN ?? ''}`
  );
</script>

{#if applicable}
  <details class="rules" bind:open={isOpen}>
    <summary>
      <svg class="ic" viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path d="M4 5.5C6.5 4.5 9.5 4.5 12 6c2.5-1.5 5.5-1.5 8-.5V19c-2.5-1-5.5-1-8 .5-2.5-1.5-5.5-1.5-8-.5z M12 6v13.5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg>
      <span>
        Правила ПДР{#if info}: розділ {info.chapter.n}. {info.chapter.title}{:else if chapterN}: розділ {chapterN}{/if}
      </span>
      <svg class="chev" viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path d="M6 9l6 6 6-6" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
    </summary>
    <div class="body">
      {#if rules === undefined}
        <p class="muted">Завантаження…</p>
      {:else if !info}
        <p class="muted">Текст правил недоступний (немає файлу ПДР або підключення до мережі).</p>
      {:else}
        <div class="scroll">
          <ClauseList clauses={info.clauses} linkBase="/rules/" />
        </div>
      {/if}
      <a class="btn small" href={href(link)}>Відкрити розділ ПДР</a>
    </div>
  </details>
{:else}
  <p class="rules-note muted">Це питання з додаткової теми — окремого розділу ПДР для нього немає.</p>
{/if}

<style>
  .rules {
    margin-top: 1rem;
    border: 1px solid var(--line);
    border-radius: 12px;
    background: var(--card);
    overflow: hidden;
  }
  summary {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    min-height: 48px;
    padding: 0.6rem 0.8rem;
    cursor: pointer;
    font-weight: 600;
    list-style: none;
    color: var(--accent);
  }
  summary::-webkit-details-marker {
    display: none;
  }
  .ic {
    flex: none;
  }
  .chev {
    flex: none;
    margin-left: auto;
    transition: transform 0.15s;
  }
  details[open] .chev {
    transform: rotate(180deg);
  }
  .body {
    padding: 0 0.8rem 0.8rem;
  }
  .scroll {
    max-height: 55vh;
    overflow-y: auto;
    overscroll-behavior: contain;
    border: 1px solid var(--line);
    border-radius: 8px;
    padding: 0 0.5rem;
    margin-bottom: 0.7rem;
    background: var(--bg);
    font-size: 0.95rem;
  }
  .rules-note {
    margin-top: 1rem;
    font-size: 0.9rem;
  }
</style>
