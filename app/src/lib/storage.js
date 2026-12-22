// localStorage wrapper: never throws; the app keeps working (in memory) if storage is unavailable.
const PREFIX = 'pdr.';
let available = true;
try {
  const k = PREFIX + '__t';
  localStorage.setItem(k, '1');
  localStorage.removeItem(k);
} catch {
  available = false;
}
export const storageAvailable = () => available;

export function load(key, fallback) {
  if (!available) return fallback;
  try {
    const raw = localStorage.getItem(PREFIX + key);
    return raw == null ? fallback : JSON.parse(raw);
  } catch {
    return fallback;
  }
}

export function save(key, value) {
  if (!available) return false;
  try {
    if (value === undefined || value === null) localStorage.removeItem(PREFIX + key);
    else localStorage.setItem(PREFIX + key, JSON.stringify(value));
    return true;
  } catch {
    return false;
  }
}
