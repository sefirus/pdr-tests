import { sentenceCase } from './text.js';

// ---- questions.json (loaded once at startup) ----
export const db = {
  categories: [],
  sections: [],
  sectionById: new Map(),
  questions: [],
  byId: new Map(),
  bySection: new Map(),
};

export async function loadQuestions() {
  const res = await fetch('data/questions.json');
  if (!res.ok) throw new Error('HTTP ' + res.status);
  const d = await res.json();
  db.categories = d.categories;
  db.sections = d.sections.map((s) => ({ ...s, name: sentenceCase(s.title) }));
  db.sectionById = new Map(db.sections.map((s) => [s.id, s]));
  db.questions = d.questions;
  db.byId = new Map(d.questions.map((q) => [q.id, q]));
  db.bySection = new Map(db.sections.map((s) => [s.id, []]));
  for (const q of d.questions) db.bySection.get(q.s)?.push(q);
  return db;
}

export const sectionOf = (q) => db.sectionById.get(q.s);

/** Sections available for a licence category: rules + common extras + that category's own. */
export function sectionsFor(cat) {
  return db.sections.filter((s) => s.group !== 'category' || s.category === cat);
}

export function poolFor(cat) {
  return sectionsFor(cat).flatMap((s) => db.bySection.get(s.id) || []);
}

// ---- rules.json (lazy, loaded once; null if missing) ----
let rulesPromise = null;
export let rulesData = null;

function fixHtml(html) {
  // Image paths in rules.json are relative to data/.
  return (html || '').replace(/(<img\b[^>]*?\bsrc=")(?!https?:|data:|\/)([^"]+)"/g, '$1data/$2" loading="lazy" decoding="async"');
}

export function loadRules() {
  if (!rulesPromise) {
    rulesPromise = fetch('data/rules.json')
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (!d || !Array.isArray(d.chapters)) return null;
        const clauseById = new Map();
        for (const ch of d.chapters) {
          ch.clauses = ch.clauses || [];
          for (const c of ch.clauses) {
            c.html = fixHtml(c.html);
            c.chapter = ch.n;
            // Sign/marking clause ids (ch. 33/34: "1.1", "5.20") collide with rule clause ids,
            // so every clause is also addressable as "<chapter>:<id>"; a bare id resolves to its first occurrence.
            clauseById.set(ch.n + ':' + c.id, c);
            if (!clauseById.has(c.id)) clauseById.set(c.id, c);
          }
        }
        d.chapterByN = new Map(d.chapters.map((c) => [c.n, c]));
        d.clauseById = clauseById;
        rulesData = d;
        return d;
      })
      .catch(() => null)
      .then((d) => {
        if (!d) rulesPromise = null; // allow a retry later (e.g. back online)
        return d;
      });
  }
  return rulesPromise;
}

/**
 * Rules relevant to a question.
 * Prefers specific clause ids (q.r, future) and falls back to the whole ПДР chapter of its section.
 * Returns { chapter, clauses, specific } or null when the question has no ПДР chapter.
 */
export function rulesFor(q, rules) {
  if (!rules) return null;
  if (Array.isArray(q.r) && q.r.length) {
    const clauses = q.r.map((id) => rules.clauseById.get(id)).filter(Boolean);
    if (clauses.length) return { chapter: rules.chapterByN.get(clauses[0].chapter), clauses, specific: true };
  }
  const n = sectionOf(q)?.pdr_chapter;
  if (n == null) return null;
  const chapter = rules.chapterByN.get(n);
  return chapter ? { chapter, clauses: chapter.clauses, specific: false } : null;
}

export const hasRulesChapter = (q) => (Array.isArray(q.r) && q.r.length > 0) || sectionOf(q)?.pdr_chapter != null;

export function stripHtml(html) {
  return html.replace(/<[^>]+>/g, ' ').replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&quot;/g, '"').replace(/&#39;|&apos;/g, "'").replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/\s+/g, ' ').trim();
}
