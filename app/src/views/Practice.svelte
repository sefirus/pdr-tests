<script>
  import Header from '../components/Header.svelte';
  import Question from '../components/Question.svelte';
  import RulesPanel from '../components/RulesPanel.svelte';
  import { app, persist, getPractice, resetPractice, recordAnswer } from '../lib/store.svelte.js';
  import { db } from '../lib/data.js';
  import { href } from '../lib/router.svelte.js';
  import { bindQuestionKeys } from '../lib/keys.js';

  /**
   * key        practice session key in app.practice
   * build      () => qid[] in natural order
   * mode       'topic' | 'mistakes'
   */
  let { key, title, build, back = '/', mode = 'topic', emptyText = 'Питань немає.' } = $props();

  // svelte-ignore state_referenced_locally
  getPractice(key, build, { shuffle: false });
  const p = $derived(app.practice[key]);
  const total = $derived(p?.order.length ?? 0);
  const done = $derived(p ? p.idx >= total : true);
  const q = $derived(p && !done ? db.byId.get(p.order[p.idx]) : null);
  const chosen = $derived(q ? (p.ans[q.id] ?? null) : null);
  const answeredCount = $derived(p ? Object.keys(p.ans).length : 0);
  const newOnes = $derived(mode === 'mistakes' && p ? build().filter((id) => !p.order.includes(id)).length : 0);
  const rightCount = $derived(p ? p.order.filter((id) => p.ans[id] != null && p.ans[id] === db.byId.get(id)?.a).length : 0);

  function setIdx(i) {
    if (!p) return;
    p.idx = Math.max(0, Math.min(total, i));
    persist('practice');
    window.scrollTo({ top: 0 });
  }
  function pick(n) {
    if (!q || chosen != null || n < 1 || n > q.o.length) return;
    p.ans[q.id] = n;
    recordAnswer(q.id, n === q.a);
    persist('practice');
  }
  const next = () => !done && setIdx(p.idx + 1);
  const prev = () => p && p.idx > 0 && setIdx(p.idx - 1);
  function restart(shuffle = p?.shuffle ?? false) {
    resetPractice(key, build, shuffle);
    window.scrollTo({ top: 0 });
  }
  function toggleShuffle(e) {
    const on = e.currentTarget.checked;
    if (answeredCount && !confirm('Змінити порядок і почати тему спочатку?')) {
      e.currentTarget.checked = !on;
      return;
    }
    restart(on);
  }
  function firstUnanswered() {
    const i = p.order.findIndex((id) => p.ans[id] == null);
    setIdx(i < 0 ? total : i);
  }

  $effect(() => bindQuestionKeys({ pick, next, prev }));
</script>

<Header {title} {back} />
<main class="page">
  {#if !total}
    <section class="card block empty">
      <p>{emptyText}</p>
      <a class="btn" href={href(back)}>Назад</a>
    </section>
  {:else}
    <div class="ptools">
      <span class="small muted">
        {#if done}Завершено{:else}Питання {p.idx + 1} з {total}{/if} · правильно {rightCount}/{answeredCount}
      </span>
      <span class="grow"></span>
      {#if mode === 'topic'}
        <label class="toggle small"><input type="checkbox" checked={p.shuffle} onchange={toggleShuffle} /> Перемішати</label>
      {/if}
      {#if newOnes}
        <button class="btn ghost small" type="button" onclick={() => restart(false)}>Оновити список (+{newOnes})</button>
      {/if}
    </div>
    <div class="progress thin"><div style="width:{(Math.min(p.idx, total) / total) * 100}%"></div></div>

    {#if done}
      <section class="card block empty">
        <h2>Готово!</h2>
        <p>Правильних відповідей: <b>{rightCount}</b> з {answeredCount}{answeredCount < total ? ` (без відповіді: ${total - answeredCount})` : ''}.</p>
        <div class="navrow">
          {#if answeredCount < total}
            <button class="btn" type="button" onclick={firstUnanswered}>До пропущених</button>
          {/if}
          <button class="btn primary" type="button" onclick={() => restart()}>Почати знову</button>
        </div>
      </section>
    {:else if q}
      {#key q.id}
        <Question {q} {chosen} reveal={chosen != null} locked={chosen != null} onpick={pick} showSection={mode === 'mistakes'} />
        {#if chosen != null}
          <p class={['feedback', { ok: chosen === q.a, bad: chosen !== q.a }]} role="status">
            {chosen === q.a ? 'Правильно!' : `Неправильно. Правильна відповідь: ${q.a}.`}
          </p>
          {#if chosen !== q.a}
            <RulesPanel {q} open />
          {/if}
        {/if}
      {/key}
      <div class="navrow">
        <button class="btn" type="button" onclick={prev} disabled={p.idx === 0}>← Назад</button>
        <button class={['btn', { primary: chosen != null }]} type="button" onclick={next}>{chosen != null ? 'Далі →' : 'Пропустити →'}</button>
      </div>
    {/if}
  {/if}
</main>

<style>
  .ptools {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    flex-wrap: wrap;
    min-height: 44px;
  }
  .toggle {
    display: flex;
    align-items: center;
    gap: 0.35rem;
    min-height: 44px;
    cursor: pointer;
  }
  .progress.thin {
    height: 4px;
    margin-bottom: 1rem;
  }
  .feedback {
    margin: 0.9rem 0 0;
    padding: 0.7rem 0.9rem;
    border-radius: 10px;
    font-weight: 650;
  }
  .feedback.ok {
    background: var(--ok-soft);
    color: var(--ok);
  }
  .feedback.bad {
    background: var(--bad-soft);
    color: var(--bad);
  }
  .empty {
    text-align: center;
  }
</style>
