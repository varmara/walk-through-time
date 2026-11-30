// Walk Through Time, city page: Rulers: who reigned when, for the strips beside a thread chapter's stories. The
// sums here are those of pipeline/rulers.py (the share pages use them there); tests/test_rulers.py runs both on the
// same chapters. No page code in this file, so a test can run it alone.
//
// A track is a list of rulers [{ name, spans: [[1066, 1087]], note?, gap? }]; a span's end is null for one still
// reigning. A reign runs from its first year up to, not including, the year the next began.
const DASH = '–';
// where a reign ends: one still going runs to the end of this year
const endOf = (b, now) => b == null ? now + 1 : b;
// the index in the list of the ruler of year y, or -1: one who began that year takes it (the last listed, if
// several: 1483 is Richard III's, not Edward IV's, who reigned until April); else the one whose reign covers it
export function rulerOf(list, y, now = new Date().getFullYear()){
  let began = -1;
  list.forEach((r, i) => { if (r.spans.some(([a]) => a === y)) began = i; });
  if (began >= 0) return began;
  return list.findIndex(r => r.spans.some(([a, b]) => a <= y && y < endOf(b, now)));
}
// "1461–1470, 1471–1483"; one year alone "1483"; still reigning "2022–"
export const spansText = r => r.spans.map(([a, b]) => a === b ? `${a}` : `${a}${DASH}${b ?? ''}`).join(', ');
// the year a story is placed at, or null when it has no plain year: its date as the list shows it ('' when it has
// none) must be a year (c. 1200 is), not a century, a decade or a span; the thread's own year (the build's) comes first
export function cardYear(date, y){
  const d = String(date || '').trim();
  if (d && !/^(?:c\.\s*)?\d{3,4}$/.test(d)) return null;
  if (Number.isFinite(y)) return Math.trunc(y);
  const m = /\d{3,4}/.exec(d);
  return m ? +m[0] : null;
}
// the years a chapter's title ends with ("The Civil War, 1642–1651" -> [1642, 1651]), or null (BC years too)
export function titleYears(title){
  const m = /^(.*),\s+([^,]*\d[^,]*)$/.exec(title || '');
  if (!m || m[2].includes('BC')) return null;
  const ys = [...m[2].matchAll(/\b\d{3,4}\b/g)].map(x => +x[0]);
  return ys.length ? [Math.min(...ys), Math.max(...ys)] : null;
}
// The chapter's stories (years: one for each, in the order listed: a year, or null) as rows, or null when none has
// a ruler:
//   { ruler: i, cards: [..] }    a ruler's stories (i in the list; a gap, as the Commonwealth, is a pale row)
//   { rulers: [i, ..] }          rulers with no story, between two rows, or before the first or after the last when
//                                they reigned in the years the chapter covers
//   { cards: [..] }              stories with no plain year, where they come
// Consecutive stories of one ruler are one row; one with no year splits it.
export function groupCards(list, years, title, now = new Date().getFullYear()){
  const who = years.map(y => y == null ? -1 : rulerOf(list, y, now));
  if (who.every(w => w < 0)) return null;
  const ys = years.filter((y, k) => who[k] >= 0);
  let lo = Math.min(...ys), hi = Math.max(...ys);
  const t = titleYears(title);
  if (t) { lo = Math.min(lo, t[0]); hi = Math.max(hi, t[1]); }
  const reigned = r => r.spans.some(([a, b]) => a <= hi && lo < (b == null ? now + 1 : Math.max(b, a + 1)));
  const rows = [], range = (a, b) => Array.from({ length: Math.max(0, b - a) }, (_, i) => a + i);
  let last = null;
  who.forEach((w, k) => {
    const row = rows[rows.length - 1];
    if (w < 0) {
      if (row && row.ruler == null && row.cards) row.cards.push(k); else rows.push({ cards: [k] });
    } else if (row && row.ruler === w) row.cards.push(k);
    else {
      // rulers passed over since the last row; before the first, only those who reigned in the chapter's years
      const skipped = last == null ? range(0, w).filter(i => reigned(list[i])) : range(last + 1, w);
      if (skipped.length) rows.push({ rulers: skipped });
      rows.push({ ruler: w, cards: [k] });
      last = w;
    }
  });
  const after = range(last + 1, list.length).filter(i => reigned(list[i]));
  if (after.length) rows.push({ rulers: after });
  return rows;
}
