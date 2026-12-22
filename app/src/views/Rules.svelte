<script>
  import Header from '../components/Header.svelte';
  import { loadRules, stripHtml } from '../lib/data.js';
  import { href, route, go } from '../lib/router.svelte.js';

  let rules = $state(undefined);
  loadRules().then((r) => (rules = r));

  let query = $state(route.query.q || '');
  let index = null;
  function buildIndex() {
    if (!index && rules) {
      index = [];
      for (const ch of rules.chapters)
        for (const c of ch.clauses) {
          const text = stripHtml(c.html);
          index.push({ c, ch, text, low: ((c.term ? c.term + ' ' : '') + text).toLowerCase() });
        }
    }
    return index || [];
  }
  const results = $derived.by(() => {
    const q = query.trim().toLowerCase();
    if (q.length < 2 || !rules) return null;
    const terms = q.split(/\s+/);
    const out = [];
    for (const it of buildIndex()) {
      if (terms.every((t) => it.low.includes(t)) || it.c.id === q) {
        out.push(it);
        if (out.length >= 100) break;
      }
    }
    return out;
  });
  function snippet(text, q) {
    const t = q.trim().toLowerCase().split(/\s+/)[0];
    const i = text.toLowerCase().indexOf(t);
    const s = Math.max(0, i - 60);
    return (s > 0 ? '…' : '') + text.slice(s, s + 200) + (text.length > s + 200 ? '…' : '');
  }
  // keep the query in the URL so "back" from a result restores it
  $effect(() => {
    const q = query.trim();
    const want = q ? '/rules?q=' + encodeURIComponent(q) : '/rules';
    if (('#' + want) !== location.hash) go(want, { replace: true });
  });
</script>

<Header title="Правила дорожнього руху" back="/" />
<main class="page">
  {#if rules === undefined}
    <p class="muted">Завантаження…</p>
  {:else if !rules}
    <section class="card block">
      <p>Текст ПДР недоступний. Перевірте підключення до мережі та спробуйте ще раз.</p>
      <button class="btn" type="button" onclick={() => loadRules().then((r) => (rules = r))}>Спробувати ще раз</button>
    </section>
  {:else}
    <input class="search" type="search" placeholder="Пошук у тексті ПДР…" bind:value={query} aria-label="Пошук у тексті ПДР" />
    {#if results}
      <p class="small muted">Знайдено: {results.length}{results.length >= 100 ? '+' : ''}</p>
      <ul class="list">
        {#each results as r (r.c.id)}
          <li>
            <a class="res" href={href(`/rules/${r.ch.n}/${r.c.id}`)}>
              <span class="rid">{r.c.id}</span>
              <span class="rtext">{snippet(r.text, query)}</span>
            </a>
          </li>
        {/each}
      </ul>
    {:else}
      <ul class="list">
        {#each rules.chapters as ch (ch.n)}
          <li>
            <a class="chap" href={href('/rules/' + ch.n)}>
              <span class="rid">{ch.n}</span>
              <span>{ch.title}</span>
            </a>
          </li>
        {/each}
      </ul>
      {#if rules.edition || rules.fetched}
        <p class="small muted src">
          {rules.edition || ''}{rules.fetched ? ` · станом на ${rules.fetched}` : ''}
          {#if rules.source}· <a href={rules.source} target="_blank" rel="noopener">джерело</a>{/if}
        </p>
      {/if}
    {/if}
  {/if}
</main>

<style>
  .search {
    width: 100%;
    min-height: 48px;
    padding: 0.6rem 0.9rem;
    font: inherit;
    border-radius: 12px;
    border: 2px solid var(--line);
    background: var(--card);
    color: var(--fg);
    margin-bottom: 0.8rem;
  }
  .search:focus {
    outline: none;
    border-color: var(--accent);
  }
  .chap,
  .res {
    display: flex;
    gap: 0.7rem;
    padding: 0.75rem 0.8rem;
    min-height: 48px;
    color: var(--fg);
    text-decoration: none;
    line-height: 1.35;
  }
  .chap:hover,
  .res:hover {
    background: var(--hover);
  }
  .rid {
    flex: none;
    min-width: 2.6rem;
    font-weight: 700;
    color: var(--accent);
  }
  .rtext {
    font-size: 0.92rem;
  }
  .src {
    margin-top: 1rem;
  }
</style>
