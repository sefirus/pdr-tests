<script>
  import Header from '../components/Header.svelte';
  import Question from '../components/Question.svelte';
  import { app, persist, startExam, finishExam, examRemaining, EXAM_SIZE, EXAM_MAX_WRONG } from '../lib/store.svelte.js';
  import { db } from '../lib/data.js';
  import { go } from '../lib/router.svelte.js';
  import { fmtTime } from '../lib/text.js';
  import { bindQuestionKeys } from '../lib/keys.js';

  let now = $state(Date.now());
  const exam = $derived(app.exam);
  const remaining = $derived(exam ? examRemaining(exam, now) : 0);
  const q = $derived(exam ? db.byId.get(exam.qids[exam.cur]) : null);
  const answered = $derived(exam ? exam.ans.filter((a) => a != null).length : 0);
  const cat = $derived(db.categories.find((c) => c.id === (exam?.cat || app.settings.cat)));
  let strip = $state();

  function finish(timeout = false) {
    const s = finishExam({ timeout });
    if (s) go('/result/' + s.id, { replace: true });
  }

  $effect(() => {
    if (!exam) return;
    const tick = () => {
      now = Date.now();
      if (app.exam && examRemaining(app.exam, now) <= 0) finish(true);
    };
    tick();
    const t = setInterval(tick, 500);
    return () => clearInterval(t);
  });

  function setCur(i) {
    if (!exam || i < 0 || i >= exam.qids.length) return;
    exam.cur = i;
    persist('exam');
    window.scrollTo({ top: 0 });
  }
  function pick(n) {
    if (!exam || !q || n < 1 || n > q.o.length) return;
    exam.ans[exam.cur] = n;
    persist('exam');
  }
  function next() {
    if (!exam) return;
    if (exam.cur < exam.qids.length - 1) setCur(exam.cur + 1);
    else {
      const firstOpen = exam.ans.findIndex((a) => a == null);
      if (firstOpen >= 0) setCur(firstOpen);
    }
  }
  const prev = () => exam && setCur(exam.cur - 1);

  function askFinish() {
    const left = exam.qids.length - answered;
    const msg = left ? `Без відповіді: ${left}. Вони будуть зараховані як помилки. Завершити іспит?` : 'Завершити іспит?';
    if (confirm(msg)) finish(false);
  }

  $effect(() => bindQuestionKeys({ pick, next, prev }));

  // keep the current number visible in the strip
  $effect(() => {
    const i = exam?.cur;
    if (i == null || !strip) return;
    strip.children[i]?.scrollIntoView({ block: 'nearest', inline: 'center' });
  });
</script>

{#if !exam}
  <Header title="Іспит" back="/" />
  <main class="page">
    <section class="card block intro">
      <h2>Екзаменаційний варіант</h2>
      <ul>
        <li>{EXAM_SIZE} випадкових питань з усіх тем для категорії <b>{cat?.label}</b></li>
        <li>20 хвилин на відповіді</li>
        <li>Іспит складено, якщо помилок не більше {EXAM_MAX_WRONG}</li>
        <li>Питання без відповіді зараховуються як помилки</li>
      </ul>
      <button class="btn primary wide" type="button" onclick={() => startExam()}>Почати</button>
    </section>
  </main>
{:else}
  <Header title="Іспит · {exam.cat}" back="/">
    <span class={['timer', { low: remaining < 60000 }]} aria-live="off" title="Залишилось часу">{fmtTime(remaining)}</span>
  </Header>
  <div class="strip-wrap">
    <div class="strip" bind:this={strip} role="tablist" aria-label="Питання">
      {#each exam.qids as qid, i (qid)}
        <button class={{ cur: i === exam.cur, done: exam.ans[i] != null }}
          type="button"
          role="tab"
          aria-selected={i === exam.cur}
          onclick={() => setCur(i)}>{i + 1}</button
        >
      {/each}
    </div>
  </div>
  <main class="page">
    {#if q}
      {#key q.id}
        <Question {q} chosen={exam.ans[exam.cur]} onpick={pick} label="Питання {exam.cur + 1} з {exam.qids.length}" />
      {/key}
    {/if}
    <div class="navrow">
      <button class="btn" type="button" onclick={prev} disabled={exam.cur === 0}>← Назад</button>
      {#if answered === exam.qids.length}
        <button class="btn primary" type="button" onclick={() => finish(false)}>Завершити</button>
      {:else}
        <button class="btn primary" type="button" onclick={next}>Далі →</button>
      {/if}
    </div>
    <div class="finish-row">
      <span class="muted small">Відповіли: {answered} / {exam.qids.length}</span>
      {#if answered < exam.qids.length}
        <button class="btn ghost small" type="button" onclick={askFinish}>Завершити іспит</button>
      {/if}
    </div>
  </main>
{/if}

<style>
  .intro ul {
    padding-left: 1.2rem;
    line-height: 1.6;
  }
  .intro h2 {
    margin-top: 0;
  }
  .timer {
    font-variant-numeric: tabular-nums;
    font-weight: 700;
    font-size: 1.1rem;
    padding: 0.3rem 0.7rem;
    border-radius: 999px;
    background: var(--chip);
  }
  .timer.low {
    background: var(--bad);
    color: #fff;
  }
  .strip-wrap {
    position: sticky;
    top: calc(56px + env(safe-area-inset-top));
    z-index: 15;
    background: var(--bar-bg);
    border-bottom: 1px solid var(--line);
    backdrop-filter: blur(10px);
    -webkit-backdrop-filter: blur(10px);
  }
  .strip {
    display: flex;
    gap: 6px;
    overflow-x: auto;
    padding: 8px 10px;
    max-width: 760px;
    margin: 0 auto;
    scrollbar-width: none;
  }
  .strip::-webkit-scrollbar {
    display: none;
  }
  .strip button {
    flex: none;
    width: 40px;
    height: 40px;
    border-radius: 10px;
    border: 2px solid var(--line);
    background: var(--card);
    color: var(--fg);
    font: inherit;
    font-weight: 650;
    font-variant-numeric: tabular-nums;
    cursor: pointer;
  }
  .strip button.done {
    background: var(--chip);
    border-color: var(--chip);
  }
  .strip button.cur {
    border-color: var(--accent);
    background: var(--accent);
    color: #fff;
  }
  .finish-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
    margin-top: 1rem;
  }
</style>
