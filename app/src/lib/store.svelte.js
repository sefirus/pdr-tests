import { load, save } from './storage.js';
import { db, poolFor } from './data.js';

export const EXAM_SIZE = 20;
export const EXAM_MS = 20 * 60 * 1000;
export const EXAM_MAX_WRONG = 2;
const HISTORY_MAX = 50;
const SCHEMA = 1;

/*
 * Persisted keys (localStorage, prefix "pdr."):
 *   settings  { cat }
 *   stats     { [qid]: { l: 1|0 (last attempt correct), r: rightCount, w: wrongCount, t: timestamp } }
 *   history   [ { id, start, end, cat, qids, ans, correct, total, passed, timeout } ]  newest first, ≤ 50
 *   exam      in-progress exam { id, cat, qids, ans: (number|null)[], cur, start, dur } | null
 *   practice  { [key]: { order: qid[], idx, shuffle, ans: { [qid]: chosen } } }  key = "s:<sectionId>" | "mistakes"
 *   route     last visited hash path (restored when the app is opened without a hash)
 */
export const app = $state({
  settings: { cat: 'B', ...load('settings', {}) },
  stats: load('stats', {}),
  history: load('history', []),
  exam: load('exam', null),
  practice: load('practice', {}),
});

export function persist(...keys) {
  for (const k of keys) save(k, $state.snapshot(app[k]));
}

export function setCategory(cat) {
  app.settings.cat = cat;
  persist('settings');
}

// ---- per-question statistics ----
export function recordAnswer(qid, ok, { persistNow = true } = {}) {
  const s = app.stats[qid] || { l: 0, r: 0, w: 0, t: 0 };
  app.stats[qid] = { l: ok ? 1 : 0, r: s.r + (ok ? 1 : 0), w: s.w + (ok ? 0 : 1), t: Date.now() };
  if (persistNow) persist('stats');
}

export const isMistake = (qid) => app.stats[qid]?.l === 0;
export const everRight = (qid) => (app.stats[qid]?.r || 0) > 0;

export function mistakeIds() {
  return db.questions.filter((q) => isMistake(q.id)).map((q) => q.id);
}

// ---- random helpers ----
function rnd(n) {
  try {
    const a = new Uint32Array(1);
    crypto.getRandomValues(a);
    return a[0] % n;
  } catch {
    return Math.floor(Math.random() * n);
  }
}
export function shuffled(arr) {
  const a = arr.slice();
  for (let i = a.length - 1; i > 0; i--) {
    const j = rnd(i + 1);
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}
function sample(arr, k) {
  const a = arr.slice();
  const n = Math.min(k, a.length);
  for (let i = 0; i < n; i++) {
    const j = i + rnd(a.length - i);
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a.slice(0, n);
}

// ---- exam ----
export function startExam(cat = app.settings.cat) {
  const qids = sample(poolFor(cat), EXAM_SIZE).map((q) => q.id);
  app.exam = {
    id: Date.now().toString(36),
    cat,
    qids,
    ans: qids.map(() => null),
    cur: 0,
    start: Date.now(),
    dur: EXAM_MS,
  };
  persist('exam');
  return app.exam;
}

export const examRemaining = (exam, now = Date.now()) => exam.start + exam.dur - now;

export function finishExam({ timeout = false } = {}) {
  const e = app.exam;
  if (!e) return null;
  const end = timeout ? e.start + e.dur : Math.min(Date.now(), e.start + e.dur);
  let correct = 0;
  e.qids.forEach((qid, i) => {
    const q = db.byId.get(qid);
    const a = e.ans[i];
    if (!q) return;
    const ok = a === q.a;
    if (ok) correct++;
    // Unanswered questions count as wrong for the score, but only real attempts feed the statistics.
    if (a != null) recordAnswer(qid, ok, { persistNow: false });
  });
  const total = e.qids.length;
  const summary = {
    id: e.id,
    start: e.start,
    end,
    cat: e.cat,
    qids: e.qids.slice(),
    ans: e.ans.slice(),
    correct,
    total,
    passed: total - correct <= EXAM_MAX_WRONG,
    timeout,
  };
  app.history = [summary, ...app.history].slice(0, HISTORY_MAX);
  app.exam = null;
  persist('stats', 'history', 'exam');
  return summary;
}

// ---- practice sessions ----
export function getPractice(key, build, { shuffle = false } = {}) {
  let p = app.practice[key];
  const valid = p && Array.isArray(p.order) && p.order.length && p.order.every((id) => db.byId.has(id));
  if (!valid) {
    const ids = build();
    app.practice[key] = { order: shuffle ? shuffled(ids) : ids, idx: 0, shuffle, ans: {} };
    persist('practice');
  }
  return app.practice[key];
}

export function resetPractice(key, build, shuffle) {
  const ids = build();
  app.practice[key] = { order: shuffle ? shuffled(ids) : ids, idx: 0, shuffle, ans: {} };
  persist('practice');
  return app.practice[key];
}

// ---- export / import / reset ----
export function exportData() {
  return {
    app: 'pdr-tests',
    schema: SCHEMA,
    exported: new Date().toISOString(),
    settings: $state.snapshot(app.settings),
    stats: $state.snapshot(app.stats),
    history: $state.snapshot(app.history),
    exam: $state.snapshot(app.exam),
    practice: $state.snapshot(app.practice),
  };
}

export function importData(d) {
  if (!d || typeof d !== 'object' || d.app !== 'pdr-tests') throw new Error('Це не файл прогресу цього застосунку');
  const obj = (v) => v && typeof v === 'object' && !Array.isArray(v);
  app.settings = { cat: 'B', ...(obj(d.settings) ? d.settings : {}) };
  app.stats = obj(d.stats) ? d.stats : {};
  app.history = Array.isArray(d.history) ? d.history.slice(0, HISTORY_MAX) : [];
  app.exam = obj(d.exam) && Array.isArray(d.exam.qids) ? d.exam : null;
  app.practice = obj(d.practice) ? d.practice : {};
  persist('settings', 'stats', 'history', 'exam', 'practice');
}

export function resetAll() {
  app.stats = {};
  app.history = [];
  app.exam = null;
  app.practice = {};
  persist('stats', 'history', 'exam', 'practice');
  save('route', null);
}

// ---- image zoom overlay (not persisted) ----
export const zoom = $state({ src: null, alt: '' });
export function openZoom(src, alt = '') {
  zoom.src = src;
  zoom.alt = alt;
}
