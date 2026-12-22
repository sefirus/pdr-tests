<script>
  import { openZoom } from '../lib/store.svelte.js';
  import { sectionOf } from '../lib/data.js';

  /**
   * q        question object
   * chosen   1-based option the user picked (or null)
   * reveal   show correct/wrong highlighting
   * locked   disable choosing
   * onpick   (n) => void
   */
  let { q, chosen = null, reveal = false, locked = false, onpick, label = '', showSection = false } = $props();

  const section = $derived(sectionOf(q));

  function cls(n) {
    const c = [];
    if (chosen === n) c.push('chosen');
    if (reveal && n === q.a) c.push('correct');
    if (reveal && chosen === n && n !== q.a) c.push('wrong');
    return c.join(' ');
  }
</script>

<article class="q">
  {#if label || showSection}
    <div class="q-meta">
      {#if label}<span class="q-label">{label}</span>{/if}
      {#if showSection && section}<span class="q-sec">{section.id}. {section.name}</span>{/if}
    </div>
  {/if}
  {#if q.img?.length}
    <div class={['q-imgs', { two: q.img.length > 1 }]}>
      {#each q.img as name (name)}
        <button class="q-img" type="button" onclick={() => openZoom('data/img/' + name)} aria-label="Збільшити зображення">
          <img src={'data/img/' + name} alt="Ілюстрація до питання" loading="lazy" decoding="async" />
          <span class="zoom-hint" aria-hidden="true">
            <svg viewBox="0 0 24 24" width="18" height="18"><circle cx="10.5" cy="10.5" r="6" fill="none" stroke="currentColor" stroke-width="2.2"/><path d="M15 15l5 5M10.5 7.5v6M7.5 10.5h6" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>
          </span>
        </button>
      {/each}
    </div>
  {/if}
  <p class="q-text">{q.t}</p>
  <ol class="opts">
    {#each q.o.map((t, i) => [t, i + 1]) as [opt, n] (n)}
      <li>
        <button type="button" class="opt {cls(n)}" data-opt={n} disabled={locked} aria-pressed={chosen === n} onclick={() => onpick?.(n)}>
          <span class="num">{n}</span>
          <span class="otext">{opt}</span>
          {#if reveal && n === q.a}<span class="mark" aria-label="правильна відповідь">✓</span>{:else if reveal && chosen === n}<span class="mark" aria-label="ваша відповідь">✗</span>{/if}
        </button>
      </li>
    {/each}
  </ol>
</article>

<style>
  .q-meta {
    display: flex;
    flex-wrap: wrap;
    gap: 0.25rem 0.75rem;
    font-size: 0.85rem;
    color: var(--muted);
    margin-bottom: 0.5rem;
  }
  .q-label {
    font-weight: 600;
  }
  .q-imgs {
    display: grid;
    gap: 0.5rem;
    margin-bottom: 0.75rem;
  }
  @media (min-width: 640px) {
    .q-imgs.two {
      grid-template-columns: 1fr 1fr;
    }
  }
  .q-img {
    position: relative;
    display: block;
    padding: 0;
    border: 0;
    background: var(--img-bg);
    border-radius: 10px;
    overflow: hidden;
    cursor: zoom-in;
    width: 100%;
    min-height: 120px;
  }
  .q-img img {
    display: block;
    width: 100%;
    height: auto;
    max-height: 60vh;
    object-fit: contain;
  }
  .zoom-hint {
    position: absolute;
    right: 6px;
    bottom: 6px;
    display: grid;
    place-items: center;
    width: 30px;
    height: 30px;
    border-radius: 50%;
    background: rgba(0, 0, 0, 0.55);
    color: #fff;
  }
  .q-text {
    font-size: 1.08rem;
    line-height: 1.45;
    font-weight: 550;
    margin: 0 0 0.9rem;
  }
  .opts {
    list-style: none;
    padding: 0;
    margin: 0;
    display: grid;
    gap: 0.5rem;
  }
  .opt {
    display: flex;
    align-items: flex-start;
    gap: 0.7rem;
    width: 100%;
    min-height: 52px;
    padding: 0.7rem 0.8rem;
    text-align: left;
    font: inherit;
    line-height: 1.4;
    color: var(--fg);
    background: var(--card);
    border: 2px solid var(--line);
    border-radius: 12px;
    cursor: pointer;
    transition: border-color 0.12s, background 0.12s;
  }
  .opt:not(:disabled):hover {
    border-color: var(--accent);
  }
  .opt:disabled {
    cursor: default;
    opacity: 1;
  }
  .num {
    flex: none;
    display: grid;
    place-items: center;
    width: 28px;
    height: 28px;
    border-radius: 50%;
    background: var(--chip);
    font-weight: 700;
    font-size: 0.9rem;
  }
  .otext {
    flex: 1;
    padding-top: 2px;
  }
  .mark {
    flex: none;
    font-weight: 800;
    font-size: 1.1rem;
    padding-top: 1px;
  }
  .opt.chosen {
    border-color: var(--accent);
    background: var(--accent-soft);
  }
  .opt.chosen .num {
    background: var(--accent);
    color: #fff;
  }
  .opt.correct {
    border-color: var(--ok);
    background: var(--ok-soft);
  }
  .opt.correct .num {
    background: var(--ok);
    color: #fff;
  }
  .opt.wrong {
    border-color: var(--bad);
    background: var(--bad-soft);
  }
  .opt.wrong .num {
    background: var(--bad);
    color: #fff;
  }
</style>
