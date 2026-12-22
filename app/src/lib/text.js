// Section titles are ALL CAPS in the source; show them in sentence case,
// keeping licence-category tokens (B1, C1E, Т …) as they are.
const KEEP = new Set(['A', 'B', 'C', 'D', 'E', 'T', 'BE', 'CE', 'DE', 'А', 'В', 'С', 'Т', 'Е', 'ПДР', 'ДТП', 'ТЗ']);
export function sentenceCase(s) {
  if (!s) return '';
  const out = s
    .replace(/ЩОДОКАТЕГОРІЙ/g, 'ЩОДО КАТЕГОРІЙ ')
    .replace(/[\p{L}\p{N}'’]+/gu, (w) => (KEEP.has(w) || /\d/.test(w) ? w : w.toLowerCase()))
    .replace(/\s+/g, ' ')
    .replace(/,(?=\S)/g, ', ')
    .trim();
  return out.charAt(0).toUpperCase() + out.slice(1);
}

export function plural(n, one, few, many) {
  const m10 = n % 10, m100 = n % 100;
  if (m10 === 1 && m100 !== 11) return one;
  if (m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14)) return few;
  return many;
}

export function fmtTime(ms) {
  const s = Math.max(0, Math.round(ms / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

export function fmtDate(ts) {
  try {
    return new Date(ts).toLocaleString('uk-UA', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
  } catch {
    return new Date(ts).toISOString().slice(0, 16).replace('T', ' ');
  }
}
