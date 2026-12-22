<script>
  import { openZoom } from '../lib/store.svelte.js';
  import { href } from '../lib/router.svelte.js';

  let { clauses, highlight = null, linkBase = null } = $props();

  function onclick(e) {
    const img = e.target.closest?.('img');
    if (img && img.src) {
      e.preventDefault();
      openZoom(img.src, img.alt || '');
    }
  }
</script>

<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
<div class="clauses" {onclick}>
  {#each clauses as c (c.id)}
    <section class={['clause', { hl: highlight === c.id }]} id={'c-' + c.id} data-kind={c.kind || null}>
      <div class="chtml">{@html c.html}</div>
      {#if linkBase}
        <a class="cid" href={href(linkBase + c.chapter + '/' + c.id)} title="Посилання на пункт {c.id}" aria-label="Посилання на пункт {c.id}">#</a>
      {/if}
    </section>
  {/each}
</div>

<style>
  .clause {
    display: flex;
    gap: 0.6rem;
    padding: 0.55rem 0.5rem;
    border-bottom: 1px solid var(--line);
    scroll-margin-top: 70px;
    border-radius: 6px;
  }
  .clause:last-child {
    border-bottom: 0;
  }
  .clause.hl {
    background: var(--accent-soft);
    box-shadow: inset 3px 0 0 var(--accent);
  }
  .cid {
    flex: none;
    width: 28px;
    text-align: center;
    font-weight: 700;
    color: var(--muted);
    text-decoration: none;
    opacity: 0.6;
  }
  .cid:hover {
    opacity: 1;
    color: var(--accent);
  }
  .chtml :global(b) {
    font-weight: 700;
  }
  .chtml {
    flex: 1;
    min-width: 0;
    line-height: 1.5;
    overflow-wrap: anywhere;
  }
  .chtml :global(p) {
    margin: 0 0 0.45rem;
  }
  .chtml :global(p:last-child) {
    margin-bottom: 0;
  }
  .chtml :global(ul),
  .chtml :global(ol) {
    margin: 0.2rem 0 0.45rem;
    padding-left: 1.3rem;
  }
  .chtml :global(img) {
    max-width: min(100%, 220px);
    height: auto;
    vertical-align: middle;
    cursor: zoom-in;
    background: #fff;
    border-radius: 4px;
    margin: 0.2rem 0.3rem 0.2rem 0;
  }
  .chtml :global(table) {
    border-collapse: collapse;
    display: block;
    overflow-x: auto;
    max-width: 100%;
  }
  .chtml :global(td),
  .chtml :global(th) {
    border: 1px solid var(--line);
    padding: 0.25rem 0.4rem;
    vertical-align: top;
  }
</style>
