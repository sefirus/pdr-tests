<script>
  import Header from '../components/Header.svelte';
  import Question from '../components/Question.svelte';
  import RulesPanel from '../components/RulesPanel.svelte';
  import { app, startExam, EXAM_MAX_WRONG } from '../lib/store.svelte.js';
  import { db } from '../lib/data.js';
  import { go, href } from '../lib/router.svelte.js';
  import { fmtTime, fmtDate } from '../lib/text.js';

  let { id } = $props();
  let showAll = $state(false);

  const r = $derived(app.history.find((h) => h.id === id));
  const items = $derived(
    r
      ? r.qids
          .map((qid, i) => ({ i, q: db.byId.get(qid), a: r.ans[i] }))
          .filter((x) => x.q && (showAll || x.a !== x.q.a))
      : []
  );
  const wrong = $derived(r ? r.total - r.correct : 0);

  function again() {
    if (app.exam && !confirm('Є незавершений іспит. Почати новий варіант замість нього?')) return go('/exam');
    startExam();
    go('/exam');
  }
</script>

<Header title="Результат іспиту" back="/" />
<main class="page">
  {#if !r}
    <p class="muted">Результат не знайдено.</p>
    <a class="btn" href={href('/')}>На головну</a>
  {:else}
    <section class={['verdict card', { ok: r.passed, bad: !r.passed }]}>
      <div class="v-title">{r.passed ? 'Іспит складено' : 'Іспит не складено'}</div>
      <div class="v-score">{r.correct} / {r.total}</div>
      <div class="v-meta">
        Помилок: {wrong} (допустимо {EXAM_MAX_WRONG}) · Час: {fmtTime(r.end - r.start)}{r.timeout ? ' · час вийшов' : ''}
        <br />Категорія {r.cat} · {fmtDate(r.start)}
      </div>
      <div class="v-actions">
        <button class="btn primary" type="button" onclick={again}>Новий варіант</button>
        <a class="btn" href={href('/')}>На головну</a>
      </div>
    </section>

    <div class="list-head">
      <h2 class="h-sm">{showAll ? 'Усі питання' : wrong ? 'Помилки та питання без відповіді' : 'Помилок немає'}</h2>
      <label class="toggle"><input type="checkbox" bind:checked={showAll} /> Показати всі</label>
    </div>

    {#each items as { i, q, a } (q.id)}
      <section class="card block review">
        <Question {q} chosen={a} reveal locked label="Питання {i + 1}{a == null ? ' · без відповіді' : a === q.a ? ' · правильно' : ''}" showSection />
        {#if a !== q.a}
          <p class="answer-line small">
            {#if a == null}Ви не відповіли.{:else}Ваша відповідь: <b class="bad-t">{a}</b>.{/if}
            Правильна: <b class="ok-t">{q.a}</b>.
          </p>
          <RulesPanel {q} />
        {/if}
      </section>
    {/each}
  {/if}
</main>

<style>
  .verdict {
    text-align: center;
    padding: 1.3rem 1rem;
    border-width: 2px;
  }
  .verdict.ok {
    border-color: var(--ok);
    background: var(--ok-soft);
  }
  .verdict.bad {
    border-color: var(--bad);
    background: var(--bad-soft);
  }
  .v-title {
    font-size: 1.35rem;
    font-weight: 750;
  }
  .verdict.ok .v-title {
    color: var(--ok);
  }
  .verdict.bad .v-title {
    color: var(--bad);
  }
  .v-score {
    font-size: 2.6rem;
    font-weight: 800;
    font-variant-numeric: tabular-nums;
    margin: 0.2rem 0;
  }
  .v-meta {
    color: var(--muted);
    font-size: 0.92rem;
    line-height: 1.5;
  }
  .v-actions {
    display: flex;
    gap: 0.6rem;
    justify-content: center;
    flex-wrap: wrap;
    margin-top: 1rem;
  }
  .list-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
    margin: 1.4rem 0 0.6rem;
    flex-wrap: wrap;
  }
  .list-head h2 {
    margin: 0;
  }
  .toggle {
    display: flex;
    align-items: center;
    gap: 0.4rem;
    min-height: 44px;
    cursor: pointer;
  }
  .answer-line {
    margin: 0.8rem 0 0;
  }
  .review {
    margin-bottom: 1rem;
  }
</style>
