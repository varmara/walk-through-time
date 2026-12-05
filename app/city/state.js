// Walk Through Time, city page: What the page knows and shows, shared by every module: S.data (the index), S.features, S.map, S.active (ticked layers)…
// One object, so that any module can read and change it (an imported variable cannot be reassigned).
export const S = {
  city: null,            // cities/<city>.json
  boot: null,            // what the map starts from, written into the page by the build (pipeline/pages.py): the city's settings, the tiles' and the ground's, the files' versions
  data: null,            // data/<city>.json: the index (what the map draws), areas; the layers and pins come with its second part
  features: [],          // one per building: { properties, full } (full: its card file has been merged in)
  map: null,             // the MapLibre map
  stats: null,           // { total, known, estimated }
  hist: null,            // buildings per year, for the count under the slider
  layers: [],            // layer metadata (from the index's second part: empty until it is in, moreIn)
  loadMore: null,        // asks for the index's second part now (main.js), if it has not been asked for
  moreIn: false,         // the index's second part (layers, pins, names, people…) has been merged in
  groups: new Map(),     // group key -> { key, title, count, items, layer }
  active: new Set(),     // ticked group keys
  entitiesAt: {},        // building index -> [{name, bs}] for people and stories with several places
  selectedId: null,      // the building whose card is open
  sheetKind: null,       // what the sheet shows: layers, map or card
  litOn: null,           // the building lit up while its plaque is open
  places: null,          // { name, bs, i }: the set of places shown in the strip
  pins: {},              // marker key -> maplibregl.Marker, for the places strip
  playing: null,         // Play running
  showUnknown: true,     // buildings with no date shown
  rulersOff: new Set(),  // rulers tracks (monarchs…) turned off beside a thread's stories: the Map sheet
  periodsOff: new Set(), // periods (their labels) hidden from the map: the Map sheet's legend
  cardFiles: {},         // card file number -> Promise
  osmIds: null,          // OpenStreetMap id of every building, loaded for links that name one
};

// The phone's Back closes what is open (a card's sheet, a thread's contents, the thread) before it leaves the page.
// Each layer, and each card of a thread, come to by a tap, adds one history entry ({ layer: n }) at that moment: Chrome on Android skips entries a
// page adds without a tap, so none is ever added while Back is handled (main.js closes the popped layers). A layer
// closed by its own button leaves its entry, marked closed: the next layer opened takes it over, and Back past it
// goes on to the one below.
S.backStack = [];        // [{ name, open, k }], entry j is history state { layer: j + 1 }; k: a card's number in the thread
export function layerOpen(name){
  const st = S.backStack;
  if (location.hash === '#graph') return;
  if (!st.length && history.state && history.state.link) return;   // places opened from the graph: Back returns to it
  if (st.some(x => x.name === name && x.open)) return;
  const top = st[st.length - 1];
  if (top && !top.open) { top.name = name; top.open = true; return; }
  st.push({ name, open: true });
  tapped = 0;
  history.pushState({ layer: st.length }, '', location.href);
}
// A card of the open thread come to by the reader (an arrow, a swipe, a pin, a row of the contents): an entry of its
// own, so Back goes to the card before. Not while Back itself is moving the cards (S.backTo: the card it goes to).
export function layerCard(k){
  const st = S.backStack, top = st[st.length - 1];
  if (S.backTo != null || location.hash === '#graph' || !st.some(x => x.name === 'places' && x.open)) return;
  if (top && !top.open) { Object.assign(top, { name: 'card', k, open: true }); return; }
  if (!top || (top.name !== 'card' && top.name !== 'places')) return;   // (a sheet over the thread: not a card's turn)
  // Chrome lets each tap (not a swipe) add one entry that Back stops at; one added without a tap since the last is
  // skipped by Back. So a card come to by swiping, with no tap since the last entry, takes over the top card's entry:
  // a run of swipes is one step back.
  if (!tappedNow()) { if (top.name === 'card') top.k = k; return; }
  tapped = 0;
  st.push({ name: 'card', k, open: true });
  history.pushState({ layer: st.length }, '', location.href);
}
// A tap or a key since the last entry added, and lately (Chrome's own mark of a tap lasts a few seconds). A click
// is the tap: a fast swipe can end in pointerup with no click, and Chrome does not count it.
let tapped = 0;
const tappedNow = () => tapped && performance.now() - tapped < 4000;
for (const ev of ['click', 'keydown']) addEventListener(ev, () => { tapped = performance.now(); }, true);
// a swipe of the cards that the page moved itself (places.js): it ends in pointerup, which Chrome counts as a tap
export function tapNow(){ tapped = performance.now(); }
export function layerClosed(name){
  const e = [...S.backStack].reverse().find(x => x.name === name && x.open);
  if (e) e.open = false;
}
