<script>
  import Header from '../components/Header.svelte';
  import { app, everRight, isMistake } from '../lib/store.svelte.js';
  import { db, sectionsFor } from '../lib/data.js';
  import { href } from '../lib/router.svelte.js';

  const cat = $derived(db.categories.find((c) => c.id === app.settings.cat));
  const groups = $derived.by(() => {
    const secs = sectionsFor(app.settings.cat).map((s) => {
      const qs = db.bySection.get(s.id) || [];
      const p = app.practice['s:' + s.id];
      return {
        s,
        total: qs.length,
        done: qs.filter((q) => everRight(q.id)).length,
        bad: qs.filter((q) => isMistake(q.id)).length,
        resume: p && p.idx > 0 && p.idx < p.order.length ? p.idx + 1 : 0,
      };
    });
    return [
      { title: 'Правила дорожнього руху (розділи 1–34)', items: secs.filter((x) => x.s.group === 'pdr') },
      { title: 'Додаткові теми', items: secs.filter((x) => x.s.group === 'extra') },
      { title: `Питання для категорії ${cat?.label ?? ''}`, items: secs.filter((x) => x.s.group === 'category') },
    ];
  });
</script>

<Header title="Теми" back="/" />
<main class="page">
  {#each groups as g (g.title)}
    {#if g.items.length}
      <h2 class="h-sm group">{g.title}</h2>
      <ul class="list">
        {#each g.items as x (x.s.id)}
          <li>
            <a class="topic" href={href('/topic/' + x.s.id)}>
              <span class="tnum">{x.s.id}</span>
              <span class="tbody">
                <span class="tname">{x.s.name}</span>
                <span class="tmeta">
                  <span class="mini-progress"><span style="width:{x.total ? (x.done / x.total) * 100 : 0}%"></span></span>
                  <span class="small muted">{x.done}/{x.total}</span>
                  {#if x.bad}<span class="small bad-t">· помилок {x.bad}</span>{/if}
                  {#if x.resume}<span class="small accent-t">· продовжити з {x.resume}</span>{/if}
                </span>
              </span>
            </a>
          </li>
        {/each}
      </ul>
    {/if}
  {/each}
</main>

<style>
  .group {
    margin-top: 1.4rem;
  }
  .group:first-child {
    margin-top: 0.4rem;
  }
  .topic {
    display: flex;
    gap: 0.7rem;
    align-items: flex-start;
    padding: 0.75rem 0.8rem;
    min-height: 56px;
    color: var(--fg);
    text-decoration: none;
  }
  .topic:hover {
    background: var(--hover);
  }
  .tnum {
    flex: none;
    min-width: 2.4rem;
    font-weight: 700;
    color: var(--accent);
    font-variant-numeric: tabular-nums;
  }
  .tbody {
    flex: 1;
    min-width: 0;
    display: flex;
    flex-direction: column;
    gap: 0.35rem;
  }
  .tname {
    line-height: 1.35;
  }
  .tmeta {
    display: flex;
    align-items: center;
    gap: 0.4rem;
    flex-wrap: wrap;
  }
  .mini-progress {
    width: 80px;
    height: 6px;
    border-radius: 3px;
    background: var(--chip);
    overflow: hidden;
  }
  .mini-progress span {
    display: block;
    height: 100%;
    background: var(--ok);
  }
</style>
