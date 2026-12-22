<script>
  import { tick } from 'svelte';
  import Header from '../components/Header.svelte';
  import ClauseList from '../components/ClauseList.svelte';
  import { loadRules } from '../lib/data.js';
  import { href } from '../lib/router.svelte.js';

  let { n, clause = null } = $props();
  let rules = $state(undefined);
  loadRules().then((r) => (rules = r));

  const ch = $derived(rules?.chapterByN.get(Number(n)));
  const idx = $derived(rules && ch ? rules.chapters.indexOf(ch) : -1);
  const prevCh = $derived(idx > 0 ? rules.chapters[idx - 1] : null);
  const nextCh = $derived(rules && idx >= 0 && idx < rules.chapters.length - 1 ? rules.chapters[idx + 1] : null);

  // deep link: #/rules/16/16.12 → scroll to that clause
  $effect(() => {
    const id = clause;
    if (!ch) return;
    tick().then(() => {
      if (id) document.getElementById('c-' + id)?.scrollIntoView({ block: 'start' });
      else window.scrollTo({ top: 0 });
    });
  });
</script>

<Header title={ch ? `${ch.n}. ${ch.title}` : 'ПДР'} back="/rules" />
<main class="page">
  {#if rules === undefined}
    <p class="muted">Завантаження…</p>
  {:else if !ch}
    <p class="muted">Розділ не знайдено або текст ПДР недоступний.</p>
    <a class="btn" href={href('/rules')}>До змісту</a>
  {:else}
    <h2 class="ch-title">Розділ {ch.n}. {ch.title}</h2>
    <ClauseList clauses={ch.clauses} highlight={clause} linkBase="/rules/" />
    <nav class="navrow">
      {#if prevCh}<a class="btn" href={href('/rules/' + prevCh.n)}>← {prevCh.n}</a>{:else}<span></span>{/if}
      <a class="btn ghost" href={href('/rules')}>Зміст</a>
      {#if nextCh}<a class="btn" href={href('/rules/' + nextCh.n)}>{nextCh.n} →</a>{:else}<span></span>{/if}
    </nav>
  {/if}
</main>

<style>
  .ch-title {
    font-size: 1.2rem;
    margin: 0.3rem 0 0.6rem;
  }
</style>
