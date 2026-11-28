// Walk Through Time, city page: picking a place on the map, for its coordinates: to copy, to share as a link that
// opens the map there (?at=latitude,longitude), or to open in Google Maps (a pin there, no route).
// Two ways in: the pin button (a cross in the middle of the map, the map moved under it), or a long press on a
// phone / a right click with a mouse anywhere on the map (a pin dropped there).
import { $, CITY_ID } from './util.js';
import { S } from './state.js';
import { toast } from './sheet.js';

const bar = $('pickbar'), cross = $('crosshair'), btn = $('bPick');
let mode = null, at = null, marker = null, hid = [];
const fmt = n => (+n).toFixed(5);
const xy = () => `${fmt(at.lat)}, ${fmt(at.lng)}`;
export const pickLink = (lat, lng) => `${new URL('../', location.href).href}${CITY_ID}/?at=${fmt(lat)},${fmt(lng)}`;

function show(){
  $('pickXY').textContent = xy();
  $('pickGmaps').href = `https://www.google.com/maps/search/?api=1&query=${fmt(at.lat)},${fmt(at.lng)}`;
}
function open(m, ll){
  if (!S.map) return;
  close();
  mode = m;
  // the year's bar, or a thread's cards, make way while a place is picked, and come back after
  hid = ['timebar', 'placesbar'].filter(id => !$(id).hidden);
  hid.forEach(id => { $(id).hidden = true; });
  bar.hidden = false;
  btn.setAttribute('aria-expanded', m === 'cross');
  if (m === 'cross') {
    cross.hidden = false;
    $('pickHint').textContent = 'Move the map to put the cross on a place';
    at = S.map.getCenter();
    S.map.on('move', follow);
  } else {
    at = ll;
    $('pickHint').textContent = 'The place you picked';
    marker = new maplibregl.Marker({ color: getComputedStyle(document.documentElement).getPropertyValue('--sel').trim() || '#c0392b' })
      .setLngLat(ll).addTo(S.map);
  }
  show();
}
function follow(){ at = S.map.getCenter(); show(); }
export function close(){
  if (!mode) return;
  if (mode === 'cross') S.map.off('move', follow);
  mode = null;
  marker?.remove(); marker = null;
  cross.hidden = true; bar.hidden = true;
  btn.setAttribute('aria-expanded', false);
  hid.forEach(id => { $(id).hidden = false; }); hid = [];
}

btn.onclick = () => mode === 'cross' ? close() : open('cross');
$('pickClose').onclick = close;
addEventListener('keydown', e => { if (e.key === 'Escape' && mode) close(); });
$('pickCopy').onclick = async () => {
  try { await navigator.clipboard.writeText(xy()); toast('Coordinates copied'); }
  catch (e) { prompt('Copy the coordinates', xy()); }
};
$('pickShare').onclick = async () => {
  const url = pickLink(at.lat, at.lng);
  if (navigator.share) { try { await navigator.share({ title: 'A place · Walk Through Time', url }); } catch (e) { /* closed */ } return; }
  try { await navigator.clipboard.writeText(url); toast('Link copied'); }
  catch (e) { prompt('Copy this link', url); }
};

// a long press (a finger held still for 0.6 s) or a right click: a pin there
export function watchPresses(){
  S.map.on('contextmenu', e => { e.preventDefault?.(); open('pin', e.lngLat); });
  let timer = null, start = null;
  const cancel = () => { clearTimeout(timer); timer = null; };
  S.map.on('touchstart', e => {
    if (e.originalEvent.touches.length !== 1) return cancel();
    start = e.point; const ll = e.lngLat;
    timer = setTimeout(() => { timer = null; S.pressed = Date.now(); open('pin', ll); }, 600);
  });
  S.map.on('touchmove', e => { if (timer && start && Math.hypot(e.point.x - start.x, e.point.y - start.y) > 8) cancel(); });
  S.map.on('touchend', cancel);
  S.map.on('touchcancel', cancel);
  S.map.on('movestart', e => { if (e.originalEvent) cancel(); });
}
// ?at=latitude,longitude: a shared place, its pin
export function openAt(lat, lng){
  S.map.jumpTo({ center: [lng, lat], zoom: Math.max(S.map.getZoom(), 17) });
  open('pin', new maplibregl.LngLat(lng, lat));
}
