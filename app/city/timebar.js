// Walk Through Time, city page: The year slider and Play.
import { $, ERAS, MAX_YEAR, fmt } from './util.js';
import { S } from './state.js';
import { endFast, fastYear, filterBuildings, setLand, startFast } from './map.js';

// ================= Year slider =================
// Piecewise scale: little was built before 1700, so the early centuries get a short stretch of the track.
export const SEG = [[0, 1100], [0.15, 1700], [0.45, 1850], [1, MAX_YEAR]];
export function s2y(t){ for (let i = 1; i < SEG.length; i++) if (t <= SEG[i][0]) {
  const [t0, y0] = SEG[i-1], [t1, y1] = SEG[i]; return Math.round(y0 + (t - t0) / (t1 - t0) * (y1 - y0)); } return MAX_YEAR; }
export function y2s(y){ for (let i = 1; i < SEG.length; i++) if (y <= SEG[i][1]) {
  const [t0, y0] = SEG[i-1], [t1, y1] = SEG[i]; return t0 + (y - y0) / (y1 - y0) * (t1 - t0); } return 1; }
export const yearIn = $('year');
export const curYear = () => s2y(+yearIn.value / 1000);
$('ticks').innerHTML = [1100, 1700, 1850, 1950, MAX_YEAR].map(y => `<span style="left:${(y2s(y) * 100).toFixed(1)}%">${y}</span>`).join('');
export function updateYear(){
  const Y = curYear();
  $('yearOut').textContent = +yearIn.value === 0 ? 'by ' + Y : Y;
  if (!S.map || !S.map.getLayer('b')) return;
  // dated buildings standing by the year, in the periods the legend shows; undated ones if shown
  const shown = ERAS.filter(e => !S.periodsOff.has(e[2]));
  const inPeriods = shown.length === ERAS.length ? true
    : ['any', false, ...shown.map(e => ['all', ['>=', ['get', 'y'], e[0]], ['<=', ['get', 'y'], e[1]]])];
  // (while the year moves, it is not in the filter: see startFast in map.js)
  const f = ['any', ['all', ['has', 'y'], ...(S.fast ? [] : [['<=', ['get', 'y'], Y]]), inPeriods]];
  if (S.showUnknown) f.push(['!', ['has', 'y']]);
  const key = JSON.stringify(f);
  if (!S.fast || key !== lastFilter) { lastFilter = key; filterBuildings(f); }     // (while fast, set once)
  fastYear(Y);
  if (S.landTypes && !S.fast) setLand(S.landTypes, Y);   // old railways and canals: drawn from the year they opened
  // in the Map sheet, how many have a date: "2% have a date and 34% an estimate for their area"
  const pct = n => Math.round(n / S.stats.total * 100) + '%';
  $('dated').textContent = `Of ${fmt(S.stats.total)} buildings, ${pct(S.stats.known)} have a date`
    + (S.stats.estimated ? ` and ${pct(S.stats.estimated)} an estimate for their area.` : '.');
}
yearIn.addEventListener('input', updateYear);
let lastFilter = null;
// the slider dragged: the year moves fast, as in Play, until it is let go
const letGo = () => { removeEventListener('pointerup', letGo); removeEventListener('pointercancel', letGo); endFast(); updateYear(); };

// Play: the next year is drawn only once the map has finished drawing the last one, so the slider never runs
// ahead of the buildings. A slow phone takes bigger steps instead of falling behind; the whole run lasts ~25 s.
export const PLAY_MS = 25000;
export function stopPlay(){
  const was = S.playing || S.fast;
  S.playing = null; $('play').textContent = '▶';
  if (was) { endFast(); updateYear(); }        // the year back in the filter: the still map exact
}
$('play').onclick = () => {
  if (S.playing) return stopPlay();
  if (+yearIn.value >= 1000) yearIn.value = 0;
  $('play').textContent = '❚❚';
  const run = S.playing = {};
  startFast();
  let last = performance.now();
  const step = () => {
    if (S.playing !== run) return;
    const now = performance.now(), dt = Math.min(now - last, 1500); last = now;
    yearIn.value = Math.min(1000, +yearIn.value + Math.max(1, Math.round(dt / PLAY_MS * 1000)));
    updateYear();
    if (+yearIn.value >= 1000) return stopPlay();
    let done = false;
    const next = () => { if (!done) { done = true; setTimeout(step, 40); } };
    S.map.once('idle', next);
    setTimeout(next, 1500);   // never wait for ever (tiles still loading, tab in background)
  };
  step();
};
yearIn.addEventListener('pointerdown', () => {
  if (S.playing) { S.playing = null; $('play').textContent = '▶'; }      // (the year keeps moving fast, by hand)
  startFast();
  addEventListener('pointerup', letGo); addEventListener('pointercancel', letGo);
});
