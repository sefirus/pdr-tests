<script>
  import { route, go } from './lib/router.svelte.js';
  import { loadQuestions, db } from './lib/data.js';
  import { app, examRemaining, finishExam, mistakeIds } from './lib/store.svelte.js';
  import { load, save } from './lib/storage.js';
  import Zoom from './components/Zoom.svelte';
  import Home from './views/Home.svelte';
  import Exam from './views/Exam.svelte';
  import Result from './views/Result.svelte';
  import Topics from './views/Topics.svelte';
  import Practice from './views/Practice.svelte';
  import Rules from './views/Rules.svelte';
  import RulesChapter from './views/RulesChapter.svelte';
  import Settings from './views/Settings.svelte';

  let status = $state('loading'); // loading | ready | error
  let error = $state('');

  // Opened without a hash (fresh tab / installed app): resume where the user was.
  if (!location.hash || location.hash === '#' || location.hash === '#/') {
    const last = load('route', null);
    if (app.exam) go('/exam', { replace: true });
    else if (last && last !== '/') go(last, { replace: true });
  }

  loadQuestions()
    .then(() => (status = 'ready'))
    .catch((e) => {
      error = String(e?.message || e);
      status = 'error';
    });

  // remember the current screen
  $effect(() => {
    const p = route.path;
    const q = new URLSearchParams(route.query).toString();
    save('route', p + (q ? '?' + q : ''));
  });

  // scroll to top when the screen changes
  let lastPath = '';
  $effect(() => {
    const p = route.path;
    if (p !== lastPath && !(route.parts[0] === 'rules' && route.parts[2])) window.scrollTo({ top: 0 });
    lastPath = p;
  });

  // an exam whose time ran out while the user was elsewhere (or the tab was closed) is finalized
  $effect(() => {
    if (status !== 'ready') return;
    const check = () => {
      if (app.exam && route.parts[0] !== 'exam' && examRemaining(app.exam) <= 0) finishExam({ timeout: true });
    };
    check();
    const t = setInterval(check, 1000);
    return () => clearInterval(t);
  });

  const parts = $derived(route.parts);
  const view = $derived(parts[0] || '');
  const topic = $derived(view === 'topic' ? db.sectionById.get(parts[1]) : null);
</script>

{#if status === 'loading'}
  <div class="splash"><div class="spinner" aria-label="Завантаження"></div></div>
{:else if status === 'error'}
  <main class="page">
    <h1>Не вдалося завантажити питання</h1>
    <p class="muted">{error}</p>
    <button class="btn" type="button" onclick={() => location.reload()}>Спробувати ще раз</button>
  </main>
{:else}
  {#key route.path}
    {#if view === ''}
      <Home />
    {:else if view === 'exam'}
      <Exam />
    {:else if view === 'result'}
      <Result id={parts[1]} />
    {:else if view === 'topics'}
      <Topics />
    {:else if view === 'topic' && topic}
      <Practice
        key={'s:' + topic.id}
        title="{topic.id}. {topic.name}"
        back="/topics"
        build={() => (db.bySection.get(topic.id) || []).map((q) => q.id)}
      />
    {:else if view === 'mistakes'}
      <Practice
        key="mistakes"
        title="Мої помилки"
        mode="mistakes"
        back="/"
        emptyText="Помилок немає. Питання, на які ви відповіли неправильно (в іспиті чи тренуванні), з'являться тут."
        build={mistakeIds}
      />
    {:else if view === 'rules' && parts[1]}
      <RulesChapter n={parts[1]} clause={parts[2] || null} />
    {:else if view === 'rules'}
      <Rules />
    {:else if view === 'settings'}
      <Settings />
    {:else}
      <Home />
    {/if}
  {/key}
{/if}
<Zoom />
