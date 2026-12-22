<script>
  import Header from '../components/Header.svelte';
  import CategoryPicker from '../components/CategoryPicker.svelte';
  import { app, examRemaining, mistakeIds, everRight, EXAM_SIZE } from '../lib/store.svelte.js';
  import { db, poolFor } from '../lib/data.js';
  import { href } from '../lib/router.svelte.js';
  import { fmtTime, fmtDate, plural } from '../lib/text.js';

  let now = $state(Date.now());
  $effect(() => {
    const t = setInterval(() => (now = Date.now()), 1000);
    return () => clearInterval(t);
  });

  const cat = $derived(db.categories.find((c) => c.id === app.settings.cat));
  const pool = $derived(poolFor(app.settings.cat));
  const learned = $derived(pool.filter((q) => everRight(q.id)).length);
  const mistakes = $derived(mistakeIds().length);
  const exams = $derived(app.history.length);
  const passed = $derived(app.history.filter((h) => h.passed).length);
  const pct = $derived(pool.length ? Math.round((learned / pool.length) * 100) : 0);
</script>

<Header title="Тести ПДР">
  <a class="iconbtn" href={href('/settings')} aria-label="Налаштування">
    <svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true"><path d="M12 15.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7z" fill="none" stroke="currentColor" stroke-width="2"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>
  </a>
</Header>

<main class="page">
  <section class="block">
    <h2 class="h-sm">Категорія</h2>
    <CategoryPicker />
  </section>

  <nav class="tiles">
    <a class="tile primary" href={href('/exam')}>
      <span class="t-title">Іспит</span>
      {#if app.exam}
        <span class="t-sub">Продовжити · залишилось {fmtTime(examRemaining(app.exam, now))}</span>
      {:else}
        <span class="t-sub">{EXAM_SIZE} питань · 20 хвилин · категорія {cat?.label}</span>
      {/if}
    </a>
    <a class="tile" href={href('/topics')}>
      <span class="t-title">Теми</span>
      <span class="t-sub">Тренування за розділами</span>
    </a>
    <a class="tile" href={href('/mistakes')}>
      <span class="t-title">Мої помилки</span>
      <span class="t-sub">{mistakes ? `${mistakes} ${plural(mistakes, 'питання', 'питання', 'питань')}` : 'Помилок немає'}</span>
    </a>
    <a class="tile" href={href('/rules')}>
      <span class="t-title">ПДР</span>
      <span class="t-sub">Текст Правил дорожнього руху</span>
    </a>
  </nav>

  <section class="block card">
    <h2 class="h-sm">Прогрес · категорія {cat?.label}</h2>
    <div class="progress" aria-label="Вивчено {pct}%"><div style="width:{pct}%"></div></div>
    <dl class="stats">
      <div><dt>Вивчено</dt><dd>{learned} / {pool.length}</dd></div>
      <div><dt>Помилки</dt><dd>{mistakes}</dd></div>
      <div><dt>Іспити</dt><dd>{passed} / {exams} <small>складено</small></dd></div>
    </dl>
  </section>

  {#if app.history.length}
    <section class="block">
      <h2 class="h-sm">Останні іспити</h2>
      <ul class="list">
        {#each app.history.slice(0, 5) as h (h.id)}
          <li>
            <a class="row" href={href('/result/' + h.id)}>
              <span class={['badge', { ok: h.passed, bad: !h.passed }]}>{h.passed ? 'Складено' : 'Не складено'}</span>
              <span class="grow">{h.correct} / {h.total}</span>
              <span class="muted small">{fmtDate(h.start)} · {h.cat}</span>
            </a>
          </li>
        {/each}
      </ul>
    </section>
  {/if}
</main>

<style>
  .tiles {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 0.7rem;
    margin: 1rem 0;
  }
  .tile {
    display: flex;
    flex-direction: column;
    justify-content: flex-end;
    gap: 0.25rem;
    min-height: 104px;
    padding: 0.9rem;
    border-radius: 16px;
    background: var(--card);
    border: 1px solid var(--line);
    color: var(--fg);
    text-decoration: none;
    box-shadow: var(--shadow);
  }
  .tile:hover {
    border-color: var(--accent);
  }
  .tile.primary {
    grid-column: 1 / -1;
    background: var(--accent);
    border-color: var(--accent);
    color: #fff;
  }
  .t-title {
    font-size: 1.25rem;
    font-weight: 700;
  }
  .t-sub {
    font-size: 0.88rem;
    opacity: 0.85;
  }
  .stats {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 0.5rem;
    margin: 0.8rem 0 0;
  }
  .stats div {
    display: flex;
    flex-direction: column-reverse;
  }
  dt {
    font-size: 0.8rem;
    color: var(--muted);
  }
  dd {
    margin: 0;
    font-size: 1.15rem;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
  }
  dd small {
    font-weight: 400;
    font-size: 0.75rem;
    color: var(--muted);
  }
</style>
