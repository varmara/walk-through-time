// Walk Through Time, city page: The sheet that slides up for layers, map options and cards; sharing a building.
import { $, CITY_ID } from './util.js';
import { S, layerClosed, layerOpen } from './state.js';
import { fstate } from './data.js';
import { unlight } from './cards.js';
import { setPlace } from './places.js';

// ================= The sheet =================
export const sheet = $('sheet');
export function openSheet(kind, title){
  S.sheetKind = kind;
  // a building's card, or a card that says how to share it (a person's, a pin's: S.share)
  $('sShare').hidden = !(kind === 'card' && (S.share || (S.selectedId != null && S.features[S.selectedId]?.properties.osm)));
  $('sTitle').textContent = title;
  ['pStories', 'pLayers', 'pMap', 'pCard'].forEach(id => $(id).hidden = true);
  $({ stories:'pStories', layers:'pLayers', map:'pMap', card:'pCard' }[kind]).hidden = false;
  sheet.hidden = false; sheet.scrollTop = 0;
  layerOpen('sheet');
  $('bStories').setAttribute('aria-expanded', kind === 'stories');
  $('bLayers').setAttribute('aria-expanded', kind === 'layers');
  $('bMap').setAttribute('aria-expanded', kind === 'map');
}
// Share a building: named buildings get a small page of their own with a preview (pipeline/s09_share.py),
// the rest a plain link to the map. The phone's share sheet where there is one, else the link is copied.
export function shareLink(p){
  const site = new URL('../', location.href).href, osm = p.osm || '';
  return p.name ? `${site}data/share/${CITY_ID}/${osm.replace('/', '-')}.html` : `${site}${CITY_ID}/?osm=${osm}`;
}
export function toast(text){ const t = $('toast'); t.textContent = text; t.hidden = false; clearTimeout(t._h); t._h = setTimeout(() => t.hidden = true, 2200); }
// a person's or a pin's card: a link to the map that opens it again (?person=…, ?pin=latitude,longitude: a pin's
// number changes from build to build, where it stands does not)
export function shareOf(kind, v){
  const site = new URL('../', location.href).href;
  return `${site}${CITY_ID}/?${kind}=${kind === 'pin' ? v : encodeURIComponent(v)}`;
}
$('sShare').onclick = async () => {
  const p = !S.share && S.features[S.selectedId]?.properties; if (!S.share && !p) return;
  const url = S.share ? S.share.url : shareLink(p), title = (S.share ? S.share.title : p.name || 'A building') + ' · Walk Through Time';
  if (navigator.share) { try { await navigator.share({ title, url }); } catch (e) { /* closed */ } return; }
  try { await navigator.clipboard.writeText(url); toast('Link copied'); }
  catch (e) { prompt('Copy this link', url); }
};
export function closeSheet(){
  sheet.hidden = true; S.sheetKind = null;
  sheet.classList.remove('tall'); sheet.style.transform = sheet.style.transition = '';
  layerClosed('sheet');
  unlight();
  $('bStories').setAttribute('aria-expanded', false);
  $('bLayers').setAttribute('aria-expanded', false);
  $('bMap').setAttribute('aria-expanded', false);
  if (S.places) { setPlace(S.places.i, false); return; }   // back to the places strip, its building still selected
  if (S.selectedId != null && S.map) { fstate(S.selectedId, { sel:false }); S.selectedId = null; }
}
$('sClose').onclick = closeSheet;
addEventListener('keydown', e => { if (e.key === 'Escape' && !sheet.hidden && !document.body.classList.contains('graph-open')) closeSheet(); });
$('bStories').onclick = () => S.sheetKind === 'stories' ? closeSheet() : openSheet('stories', 'Stories');
$('bLayers').onclick = () => S.sheetKind === 'layers' ? closeSheet() : openSheet('layers', 'Layers');
$('bMap').onclick = () => S.sheetKind === 'map' ? closeSheet() : openSheet('map', 'Map');
$('bHome').onclick = () => S.map && S.map.easeTo({ ...S.city.home, duration:900 });
$('bNorth').onclick = () => S.map && S.map.easeTo({ bearing: 0, duration: 600 });
$('bZoomIn').onclick = () => S.map && S.map.zoomIn({ duration: 300 });
$('bZoomOut').onclick = () => S.map && S.map.zoomOut({ duration: 300 });
// the needle points to north as the map turns
export const turnNeedle = () => { $('needle').style.transform = `rotate(${-S.map.getBearing()}deg)`; };

// The grip (and, on a phone, the sheet's heading): a tap makes the sheet taller or shorter; dragged up, taller;
// dragged down, the sheet follows the finger and, let go far enough or fast enough, closes
let drag = null;
const startDrag = e => {
  if (sheet.hidden || (e.pointerType === 'mouse' && e.currentTarget.id !== 'sGrip')) return;
  if (e.currentTarget.id !== 'sGrip' && e.target.closest('button, a, input')) return;
  drag = { id: e.pointerId, y: e.clientY, t: e.timeStamp, moved: false, grip: e.currentTarget.id === 'sGrip' };
  try { e.currentTarget.setPointerCapture(e.pointerId); } catch {}
};
const moveDrag = e => {
  if (!drag || e.pointerId !== drag.id) return;
  const dy = e.clientY - drag.y;
  if (!drag.moved && Math.abs(dy) < 6) return;
  drag.moved = true;
  if (dy < -30) sheet.classList.add('tall');
  sheet.style.transition = 'none';
  sheet.style.transform = dy > 0 ? `translateY(${dy}px)` : '';
};
const endDrag = (e, done) => {
  if (!drag || e.pointerId !== drag.id) return;
  const d = drag; drag = null;
  const dy = e.clientY - d.y, v = dy / Math.max(1, e.timeStamp - d.t);
  if (!d.moved) { if (done && d.grip) sheet.classList.toggle('tall'); return; }
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (done && dy > 0 && (dy > 110 || v > 0.6)) {
    sheet.style.transition = still ? 'none' : 'transform .18s ease-in';
    sheet.style.transform = 'translateY(100%)';
    setTimeout(closeSheet, still ? 0 : 180);
  } else {
    sheet.style.transition = still ? 'none' : 'transform .18s ease-out';
    sheet.style.transform = '';
  }
};
for (const el of [$('sGrip'), sheet.querySelector('.shead')]) {
  el.addEventListener('pointerdown', startDrag);
  el.addEventListener('pointermove', moveDrag);
  el.addEventListener('pointerup', e => endDrag(e, true));
  el.addEventListener('pointercancel', e => endDrag(e, false));
}
