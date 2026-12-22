<script>
  import { app, setCategory } from '../lib/store.svelte.js';
  import { db } from '../lib/data.js';
</script>

<div class="cats" role="radiogroup" aria-label="Категорія посвідчення">
  {#each db.categories as c (c.id)}
    <button class={{ on: app.settings.cat === c.id }}
      type="button"
      role="radio"
      aria-checked={app.settings.cat === c.id}
      title={c.label}
      onclick={() => setCategory(c.id)}>{c.label}</button
    >
  {/each}
</div>

<style>
  .cats {
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem;
  }
  button {
    min-height: 44px;
    padding: 0.4rem 0.8rem;
    border-radius: 999px;
    border: 2px solid var(--line);
    background: var(--card);
    color: var(--fg);
    font: inherit;
    font-weight: 600;
    cursor: pointer;
  }
  button.on {
    border-color: var(--accent);
    background: var(--accent);
    color: #fff;
  }
</style>
