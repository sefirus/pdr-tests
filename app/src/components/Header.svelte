<script>
  import { href } from '../lib/router.svelte.js';
  let { title = '', back = null, children } = $props();
</script>

<header class="bar">
  {#if back}
    <a class="iconbtn" href={href(back)} aria-label="Назад">
      <svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true"><path d="M15.5 4.5 8 12l7.5 7.5" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
    </a>
  {/if}
  <h1>{title}</h1>
  <div class="bar-extra">{@render children?.()}</div>
</header>

<style>
  .bar {
    position: sticky;
    top: 0;
    z-index: 20;
    display: flex;
    align-items: center;
    gap: 0.25rem;
    min-height: 56px;
    padding: env(safe-area-inset-top) 0.5rem 0 0.5rem;
    background: var(--bar-bg);
    border-bottom: 1px solid var(--line);
    backdrop-filter: saturate(1.4) blur(10px);
    -webkit-backdrop-filter: saturate(1.4) blur(10px);
  }
  h1 {
    flex: 1;
    min-width: 0;
    margin: 0 0.5rem;
    font-size: 1.1rem;
    font-weight: 650;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .bar-extra {
    display: flex;
    align-items: center;
    gap: 0.25rem;
  }
</style>
