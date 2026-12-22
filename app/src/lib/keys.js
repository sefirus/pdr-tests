import { zoom } from './store.svelte.js';

/** Desktop shortcuts: 1–5 pick an option, Enter/→ next, ← previous. Returns a cleanup fn. */
export function bindQuestionKeys({ pick, next, prev }) {
  const h = (e) => {
    if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || zoom.src) return;
    const t = e.target;
    if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable)) return;
    if (/^[1-9]$/.test(e.key)) {
      pick?.(Number(e.key));
      e.preventDefault();
    } else if (e.key === 'ArrowRight' || (e.key === 'Enter' && !(t && t.tagName === 'BUTTON' && !t.dataset.opt) && !(t && t.tagName === 'A'))) {
      next?.();
      e.preventDefault();
    } else if (e.key === 'ArrowLeft') {
      prev?.();
      e.preventDefault();
    }
  };
  window.addEventListener('keydown', h);
  return () => window.removeEventListener('keydown', h);
}
