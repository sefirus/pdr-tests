<script>
  import Header from '../components/Header.svelte';
  import CategoryPicker from '../components/CategoryPicker.svelte';
  import { app, exportData, importData, resetAll } from '../lib/store.svelte.js';
  import { storageAvailable } from '../lib/storage.js';
  import { db } from '../lib/data.js';

  let msg = $state('');
  let fileInput;

  function doExport() {
    const blob = new Blob([JSON.stringify(exportData())], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `pdr-progress-${new Date().toISOString().slice(0, 10)}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    msg = 'Файл прогресу збережено.';
  }
  async function doImport(e) {
    const f = e.currentTarget.files?.[0];
    e.currentTarget.value = '';
    if (!f) return;
    try {
      const d = JSON.parse(await f.text());
      if (!confirm('Замінити поточний прогрес даними з файлу?')) return;
      importData(d);
      msg = 'Прогрес відновлено з файлу.';
    } catch (err) {
      msg = 'Не вдалося імпортувати: ' + (err?.message || err);
    }
  }
  function doReset() {
    if (!confirm('Видалити весь прогрес: статистику, помилки, історію іспитів і незавершені сесії?')) return;
    resetAll();
    msg = 'Прогрес скинуто.';
  }
  const answered = $derived(Object.keys(app.stats).length);
</script>

<Header title="Налаштування" back="/" />
<main class="page">
  <section class="card block">
    <h2 class="h-sm">Категорія посвідчення</h2>
    <CategoryPicker />
  </section>

  <section class="card block">
    <h2 class="h-sm">Прогрес</h2>
    <p class="small muted">
      Питань із відповідями: {answered} з {db.questions.length} · іспитів в історії: {app.history.length}.
      Прогрес зберігається лише в цьому браузері.
    </p>
    {#if !storageAvailable()}
      <p class="small bad-t">Сховище браузера недоступне — прогрес не збережеться після закриття сторінки. Використовуйте експорт.</p>
    {/if}
    <div class="btns">
      <button class="btn" type="button" onclick={doExport}>Експорт у файл</button>
      <button class="btn" type="button" onclick={() => fileInput.click()}>Імпорт з файлу</button>
      <input bind:this={fileInput} type="file" accept="application/json,.json" hidden onchange={doImport} />
      <button class="btn danger" type="button" onclick={doReset}>Скинути прогрес</button>
    </div>
    {#if msg}<p class="small" role="status">{msg}</p>{/if}
  </section>

  <section class="card block">
    <h2 class="h-sm">Про застосунок</h2>
    <p class="small muted">
      Екзаменаційні питання ГСЦ МВС ({db.questions.length} питань). Працює без інтернету після першого
      завантаження; зображення кешуються під час перегляду. Клавіші: 1–5 — вибір відповіді, Enter/→ — далі, ← — назад.
    </p>
  </section>
</main>

<style>
  .btns {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
  }
</style>
