# Walk Through Time

Explore cities building by building: when each one was built, what stood there before, and the stories behind them.

Live site: https://varmara.github.io/walk-through-time/

## Cities

| City | Page | Status |
|---|---|---|
| Nottingham | [`nottingham/`](nottingham/) | Greater Nottingham and its satellite towns (Long Eaton, Ilkeston, Eastwood, Hucknall, Calverton, Bingham, Cotgrave, Keyworth, Ruddington) in 3D on the real ground, coloured by construction year |

## How it works

```
open data ──► pipeline/ (Python, numbered steps) ──► data/<city>.json ──► <city>/index.html (MapLibre)
```

| Step | What it does |
|---|---|
| `s00_fetch_osm` | Buildings, roads, water, parks and named places from OpenStreetMap |
| `s00_fetch_land` | The land's other shapes from OpenStreetMap, in a second, lighter request over the same squares: brooks and springs, woods, disused railways and lost canals, historic sites, cemeteries, allotments and orchards |
| `s00_fetch_heritage` | Listed buildings and scheduled monuments from Historic England |
| `s00_fetch_plaques` | Commemorative plaques (Open Plaques, public domain), as published with locations by the councils that do (Nottingham City Council), and plaques mapped in OpenStreetMap |
| `s00_fetch_nature` | Nature Reserves, SSSIs and ancient woodland from Natural England; other nature reserves from OpenStreetMap; Local Wildlife Sites from the council that publishes them |
| `s00_fetch_councils` | The boundaries of the councils the map covers (ONS), and the local heritage lists of those that publish one |
| `s01_buildings` | Building outlines and heights, the base map, named places matched to buildings |
| `s02_listing` | Listed-building points matched to outlines |
| `s02_listing_dates` | Dates of listed buildings from Wikipedia's ward and parish lists (written from the Historic England entries) |
| `s03_wikidata` | Names, dates, architects, photos and Wikipedia links from Wikidata |
| `s04_curated` | Hand-written stories (Markdown in `stories/<city>/`) checked against Wikipedia and placed on buildings |
| `s05_dates` | One year per building with its precision (exact, approximate, century) and source; keeps every date that disagrees with it |
| `s06_people` | The People layer: hand-written entries, commemorative plaques (each a pin linked both ways with its building), well-known residents from Wikipedia and architects from Wikidata, with who each person was from their Wikipedia article |
| `s06_land` | Those shapes sorted into layers (with ponds from the main download), and the years each old railway or canal opened and closed: from `stories/<city>/old-lines.md`, then Wikidata, then OpenStreetMap |
| `s06_layers` | Every other layer resolved to its buildings: story layers, rule layers (`pipeline/layers.py`) and areas |
| `s04_residents` | Well-known residents: people tied to the city in Wikidata whose Wikipedia article names a house number and street here, matched to the building by its OpenStreetMap address |
| `s06_photos` | Photos from Wikimedia Commons (many imported from Geograph): a current photo where Wikidata has none, and up to six old photographs per building, one per decade, never older than the building |
| `s06_names` | What each building is called, by every naming rule in one place: its name, who uses it today, its other names, the then-and-now title for landmarks, and the address or street for buildings with no name. Checked against `tests/expected/<city>-names.md` before publishing |
| `s06_summaries` | One to three sentences per named or listed building: the start of its Wikipedia article, or written only from facts in the data (use and street, date, listing, architect). Also the article's lead photo (free files only) for buildings with no Wikidata image, used last, after a geotagged Commons photo |
| `s07_package` | Gathers everything the page shows, and writes the data report `data/<city>-report.md` |
| `s09_ground` | The shape of the ground for the map's hills: the Environment Agency's 2 m laser-survey ground model (LIDAR Composite DTM, OGL), as elevation tiles; and how much taller to draw each building on a slope so its uphill side is not buried |
| `s10_tiles` | Writes what the page loads: vector tiles (`data/<city>/tiles/`, made with [tippecanoe](https://github.com/felt/tippecanoe)), a small index of every building (`data/<city>.json`, and `data/<city>-more.json`, what the map draws without, fetched once the map's first view is in) and card files of 250 buildings loaded when a card opens (`data/<city>/cards/`), each thread's and place's own cards in one small file loaded when it opens (`data/<city>/sets/`), OpenStreetMap ids in 64 small parts for shared links (`data/<city>/osm/`); copies in the ground's tiles (`data/<city>/ground/`) |
| `s11_changes` | Lists what changed since the last build (`data/<city>-changes.md`): buildings renamed, re-dated or re-listed, and outlines that came or went. The thing to look over after the twice-yearly refresh |
| `s08_graph` | Writes `data/<city>-graph.json` for the graph, opened over the map (`<city>/#graph`; laid out here by `pipeline/graph_layout.mjs`): people and story themes linked to places by checked stories |

A GitHub Actions workflow (`.github/workflows/build-data.yml`) runs the pipeline twice a year
(1 January and 1 July), whenever the pipeline, stories or city settings change, and on demand from the
**Actions** tab. After the checks in `tests/` pass, it publishes the site to the `site` branch, which GitHub
Pages serves: the page's files from `main` plus the built data, as a single commit replaced each time. So `main`
holds only code and stories and does not grow with every build, and a change to the page alone (`app/`,
`app/templates/`, `sw.js`) is published in about a minute without rebuilding. The last build's intermediate files are
kept on the `work` branch, so a step can be run again on a computer without downloading everything:
`tools/fetch-built.sh` fetches both the data and the work files.

Downloading OpenStreetMap takes most of an hour, so the last download is kept, compressed, on the `downloads` branch.
Runs triggered by a change reuse it, as long as the city's area and the download query are unchanged, and finish in a
few minutes. The twice-yearly runs, and manual runs with **refresh** ticked, download everything again and replace it.
Answers from the other web services (Wikipedia, Wikidata, Commons, Historic England, Natural England, Council Tax)
are saved too, in the Actions cache, and a build triggered by a change reuses them, asking only for what is new.
It also starts at the earliest step whose code changed (a story change starts at `s04_curated`), reusing the last
build's intermediate files (`pipeline/plan.py`). Changes to shared modules (`common.py`, `web.py`, `geo.py`, `names.py`, `texts.py`), `run.py`, the workflow or a city's settings
run every step. The twice-yearly and **refresh** runs start from nothing.

```
cities/<id>.json          city settings: area (polygon and bounding box) and starting view
stories/<id>/             hand-written story layers and corrections for the city (Markdown; see CONTRIBUTING.md)
tests/                    checks run before every publish
tools/fetch-built.sh      fetch the last build's data and work files, to work on a computer
app/theme.css             every colour, font and shadow (the look: change it here)
app/city/*.js             the shared city page, as modules: cards.js (one card layout for buildings, areas and
                          plaques), map.js, panels.js (Layers and Map sheets), places.js, timebar.js, data.js,
                          state.js (what every module shares), util.js, main.js (start-up, links, the graph's
                          opening), graph.js (the graph over the map, loaded the first time it opens),
                          graphlayout.js (the graph's layout, shared with the build), rulers.js (who reigned when,
                          beside a thread's stories; pipeline/rulers.py is its twin)
app/city.css              the city page's layout
app/graph.css             the graph's layout (read inside its shadow root, so it reaches only the graph)
sw.js                     keeps what the map has loaded on the phone: repeat visits load little, and streets
                          already seen work offline
app/templates/            the landing page and each city's map page (graph.html only sends old links to the
                          graph over the map); pipeline/pages.py writes them from the city settings, with the
                          version of app/ and lib/ that their files carry (?v=): run it again after changing
                          app/ to see the change locally
lib/                      MapLibre GL JS (BSD-3-Clause), d3 (ISC)
```

### How a building's year is chosen

- **Sources:** OpenStreetMap `start_date` on the building outline; a year given in a story, checked against its
  Wikipedia article; and Wikidata inception (`P571`) of the item linked to the building by its OpenStreetMap tag or
  its Historic England list entry (`P1216`).
- **Precision:** *exact* (one year), *approximate* (circa, a decade, a short range) or *century*. Less precise dates
  are drawn paler; buildings with no date are grey.
- **Order of trust:** OpenStreetMap and Wikipedia dates come first, the more precise one winning (OpenStreetMap first
  when equally precise, as its date is tagged on the outline itself). Wikidata is used only when neither has a date,
  because its item often describes an institution, such as a theatre company or a museum, rather than the building.
- **Disagreements:** when sources give dates that cannot both be right (their ranges do not overlap), the card shows
  all of them with their sources. They often describe different moments, such as a founding and a rebuilding.

### Layers

Story layers are hand-written, and every entry is checked against its sources: Wikipedia articles or Historic England
list entries. Which sources may be used, and how: [SOURCES.md](SOURCES.md). The People layer combines hand-written entries, every commemorative plaque in the area, and every
architect recorded in Wikidata, sorted by type of person. Rule layers are
built from open data: listed buildings by grade, buildings on scheduled monuments, and pubs. Nature areas are drawn on
the ground by type. On the page, layers are ticked in one sheet behind the Layers button, in any combination. See [CONTRIBUTING.md](CONTRIBUTING.md)
to add one.

## Adding a city

1. Add `cities/<id>.json` with the city's bounding box and starting view, and the councils whose land it covers
   (`councils`, by ONS code: the build reports any council in the area that is missing). Council map services
   go under `sources`, by kind (`wildlife`, `plaques`, `localList`), each naming its publisher and credit; a
   council with none of a kind is covered by the national sources (Historic England, Natural England, Open
   Plaques and OpenStreetMap). `cities/nottingham.json` is an example with four councils.
2. Optionally add `stories/<id>/` with story layers (Markdown; see CONTRIBUTING.md).
3. In the settings' `page`, say what the city's pages say in search results (`description`), when shared
   (`share`) and on the landing page (`tagline`). The pages themselves, and the city's row on the landing page,
   are written from `app/templates/` when the site is published.

The workflow builds the new city's data on the next push.

## Acknowledgements

The pipeline structure, the checks on stories and the rule layers follow
[Amsterdam, building by building](https://github.com/alexbarakov/amsterdam-by-building) by Alex Barakov (MIT),
itself inspired by Sasha Bogachev's [Paris, building by building](https://paris.bogachev.fr).

## Data licences

- OpenStreetMap data © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright). The prepared files in `data/` (on the `site` branch) are derived from OpenStreetMap and are available under the same licence.
- Natural England data, [Open Government Licence](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/)
- Historic England data, [Open Government Licence](https://historicengland.org.uk/terms/website-terms-conditions/open-data-hub/)
- Wikidata, CC0
- Open Plaques, public domain; plaque locations via Nottingham City Council
- Council boundaries: Office for National Statistics, Open Government Licence (contains OS data © Crown copyright and database right)
- Local Wildlife Sites and the Local Heritage List: © Nottingham City Council, contains Ordnance Survey data © Crown copyright and database rights
- Wikipedia text, CC BY-SA; stories link to the articles they rest on
- Historic maps reproduced with the permission of the [National Library of Scotland](https://maps.nls.uk/)
