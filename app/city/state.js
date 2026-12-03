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

// The phone's Back closes what is open (a card's sheet, a thread's contents, the thread) before it leaves the page:
// while any of them is open there is one history entry of the page's own ({ layer: 1 }) to come back from. Pressed,
// main.js closes the top one and, if something is still open, puts the entry back.
export function armBack(){
  // (an entry of its own already, or places opened from the graph: there Back returns to the graph)
  if (history.state && (history.state.layer || history.state.link)) return;
  if (location.hash === '#graph') return;
  history.pushState({ layer: 1 }, '', location.href);
  S.backArmed = true;
}
