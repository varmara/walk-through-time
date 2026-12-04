// Walk Through Time, city page: The map: MapLibre layers for buildings (coloured by era), roads, water, parks, areas and pins.
import { AREA_TYPES, BASICS, CITY_ID, ERAS, FADE, LAND, PIN_LAYERS, mix, store, tok } from './util.js';
import { S } from './state.js';
import { bsrc, conf, marksBuildings, ver } from './data.js';
import { turnNeedle } from './sheet.js';
import { selectBuilding, showArea, showBasic, showLand, showPin, showRoute } from './cards.js';
import { drawPins } from './places.js';

export function isDark(){
  const t = document.documentElement.dataset.theme;
  return t === 'dark' || (t !== 'light' && matchMedia('(prefers-color-scheme: dark)').matches);
}

// ================= Map =================
// the buildings with something to read: a story of their own (the index's "near" list) or a pin on them
let toldIds = null;
export function toldList(){
  if (!toldIds && S.data?.near) toldIds = [...new Set([...S.data.near.map(n => n[0]),
    ...(S.data.pins?.features || []).map(f => f.properties.on).filter(i => typeof i === 'number')])];
  return toldIds || [];
}
const told = () => ['in', ['id'], ['literal', toldList()]];
// their hatching: fine diagonal ink lines with clear gaps, laid on their roofs (the era colour shows between); closer
// lines when zoomed out, where the buildings are small (drawn at twice the size, for sharp lines on phones)
const HATCH = { hatch:[8, 1.2], 'hatch-fine':[4, 0.9], 'hatch-finest':[3, 0.8] };      // spacing and line width, in screen pixels
function hatch(){
  for (const [id, [n, w]] of Object.entries(HATCH)) {
    const c = document.createElement('canvas'); c.width = c.height = n * 2;
    const g = c.getContext('2d'); g.scale(2, 2);
    g.strokeStyle = tok(isDark() ? '--bg' : '--ink'); g.globalAlpha = isDark() ? 0.8 : 0.6; g.lineWidth = w;   // dark lines: the buildings are light in both themes
    for (const o of [-n, 0, n]) { g.beginPath(); g.moveTo(o, n); g.lineTo(o + n, 0); g.stroke(); }
    const img = g.getImageData(0, 0, n * 2, n * 2);
    if (S.map.hasImage(id)) S.map.updateImage(id, img); else S.map.addImage(id, img, { pixelRatio:2 });
  }
}
let bFilter = null;
function hatchFilter(){ return bFilter ? ['all', bFilter, told()] : told(); }
// era colour by year, faded towards the background by how precise the date is (as colourFor)
export function eraColour(){
  const step = t => ['step', ['get', 'y'], mix(ERAS[0][3], tok('--bg'), t), ...ERAS.slice(1).flatMap(e => [e[0], mix(e[3], tok('--bg'), t)])];
  return ['case', ['!', ['has', 'y']], ['case', told(), tok('--told'), tok('--unknown')],
    ['match', ['coalesce', ['get', 'f'], 'exact'], ...['approx', 'century', 'area'].flatMap(f => [f, step(FADE[f])]), step(0)]];
}
export function buildingColour(){
  return ['case', GONE, tok('--bg'), colourOf()];      // (not built yet, while the year moves: the ground's colour)
}
function colourOf(){
  const base = ['case', ['boolean', ['feature-state', 'sel'], false], tok('--sel'),
    ['boolean', ['feature-state', 'hl'], false], tok('--hl'), eraColour()];
  if (S.places) return ['case', ['boolean', ['feature-state', 'sel'], false], tok('--sel'),
    ['boolean', ['feature-state', 'hl'], false], tok('--hl'), tok('--ghost')];   // only this person's places stand out
  const keys = [...S.active].filter(marksBuildings);
  if (!keys.length) return base;
  // in a ticked layer: marked by markLayers (the layers a building is in are in the index, not in the tiles, so a
  // story edited does not change the city's tiles)
  const inLayer = ['boolean', ['feature-state', 'on'], false];
  // in a ticked layer: era colour when dated, a strong neutral when not (plain grey would vanish into the faded rest)
  return ['case', ['boolean', ['feature-state', 'sel'], false], tok('--sel'),
    ['boolean', ['feature-state', 'hl'], false], tok('--hl'),
    inLayer, ['case', ['has', 'y'], eraColour(), tok('--marked')], tok('--ghost')];
}
// the buildings in the ticked layers: feature-state "on" (kept by the map for tiles that load later)
let marked = new Set();
function markLayers(){
  const keys = [...S.active].filter(marksBuildings), now = new Set();
  if (keys.length) {
    // (from the index itself: S.features makes a building only when asked for one)
    S.inLayers = S.inLayers || (S.data.index ? Object.entries(S.data.index.props).flatMap(([i, p]) => p.L ? [[+i, p.L]] : [])
      : S.features.flatMap((f, i) => f.properties.L ? [[i, f.properties.L]] : []));
    for (const [i, L] of S.inLayers) if (keys.some(k => L.includes(',' + k + ','))) now.add(i);
  }
  const src = bsrc();
  for (const i of marked) if (!now.has(i)) S.map.setFeatureState({ ...src, id: i }, { on:false });
  for (const i of now) if (!marked.has(i)) S.map.setFeatureState({ ...src, id: i }, { on:true });
  marked = now;
}
// Play, and the slider dragged: the year moves on many times a second. A change of the buildings' filter makes
// the map rebuild every tile it has (on a desktop, half a second or more a step: the animation twitched), so then
// the year is not in the filter: each building the year passes is marked "gone" (its own state, which rebuilds
// nothing), flattened and painted the ground's colour, and its hatching hidden. When Play stops or the slider is
// let go, the year goes back into the filter, once, and the marks are cleared: the still map is exactly as before.
// The buildings with a year are read from the tiles already here (about a third have one, dates or estimates for
// their area: too many to list in the index), again when more tiles come in.
export const GONE = ['boolean', ['feature-state', 'gone'], false];
let dated = [], gone = new Set(), fastY = null, recount = null;
function readDated(){
  const seen = new Map();
  for (const f of S.map.querySourceFeatures(bsrc().source, bsrc().sourceLayer ? { sourceLayer: bsrc().sourceLayer } : {}))
    if (f.id != null && f.properties.y != null) seen.set(f.id, f.properties.y);
  dated = [...seen];
}
function markGone(){
  const src = bsrc();
  for (const [id, y] of dated) {
    const g = y > fastY;
    if (g !== gone.has(id)) { S.map.setFeatureState({ ...src, id }, { gone: g }); g ? gone.add(id) : gone.delete(id); }
  }
}
const tilesIn = e => {
  if (!S.fast || e.sourceId !== bsrc().source || !e.tile) return;
  clearTimeout(recount); recount = setTimeout(() => { if (S.fast) { readDated(); markGone(); } }, 150);
};
export function startFast(){
  if (S.fast || !S.map || !S.map.getLayer('b')) return;
  S.fast = true;
  readDated();
  S.map.on('sourcedata', tilesIn);
  S.map.setLayoutProperty('told', 'visibility', 'none');
}
export function fastYear(Y){ if (S.fast) { fastY = Y; markGone(); } }
export function endFast(){
  if (!S.fast) return;
  S.fast = false; clearTimeout(recount);
  S.map.off('sourcedata', tilesIn);
  const src = bsrc();
  for (const id of gone) S.map.setFeatureState({ ...src, id }, { gone: false });
  gone.clear(); dated = []; fastY = null;
  S.map.setLayoutProperty('told', 'visibility', S.places ? 'none' : 'visible');
}

// the buildings' colours, and which year's are shown (always raised, in 3D, at every zoom)
export function paintBuildings(){
  if (!S.map || !S.map.getLayer('b')) return;
  markLayers();
  S.map.setPaintProperty('b', 'fill-extrusion-color', buildingColour());
  hatch();
  S.map.setFilter('told', hatchFilter());
  S.map.setLayoutProperty('told', 'visibility', S.places || S.fast ? 'none' : 'visible');   // only the open set's places stand out
}
export function filterBuildings(f){
  bFilter = f;
  if (S.map.getLayer('b')) { S.map.setFilter('b', f); S.map.setFilter('told', hatchFilter()); }
}
export const pinColour = () => ['match', ['get', 'layer'], ...PIN_LAYERS.flatMap(L => [L, tok('--p-' + L)]), tok('--marked')];
export const basicColour = () => ['match', ['get', 't'], ...BASICS.flatMap(k => [k, tok('--b-' + k)]), tok('--muted')];
export const landColour = () => ['match', ['get', 't'], ...LAND.flatMap(t => [t, tok('--l-' + t)]), tok('--muted')];
export const natureColour = () => ['match', ['get', 't'], ...AREA_TYPES.flatMap(t => [t, tok('--n-' + t)]), tok('--n-reserve')];

export function drawMap(){
  return new Promise(resolve => {
    const b = S.city.bbox;
    S.map = new maplibregl.Map({
      container:'map', ...S.city.home, maxPitch:75,
      // drawn at no more than twice the page's pixels: a phone with a 3x screen drew 2.25 times as many for little
      // to see, and its first view came 0.3-1.4 s later (measured on a phone-sized test)
      pixelRatio: Math.min(window.devicePixelRatio || 1, 2),
      // room around the city, so a phone can zoom out to the whole city and its surroundings (zoom 10)
      maxBounds:[[b.w - 0.15, b.s - 0.12], [b.e + 0.15, b.n + 0.12]],
      minZoom:10,                  // the whole city; the tiles start at zoom 10
      attributionControl:false,
      style:{ version:8, sources:{}, layers:[{ id:'bg', type:'background', paint:{ 'background-color': tok('--bg') } }],
        light:{ anchor:'map', position:[1.4, 210, 35], intensity: isDark() ? 0.35 : 0.45 } }
    });
    S.map.addControl(new maplibregl.AttributionControl({ compact:true, customAttribution:
      '© <a href="https://www.openstreetmap.org/copyright" target="_blank">OpenStreetMap</a> contributors · Historic England (OGL) · Natural England (OGL) · Wikidata (CC0) · Wikipedia (CC BY-SA)'
      + (conf('ground') ? ' · Ground: ' + conf('ground').credit + ' (OGL)' : '') }), 'bottom-right');

    // a tile that could not be fetched (no connection, or the page left while it loaded) is fetched again when
    // it is next in view: not an error of the page's. Anything else is reported as the map would
    S.map.on('error', e => {
      const err = e && e.error, tile = e && (e.tile || e.sourceId);
      if (tile && err && /Failed to fetch|NetworkError|AbortError|Load failed/i.test(String(err.message || err.name || err))) return;
      console.error(err || e);
    });
    S.map.on('load', () => {
      S.map.addSource('osm', { type:'raster', tiles:['https://tile.openstreetmap.org/{z}/{x}/{y}.png'], tileSize:256, maxzoom:19 });
      S.map.addLayer({ id:'osm', type:'raster', source:'osm', layout:{ visibility:'none' }, paint:{ 'raster-opacity':0.75, 'raster-saturation':-0.6 } });
      const key = store.get('mtKey'); if (key) addNls(key);
      // the city's tiles (outlines of buildings, roads, water, parks), or the old single file's GeoJSON
      const T = conf('tiles'), tileUrl = T && new URL(`../data/${CITY_ID}/tiles/{z}/{x}/{y}.pbf?v=${ver('tiles')}`, location.href).href
        .replace(/^https?:/, window.DecompressionStream ? 'gzt:' : location.protocol).replace('%7Bz%7D', '{z}').replace('%7Bx%7D', '{x}').replace('%7By%7D', '{y}');
      const src = (name, extra = {}) => T ? { source:'city', 'source-layer':name, ...extra } : { source:name, ...extra };
      if (T) S.map.addSource('city', { type:'vector', tiles:[tileUrl], minzoom:T.minzoom, maxzoom:T.maxzoom });
      else ['parks', 'water', 'roads'].forEach(k => S.map.addSource(k, { type:'geojson', data:S.data[k] }));
      S.map.addLayer({ id:'parks', type:'fill', ...src('parks'), paint:{ 'fill-color':tok('--park') } });
      S.map.addLayer({ id:'water', type:'fill', ...src('water'), filter:['==', ['geometry-type'], 'Polygon'], paint:{ 'fill-color':tok('--water') } });
      S.map.addLayer({ id:'waterline', type:'line', ...src('water'), filter:['==', ['geometry-type'], 'LineString'],
        paint:{ 'line-color':tok('--water'), 'line-width':['interpolate', ['linear'], ['zoom'], 13, 2, 17, 10] } });
      S.map.addLayer({ id:'roads', type:'line', ...src('roads'), layout:{ 'line-cap':'round', 'line-join':'round' },
        paint:{ 'line-color':tok('--road'), 'line-width':['interpolate', ['linear'], ['zoom'], 13, ['match', ['get','k'], 'major', 1.5, 0.4], 18, ['match', ['get','k'], 'major', 14, 3]] } });
      addGround();

      if (T) addLand(src);
      // areas (nature, conservation): from the tiles, or the older data file's GeoJSON
      const areasIn = T && (S.boot || S.data.areas);         // (a page with its own start-up settings is of a build that has them)
      const areaSrc = areasIn ? src('areas') : { source:'nature' };
      if (!areasIn) S.map.addSource('nature', { type:'geojson', data: S.data.nature || { type:'FeatureCollection', features:[] } });
      S.map.addLayer({ id:'nature-fill', type:'fill', ...areaSrc, layout:{ visibility:'none' },
        paint:{ 'fill-color':natureColour(), 'fill-opacity':0.32 } });
      S.map.addLayer({ id:'nature-line', type:'line', ...areaSrc, layout:{ visibility:'none' },
        paint:{ 'line-color':natureColour(), 'line-width':2, 'line-dasharray':[2, 1] } });

      // walking routes: from the tiles, or the older data file's GeoJSON
      const routesIn = T && (S.boot || Array.isArray(S.data.routes));
      const routeSrc = routesIn ? src('routes') : { source:'routes' };
      if (!routesIn) S.map.addSource('routes', { type:'geojson', data: S.data.routes || { type:'FeatureCollection', features:[] } });
      S.map.addLayer({ id:'routes', type:'line', ...routeSrc, layout:{ visibility:'none', 'line-cap':'round', 'line-join':'round' },
        paint:{ 'line-color':tok('--route'), 'line-width':['interpolate', ['linear'], ['zoom'], 11, 2, 17, 5], 'line-dasharray':[1.6, 1.2] } });

      if (!T) S.map.addSource('b', { type:'geojson', data:{ type:'FeatureCollection', features: S.features } });
      S.map.addLayer({ id:'b', type:'fill-extrusion', ...(T ? { source:'city', 'source-layer':'b' } : { source:'b' }), paint:{
        'fill-extrusion-color':buildingColour(),
        'fill-extrusion-height':['case', GONE, 0, ['get', 'h']], 'fill-extrusion-base':['case', GONE, 0, ['coalesce', ['get', 'base'], 0]], 'fill-extrusion-opacity':0.95,
        'fill-extrusion-vertical-gradient':true } });
      // the hatching on the roofs of buildings with something to read: a thin see-through slab just above the roof
      hatch();
      S.map.addLayer({ id:'told', type:'fill-extrusion', ...(T ? { source:'city', 'source-layer':'b' } : { source:'b' }), filter:told(),
        paint:{ 'fill-extrusion-pattern':['step', ['zoom'], 'hatch-finest', 15, 'hatch-fine', 16, 'hatch'], 'fill-extrusion-base':['+', ['get', 'h'], 0.05],
          'fill-extrusion-height':['+', ['get', 'h'], 0.25], 'fill-extrusion-opacity':1 } });

      S.map.addSource('storypins', { type:'geojson', data: S.data?.pins || { type:'FeatureCollection', features:[] } });
      // a pin whose place is not known exactly (", approximate" in its note): a pale halo of its radius in metres,
      // drawn on the ground under the buildings; 'approx' holds the open story set's, 'storypins-halo' a ticked layer's
      const mPx = 1 / (156543.03 * Math.cos(S.map.getCenter().lat * Math.PI / 180));     // pixels per metre at zoom 0
      const halo = colour => ({ 'circle-radius':['interpolate', ['exponential', 2], ['zoom'],
          8, ['*', ['get', 'approx'], mPx * 256], 22, ['*', ['get', 'approx'], mPx * 4194304]],
        'circle-color':colour, 'circle-opacity':0.16, 'circle-stroke-color':colour, 'circle-stroke-opacity':0.6,
        'circle-stroke-width':1, 'circle-pitch-alignment':'map', 'circle-pitch-scale':'map' });
      S.map.addSource('approx', { type:'geojson', data:{ type:'FeatureCollection', features:[] } });
      S.map.addLayer({ id:'approx', type:'circle', source:'approx', paint:halo(tok('--hl')) }, 'b');
      S.map.addLayer({ id:'storypins-halo', type:'circle', source:'storypins', filter:['has', 'approx'],
        layout:{ visibility:'none' }, paint:halo(pinColour()) }, 'b');
      S.map.addLayer({ id:'storypins', type:'circle', source:'storypins', layout:{ visibility:'none' }, paint:{
        'circle-radius':['interpolate', ['linear'], ['zoom'], 13, 4, 18, 9], 'circle-color':pinColour(),
        'circle-stroke-color':tok('--on-strong'), 'circle-stroke-width':2, 'circle-pitch-alignment':'map' } });
      // toilets, drinking water and benches: close up only (the tiles have them from zoom 14)
      const basicSrc = T ? src('basics') : { source:'basics' };
      if (!T) S.map.addSource('basics', { type:'geojson', data: S.data.basics || { type:'FeatureCollection', features:[] } });
      S.map.addLayer({ id:'basics', type:'circle', ...basicSrc, minzoom:15, layout:{ visibility:'none' }, paint:{
        'circle-radius':['interpolate', ['linear'], ['zoom'], 15, 3.5, 19, 8], 'circle-color':basicColour(),
        'circle-stroke-color':tok('--on-strong'), 'circle-stroke-width':1.5, 'circle-pitch-alignment':'map' } });
      S.map.addSource('places', { type:'geojson', data:{ type:'FeatureCollection', features:[] },
        cluster:true, clusterRadius:44, clusterMaxZoom:18,
        // a joined pin shows the stories' numbers in it, first to last
        clusterProperties:{ lo:['min', ['get', 'n']], hi:['max', ['get', 'n']],
          // (the numbers in the joined pin, as "3,20,")
          ns:[['concat', ['accumulated'], ['get', 'ns']], ['concat', ['to-string', ['get', 'n']], ',']] } });
      // invisible layer: keeps the clustered source loaded so the HTML pins can read it
      S.map.addLayer({ id:'places-probe', type:'circle', source:'places', paint:{ 'circle-radius':1, 'circle-opacity':0 } });
      S.map.on('moveend', drawPins); S.map.on('sourcedata', e => { if (e.sourceId === 'places' && e.isSourceLoaded) drawPins(); });

      S.map.on('click', e => {
        if (!S.features.length) return;                // (the map can be drawn before the index is in)
        if (S.pressed && Date.now() - S.pressed < 900) return;    // a long press picked a place (pick.js), not a tap
        if (e.originalEvent && e.originalEvent.target.closest('.pin')) return;
        const pinHit = S.map.getLayoutProperty('storypins', 'visibility') === 'visible'
          && S.map.queryRenderedFeatures([[e.point.x - 8, e.point.y - 8], [e.point.x + 8, e.point.y + 8]], { layers:['storypins'] })[0];
        if (pinHit) return showPin(pinHit.properties);
        const near = (id, r) => S.map.getLayoutProperty(id, 'visibility') === 'visible'
          && S.map.queryRenderedFeatures([[e.point.x - r, e.point.y - r], [e.point.x + r, e.point.y + r]], { layers:[id] })[0];
        const basic = near('basics', 8);
        if (basic) return showBasic(basic.properties);
        const route = near('routes', 6);
        if (route) return showRoute(route.properties.i);
        const land = S.map.getLayer('land-pt') && ['land-pt', 'land-open', 'land-gone', 'land-line', 'land-under']
          .map(id => near(id, 7)).find(Boolean);
        if (land) return showLand(land.properties);
        const hit = S.map.queryRenderedFeatures(e.point, { layers:['b'] })[0];
        if (hit) return selectBuilding(hit.id, [e.lngLat.lng, e.lngLat.lat], hit.properties);
        const area = S.map.getLayer('nature-fill') && S.map.getLayoutProperty('nature-fill', 'visibility') === 'visible'
          && S.map.queryRenderedFeatures(e.point, { layers:['nature-fill'] })[0];
        if (area) return showArea((S.data.areas && S.data.areas[area.properties.i]) || area.properties);   // some areas are only in the tiles
        const ground = S.map.getLayer('land-fill') && S.map.getLayoutProperty('land-fill', 'visibility') === 'visible'
          && S.map.queryRenderedFeatures(e.point, { layers:['land-fill'] })[0];
        if (ground) showLand(ground.properties);
      });
      // start the credits folded behind their (i) button: on a phone they would cover the map
      document.querySelector('.maplibregl-ctrl-attrib')?.classList.remove('maplibregl-compact-show');
      S.map.on('rotate', turnNeedle); turnNeedle();
      S.map.on('mouseenter', 'b', () => S.map.getCanvas().style.cursor = 'pointer');
      S.map.on('mouseleave', 'b', () => S.map.getCanvas().style.cursor = '');
      resolve();
    });
  });
}

export function addNls(key){
  if (S.map.getLayer('nls')) S.map.removeLayer('nls');
  if (S.map.getSource('nls')) S.map.removeSource('nls');
  S.map.addSource('nls', { type:'raster', url:`https://api.maptiler.com/tiles/uk-osgb10k1888/tiles.json?key=${encodeURIComponent(key)}`, tileSize:256 });
  S.map.addLayer({ id:'nls', type:'raster', source:'nls', layout:{ visibility:'none' }, paint:{ 'raster-opacity':0.85 } }, S.map.getLayer('parks') ? 'parks' : undefined);
}

// ================= the land: brooks, woods, old railways and canals, historic sites… (pipeline/s06_land.py) =========
// One tile layer, drawn as several map layers: areas, their edges, lines, culverted brooks (dotted), points close up,
// and the old railways and canals twice: solid in the years they were in use, dashed once closed (setLand).
const LINES = ['rail', 'canal'];
const LAND_BASE = {
  'land-fill': ['==', ['geometry-type'], 'Polygon'],
  'land-edge': ['==', ['geometry-type'], 'Polygon'],
  'land-line': ['all', ['==', ['geometry-type'], 'LineString'], ['!', ['in', ['get', 't'], ['literal', LINES]]], ['!', ['has', 'u']]],
  'land-under': ['all', ['==', ['geometry-type'], 'LineString'], ['has', 'u']],
  'land-open': ['all', ['==', ['geometry-type'], 'LineString'], ['in', ['get', 't'], ['literal', LINES]]],
  'land-gone': ['all', ['==', ['geometry-type'], 'LineString'], ['in', ['get', 't'], ['literal', LINES]]],
  'land-pt': ['==', ['geometry-type'], 'Point'],
};
function addLand(src){
  const width = (a, b) => ['interpolate', ['linear'], ['zoom'], 11, a, 17, b];
  const hidden = { visibility:'none' };
  S.map.addLayer({ id:'land-fill', type:'fill', ...src('land'), layout:hidden, paint:{ 'fill-color':landColour(),
    'fill-opacity':['match', ['get', 't'], 'wood', 0.42, 'pond', 0.6, 'oldsite', 0.22, 0.32] } });
  S.map.addLayer({ id:'land-edge', type:'line', ...src('land'), layout:hidden, paint:{ 'line-color':landColour(),
    'line-width':['match', ['get', 't'], 'oldsite', 1.8, 0.8], 'line-opacity':0.8 } });
  S.map.addLayer({ id:'land-line', type:'line', ...src('land'), layout:{ ...hidden, 'line-cap':'round', 'line-join':'round' },
    paint:{ 'line-color':landColour(), 'line-width':['interpolate', ['linear'], ['zoom'],
      11, ['match', ['get', 't'], 'brook', 1, 1.5], 17, ['match', ['get', 't'], 'brook', 3.5, 4]] } });
  S.map.addLayer({ id:'land-under', type:'line', ...src('land'), layout:{ ...hidden, 'line-cap':'round' },
    paint:{ 'line-color':landColour(), 'line-width':width(1, 3), 'line-dasharray':[0.4, 2] } });
  S.map.addLayer({ id:'land-gone', type:'line', ...src('land'), layout:hidden,
    paint:{ 'line-color':landColour(), 'line-width':width(2, 5), 'line-dasharray':[2, 1.4] } });
  S.map.addLayer({ id:'land-open', type:'line', ...src('land'), layout:{ ...hidden, 'line-cap':'round', 'line-join':'round' },
    paint:{ 'line-color':landColour(), 'line-width':width(2.5, 6) } });
  S.map.addLayer({ id:'land-pt', type:'circle', ...src('land'), minzoom:13, layout:hidden, paint:{
    'circle-radius':['interpolate', ['linear'], ['zoom'], 13, 3, 18, 7], 'circle-color':landColour(),
    'circle-stroke-color':tok('--on-strong'), 'circle-stroke-width':1.5, 'circle-pitch-alignment':'map' } });
}
// the ticked kinds, and the year on the slider: a railway or canal is drawn from the year it opened, solid until
// it closed and dashed after (one with no closing year: dashed, as it is gone now)
export function setLand(types, Y){
  if (!S.map || !S.map.getLayer('land-fill')) return;
  const opened = ['any', ['!', ['has', 'y0']], ['<=', ['get', 'y0'], Y]];
  const inUse = ['all', ['has', 'y1'], ['>', ['get', 'y1'], Y]];
  const when = { 'land-open': ['all', opened, inUse], 'land-gone': ['all', opened, ['!', inUse]] };
  for (const [id, base] of Object.entries(LAND_BASE)) {
    S.map.setLayoutProperty(id, 'visibility', types.length ? 'visible' : 'none');
    S.map.setFilter(id, ['all', base, ['in', ['get', 't'], ['literal', types.length ? types : ['none']]], when[id] || true]);
  }
}

// ================= the ground: hills from the Environment Agency's survey (pipeline/s09_ground.py) =================
// One source raises the map (terrain) and shades it (hillshade). MapLibre advises two, for crisper shading; but the
// second asked for many finer tiles of its own: one source halved the hills' downloads (1.3-1.6 MB to 0.7 MB on a
// short visit), the shading only softer seen across the whole city, the same close up.
function addGround(){
  const G = conf('ground');
  if (!G) return;
  const url = new URL(`../data/${CITY_ID}/ground/{z}/{x}/{y}.${G.ext}?v=${ver('ground')}`, location.href).href
    .replace('%7Bz%7D', '{z}').replace('%7Bx%7D', '{x}').replace('%7By%7D', '{y}');
  const dem = { type:'raster-dem', tiles:[url], tileSize:G.tileSize || 256, encoding:G.encoding || 'terrarium',
    minzoom:G.minzoom, maxzoom:G.maxzoom, bounds:G.bounds };
  S.map.addSource('ground', dem);
  const dark = isDark();
  // light: dark brown shadows; dark: the shadows drawn whitish, as dark shading cannot be seen on a dark map
  S.map.addLayer({ id:'hillshade', type:'hillshade', source:'ground', paint:{
    'hillshade-exaggeration':['interpolate', ['linear'], ['zoom'], 11, 0.75, 16, 0.5],
    'hillshade-shadow-color': dark ? 'rgba(255,250,240,0.55)' : 'rgba(45,30,15,0.62)',
    'hillshade-highlight-color': dark ? 'rgba(0,0,0,0)' : 'rgba(255,255,255,0.3)',
    'hillshade-accent-color': dark ? 'rgba(255,250,240,0.28)' : 'rgba(45,30,15,0.32)',
    'hillshade-illumination-direction':315 } });
  setHills(store.get('hills') !== 'off');
}
// The ground's height at a point, in metres, read from the hills' own tiles at their finest zoom (0 with the hills
// off, or off the survey). The map knows a height only where it has drawn the ground close up: flying from the whole
// city to a place on a hill it took the ground there as 0 m, and the place landed well above the middle of the view
const groundTiles = new Map();
const groundUrl = key => new URL(`../data/${CITY_ID}/ground/${key}.${conf('ground').ext}?v=${ver('ground')}`, location.href);
const tileOf = (lon, lat, z) => { const n = 2 ** z; return [(lon + 180) / 360 * n, (1 - Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360)) / Math.PI) / 2 * n]; };
export async function groundAt([lon, lat]){
  const G = conf('ground');
  if (!G || !S.map?.getTerrain()) return 0;
  const z = G.maxzoom, size = G.tileSize || 256, [fx, fy] = tileOf(lon, lat, z);
  const x = Math.floor(fx), y = Math.floor(fy), key = `${z}/${x}/${y}`;
  if (!groundTiles.has(key)) {
    if (groundTiles.size > 64) groundTiles.delete(groundTiles.keys().next().value);
    groundTiles.set(key, fetch(groundUrl(key))
      .then(r => r.ok ? r.blob() : null)
      .then(b => b && createImageBitmap(b, { colorSpaceConversion:'none', premultiplyAlpha:'none' })).then(img => {
        if (!img) return null;
        const c = document.createElement('canvas'); c.width = c.height = size;
        const g = c.getContext('2d', { colorSpace:'srgb', willReadFrequently: true }); g.drawImage(img, 0, 0, size, size);
        return g.getImageData(0, 0, size, size).data;
      }).catch(() => null));
  }
  const px = await groundTiles.get(key);
  if (!px) return 0;
  const i = (Math.min(size - 1, Math.floor((fy - y) * size)) * size + Math.min(size - 1, Math.floor((fx - x) * size))) * 4;
  // (terrarium: red, green and blue make the height, 32768 m below sea level at 0)
  return G.encoding === 'mapbox' ? -10000 + (px[i] * 65536 + px[i + 1] * 256 + px[i + 2]) * 0.1
    : px[i] * 256 + px[i + 1] + px[i + 2] / 256 - 32768;
}
export function setHills(on){
  if (!S.map || !S.map.getSource('ground')) return;
  S.map.setTerrain(on ? { source:'ground', exaggeration:1 } : null);
  S.map.setLayoutProperty('hillshade', 'visibility', on ? 'visible' : 'none');
}

