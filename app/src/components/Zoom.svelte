<script>
  import { zoom } from '../lib/store.svelte.js';

  let scale = $state(1);
  let tx = $state(0);
  let ty = $state(0);
  const pointers = new Map();
  let startDist = 0, startScale = 1, last = null, moved = false, lastTap = 0;

  function reset() {
    scale = 1;
    tx = 0;
    ty = 0;
  }
  function close() {
    zoom.src = null;
    reset();
    pointers.clear();
  }
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

  function down(e) {
    e.currentTarget.setPointerCapture?.(e.pointerId);
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    moved = false;
    if (pointers.size === 2) {
      const [a, b] = [...pointers.values()];
      startDist = Math.hypot(a.x - b.x, a.y - b.y);
      startScale = scale;
    }
    last = { x: e.clientX, y: e.clientY };
  }
  function move(e) {
    if (!pointers.has(e.pointerId)) return;
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (pointers.size === 2) {
      const [a, b] = [...pointers.values()];
      scale = clamp((startScale * Math.hypot(a.x - b.x, a.y - b.y)) / (startDist || 1), 1, 6);
      moved = true;
    } else if (pointers.size === 1 && last) {
      const dx = e.clientX - last.x, dy = e.clientY - last.y;
      if (Math.abs(dx) + Math.abs(dy) > 3) moved = true;
      if (scale > 1) {
        tx += dx;
        ty += dy;
      }
      last = { x: e.clientX, y: e.clientY };
    }
  }
  function up(e) {
    pointers.delete(e.pointerId);
    if (pointers.size === 0 && !moved) {
      const now = Date.now();
      if (now - lastTap < 300) {
        // double tap: toggle 2.5x
        if (scale > 1) reset();
        else scale = 2.5;
        lastTap = 0;
      } else {
        lastTap = now;
      }
    }
    if (scale <= 1.01) reset();
    last = pointers.size ? [...pointers.values()][0] : null;
  }
  function wheel(e) {
    e.preventDefault();
    scale = clamp(scale * (e.deltaY < 0 ? 1.15 : 1 / 1.15), 1, 6);
    if (scale <= 1.01) reset();
  }
  function key(e) {
    if (!zoom.src) return;
    if (e.key === 'Escape') close();
    else if (e.key === '+' || e.key === '=') scale = clamp(scale * 1.25, 1, 6);
    else if (e.key === '-') {
      scale = clamp(scale / 1.25, 1, 6);
      if (scale <= 1.01) reset();
    }
  }
  function onbackdrop(e) {
    if (e.target === e.currentTarget && scale === 1) close();
  }
</script>

<svelte:window onkeydown={key} />

{#if zoom.src}
  <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
  <div class="zoom" role="dialog" tabindex="-1" aria-modal="true" aria-label="Перегляд зображення" onclick={onbackdrop} onwheel={wheel}>
    <img
      src={zoom.src}
      alt={zoom.alt}
      style="transform: translate({tx}px, {ty}px) scale({scale})"
      onpointerdown={down}
      onpointermove={move}
      onpointerup={up}
      onpointercancel={up}
      ondragstart={(e) => e.preventDefault()}
    />
    <div class="tools">
      <button type="button" class="zbtn" onclick={() => (scale = clamp(scale / 1.4, 1, 6), scale <= 1.01 && reset())} aria-label="Зменшити">−</button>
      <button type="button" class="zbtn" onclick={() => (scale = clamp(scale * 1.4, 1, 6))} aria-label="Збільшити">+</button>
      <button type="button" class="zbtn" onclick={close} aria-label="Закрити">✕</button>
    </div>
  </div>
{/if}

<style>
  .zoom {
    position: fixed;
    inset: 0;
    z-index: 100;
    display: grid;
    place-items: center;
    background: rgba(0, 0, 0, 0.92);
    overflow: hidden;
    touch-action: none;
  }
  img {
    max-width: 100vw;
    max-height: 100dvh;
    object-fit: contain;
    touch-action: none;
    user-select: none;
    -webkit-user-select: none;
    transform-origin: center;
    cursor: grab;
    background: #fff;
  }
  .tools {
    position: fixed;
    top: calc(env(safe-area-inset-top) + 10px);
    right: 10px;
    display: flex;
    gap: 8px;
  }
  .zbtn {
    width: 48px;
    height: 48px;
    border-radius: 50%;
    border: 0;
    background: rgba(255, 255, 255, 0.18);
    color: #fff;
    font-size: 1.4rem;
    cursor: pointer;
  }
  .zbtn:hover {
    background: rgba(255, 255, 255, 0.3);
  }
</style>
