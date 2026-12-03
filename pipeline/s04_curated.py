"""Check hand-written stories against Wikipedia and place each one on a building.

Stories live in Markdown files in stories/<city>/ (see CONTRIBUTING.md). A source is a Wikipedia article ("en:Title") or a
Historic England list entry ("he:1254566"), whose official description is checked the same way. For every entry:
  1. The Wikipedia article is fetched. Every string in `facts` must appear in it (case-insensitive).
     If one is missing, the entry is dropped: if the article does not say it, the story should not either.
  2. The entry is placed on a building, trying in order:
       at="osm:way/123"          an explicit OpenStreetMap outline
       at="nhle:1271444"         a Historic England list entry: its building, or a pin at its point (a monument)
       the article's Wikidata item, tagged on a building outline in OpenStreetMap
       the item's Historic England list entry (P1216), matched in step s02
       the article's coordinates, inside (or within 15 m of) a building outline
       at="name:..." or the entry's name, matching a building name or a named place inside one
       at="near:120"             the building nearest the article's coordinates within that many metres
                                 (for grounds and parks, whose coordinates fall on open space)
     An entry that matches no building but whose article has coordinates becomes a pin on the map
     (bridges, grounds, squares). Entries with neither are dropped.
  People layers (kind="people") pair a person's article (`source`) with a place's article (`place`).
     The facts must appear in the two articles together, the place's article decides the building, and
     the person's occupations on Wikidata (P106) decide the group: architects, writers, sport and so on.
     An entry can set `group` itself when Wikidata has no occupation (a duo, a team).
  Historic England blocks automated requests, so an entry using a list entry ("he:1254566") also gives `quote`
     (short passages copied from the entry, checked instead of the page) or `checked` (the date its facts were
     checked by hand against the entry, so nothing is checked automatically).
  3. An entry may give the building's `year` ("1855", "c. 1420", "1841..1844"). Its digits must appear in the
     article too. Step s05 uses it as a date source ("Wikipedia") alongside OpenStreetMap and Wikidata.

Writes curated.json: {layers: [...], entries: [{layer, group, b, name, story, source, how, year?}], dropped: [...]}.
"""
import re
from pathlib import Path
from urllib.parse import quote

from . import stories_md
from .common import load, log, parse_year, save
from .web import http, http_text, pause
from .geo import building_at
from .names import marker


def main_outline(buildings, bs):
    """Of the outlines one list entry covers (the station's building, its roof, its porte-cochère), the one a story
    belongs on: a building rather than a roof or canopy, then the largest."""
    def area(b):
        r = b["rings"][0]
        return abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(r, r[1:])))
    return min(bs, key=lambda i: (buildings[i]["tags"].get("building") in ("roof", "canopy", "construction"),
                                  -area(buildings[i]), i))


def stories(city_id):
    """The city's stories and corrections, from Markdown files in stories/<city>/ (see pipeline/stories_md.py)."""
    folder = Path(f"stories/{city_id}")
    if not folder.is_dir():
        return []
    mod = stories_md.load(folder)
    _tables[city_id] = mod
    return mod["CURATED"]


# per city, the stories folder's tables (stories_md.load): hand-chosen names and titles, tag fixes, plaque
# corrections, people's Wikipedia articles, picture collections linked but not copied, and their credits
_tables = {}


_cache = {}


DROP_TEMPLATES = re.compile(r"^\s*(coord|cite|citation|ref|efn|sfn|harv|ill|convert|refn|note|anchor|clear|nbsp)", re.I)


def shown(m):
    """What a template inside a table cell shows: a date written {{circa|1840}} or {{sort|1300|14th century}} keeps
    its words ("c. 1840", "14th century"); a coordinate, a reference or a note is left out."""
    name, *args = [a.strip() for a in m.group(1).split("|")]
    args = [a for a in args if "=" not in a]
    if DROP_TEMPLATES.match(name) or not args:
        return " "
    if name.lower() in ("circa", "c.", "c"):
        return " c. " + args[0] + " "
    return " " + args[-1] + " "


def table_text(wt):
    """The words in a page's tables, which the plain-text extract leaves out: wikitable cells ("| 1677 || ...") and
    the fields of table-row templates ("| notes = Mid 17th century ..."), as in the "Listed buildings in ..."
    articles, where every building's date and description is in a table."""
    from .s04_residents import strip_wikitext
    out = []
    for line in re.findall(r"^\s*[|!](?![-}+]).*$", wt, flags=re.M):
        line = line.strip().lstrip("|!")
        for cell in re.split(r"\|\||!!", line):
            m = re.match(r"\s*[\w ]{1,30}=(?!=)(.*)$", cell)      # a template's field: its value
            cell = m.group(1) if m else cell
            for _ in range(3):                                             # templates first ({{coord|…}})
                cell = re.sub(r"\{\{([^{}]*)\}\}", shown, cell)
            if "|" in re.sub(r"\[\[[^\]]*\]\]", "", cell) and not cell.strip().startswith("[["):     # a cell's attributes ("style=…| text")
                cell = cell.rsplit("|", 1)[-1]
            out.append(cell)
    return strip_wikitext("\n".join(out))


# the names of sites other than Wikipedia that stories rest on (web: sources), as their citations show them
SITES = {"map.mappingwomenssuffrage.org.uk": "Mapping Women's Suffrage", "openplaques.org": "Open Plaques",
         "leftlion.co.uk": "LeftLion", "nottinghamwomenshistory.org.uk": "Nottingham Women's History Group",
         "salvationarmy.org.uk": "The Salvation Army", "nottinghamcivicsociety.org.uk": "Nottingham Civic Society",
         "mynottinghamnews.co.uk": "My Nottingham News", "boots-uk.com": "Boots UK"}


def written_by_hand(e):
    """A story from another site's page (web:https://…): read once by hand on its `read` date and written in our
    own words, so the build does not read the site; it is cited with the site's name and that date."""
    from urllib.parse import urlparse
    url = e["source"][4:]
    host = (urlparse(url).hostname or "").removeprefix("www.")
    return {"text": "", "url": url, "title": e.get("title") or e["name"], "qid": None, "coords": None, "nhle": [],
            "kind": SITES.get(host, host), "read": e.get("read")}


def article(ref):
    """'en:Title' (Wikipedia) or 'he:1254566' (Historic England list entry) -> {text, url, title, qid, coords, nhle}."""
    if ref in _cache:
        return _cache[ref]
    lang, title = ref.split(":", 1)
    if lang == "he":
        url = f"https://historicengland.org.uk/listing/the-list/list-entry/{title}"
        page = http_text(url)
        pause(1)
        _cache[ref] = {"text": page["text"].lower(), "url": url, "title": page["title"] or f"List entry {title}",
                       "qid": None, "coords": None, "nhle": [title], "kind": "Historic England"}
        return _cache[ref]
    r = http(f"https://{lang}.wikipedia.org/w/api.php", params={
        "action": "query", "prop": "extracts|info|pageprops|coordinates", "explaintext": 1, "inprop": "url",
        "ppprop": "wikibase_item", "coprimary": "primary", "redirects": 1, "format": "json", "titles": title})
    page = next(iter(r["query"]["pages"].values()))
    pause(0.5)
    if "missing" in page:
        _cache[ref] = None
        return None
    co = (page.get("coordinates") or [None])[0]
    # the plain-text extract leaves out bulleted lists ("Notable families", "Notable residents"), so their text
    # is added from the page's wikitext
    lists = ""
    try:
        w = http(f"https://{lang}.wikipedia.org/w/api.php", params={
            "action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main", "redirects": 1,
            "format": "json", "formatversion": "2", "titles": page.get("title", title)})
        wt = w["query"]["pages"][0]["revisions"][0]["slots"]["main"]["content"]
        from .s04_residents import strip_wikitext      # (imported here: that step imports this one)
        items = re.findall(r"^[*#]+.*$", wt, flags=re.M)
        lists = strip_wikitext("\n".join(items), keep_lists=True) + " " + table_text(wt)
    except Exception:  # noqa: BLE001 - the extract alone still works
        pass
    _cache[ref] = {
        "text": ((page.get("extract") or "") + "\n" + lists).lower(),
        "url": page.get("fullurl") or f"https://{lang}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}",
        "title": page.get("title", title),
        "qid": page.get("pageprops", {}).get("wikibase_item"),
        "coords": (co["lon"], co["lat"]) if co else None,
        "nhle": [], "kind": "Wikipedia",
    }
    return _cache[ref]


def nhle_of(qids):
    if not qids:
        return {}
    rows = http("https://query.wikidata.org/sparql", {"format": "json", "query":
                f"SELECT ?item ?nhle WHERE {{ VALUES ?item {{ {' '.join('wd:' + q for q in qids)} }} ?item wdt:P1216 ?nhle }}"},
                accept="application/sparql-results+json")["results"]["bindings"]
    out = {}
    for r in rows:
        out.setdefault(r["item"]["value"].rsplit("/", 1)[-1], []).append(r["nhle"]["value"])
    return out


PEOPLE_GROUPS = [
    # key, title, words that may appear in an occupation's English label (first match wins)
    ("architects", "Architects", ["architect"]),
    ("writers", "Writers and journalists", ["writer", "novelist", "poet", "journalist", "playwright", "author"]),
    ("science", "Scientists and engineers", ["mathematician", "physicist", "scientist", "engineer", "inventor", "chemist"]),
    ("industry", "Industry and trade", ["businessperson", "manufacturer", "industrialist", "merchant", "entrepreneur"]),
    ("sport", "Sport", ["football", "cricket", "coach", "skater", "ice dancer", "athlete", "sportsperson", "boxer",
                        "prize fighter", "pugilist", "jockey", "cyclist"]),
    ("arts", "Arts and performance", ["actor", "musician", "singer", "painter", "dancer", "artist", "designer", "composer"]),
    ("faith", "Faith and charity", ["preacher", "evangelist", "minister", "priest", "clergy", "vicar", "bishop",
                                    "salvation army", "methodist", "missionary", "philanthropist", "charity"]),
    ("military", "Soldiers and the military", ["soldier", "general", "marshal", "colonel", "officer", "admiral", "governor"]),
    ("public", "Politics and public life", ["politician", "reformer", "activist", "mayor", "member of parliament"]),
    ("other", "Other people", []),
]


def occupations(qids):
    if not qids:
        return {}
    rows = http("https://query.wikidata.org/sparql", {"format": "json", "query":
                f"SELECT ?item ?label WHERE {{ VALUES ?item {{ {' '.join('wd:' + q for q in qids)} }} "
                f"?item wdt:P106 ?occ . ?occ rdfs:label ?label FILTER(LANG(?label) = \"en\") }}"},
                accept="application/sparql-results+json")["results"]["bindings"]
    out = {}
    for r in rows:
        out.setdefault(r["item"]["value"].rsplit("/", 1)[-1], []).append(r["label"]["value"].lower())
    return out


def people_group(labels):
    for key, _title, words in PEOPLE_GROUPS:
        if any(w in lab for lab in labels for w in words):
            return key
    return None


# a sentence's end: a full stop after a small letter, a digit or a closing bracket or quote, before a capital
# ("c. 1450" and "D. H. Lawrence" do not end one)
SENTENCE_END = re.compile(r"(?<=[a-z0-9)\u2019'\"\]])\.(?:\[\^[\w-]+\])?(?=\s+[A-Z\u201c\"(\[])")


def footnoted(story, facts, pages, cites):
    """A story resting on several pages, its sentences each footnoted to the page(s) that hold the check words in
    it: [^s1] after the sentence, s1 the page. A sentence with no check word in it, or one the writer footnoted
    already, is left as it is. Returns (the story, its new footnotes {key: page})."""
    if len(pages) < 2:
        return story, {}
    new, out = {}, []
    for para in story.split("\n\n"):
        parts, start = [], 0
        for m in [*SENTENCE_END.finditer(para), None]:
            end = m.end() if m else len(para)
            s = para[start:end]
            words = [f for f in facts if f.lower() in s.lower()]
            if words and not re.search(r"\[\^[\w-]+\]\s*$", s.rstrip()):
                # the pages holding all its words; else each page holding any of them
                hold = [p for p in pages if all(w.lower() in p["text"] for w in words)] \
                    or [p for p in pages if any(w.lower() in p["text"] for w in words)]
                for p in hold:
                    k = next((k for k, c in {**cites, **new}.items() if c["url"] == p["url"]), None)
                    if k is None:
                        k = f"s{len(new) + 1}"
                        new[k] = p
                    s = s.rstrip() + f"[^{k}]" + s[len(s.rstrip()):]
            parts.append(s)
            start = end
        out.append("".join(parts))
    return "\n\n".join(out), new


def date_page(date, pages):
    """The first page that gives a story's date: "c. 1450" by 1450, "11th century" as it is written."""
    d = str(date or "")
    want = d.lower() if "century" in d else (re.search(r"\d{3,4}", d) or [None])[0]
    if not want:
        return None
    wants = {want.lower()}
    if m := re.match(r"(\d{1,2})(st|nd|rd|th) century", want.lower()):
        wants.add(f"{ORDINALS[int(m[1])]} century")    # "15th century" is also "fifteenth century"
        wants |= {f"{m[1]}{m[2]}-century", f"{ORDINALS[int(m[1])]}-century"}     # and "a 6th-century burial ground"
        # and "the 12th and 14th century", "the 12th or 13th centuries", "12th–14th century"
        joined = re.compile(rf"\b{m[1]}{m[2]}(?: (?:and|or|to) | ?[–-] ?)\d{{1,2}}(?:st|nd|rd|th) centur")
        return next((p for p in pages if any(w in p["text"] for w in wants) or joined.search(p["text"])), None)
    return next((p for p in pages if any(w in p["text"] for w in wants)), None)


ORDINALS = dict(enumerate("zeroth first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth "
                          "thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth "
                          "twenty-first".split()))


def noted_page(date, story, cites):
    """The source of a date that only a page read by hand gives: the footnote of the story's sentence that has it
    (the manor of Wilford's 1280, in a sentence footnoted to A. C. Wood's notes)."""
    d = str(date or "")
    want = d.lower() if "century" in d else (re.search(r"\d{3,4}", d) or [None])[0]
    if not want:
        return None
    for para in str(story or "").split("\n\n"):
        start = 0
        for m in [*SENTENCE_END.finditer(para), None]:
            end = m.end() if m else len(para)
            s = para[start:end]
            start = end
            if want in s.lower():
                k = re.search(r"\[\^([\w-]+)\]\s*$", s.rstrip())
                if k and k[1] in cites:
                    return cites[k[1]]
    return None


def norm(s):
    return " ".join(str(s or "").lower().replace("’", "'").split())


def main(city_id):
    layers = stories(city_id)
    buildings = load(city_id, "buildings")
    # corrections to OpenStreetMap's tags, by outline, from the stories file (TAG_FIXES); later steps read these
    fixes, fixed = _tables.get(city_id, {}).get("TAG_FIXES", {}), 0
    for b in buildings:
        for k, v in fixes.get(b["osm"], {}).items():
            fixed += 1
            if v is None:
                b["tags"].pop(k, None)
            else:
                b["tags"][k] = v
    if fixes:
        save(city_id, "buildings", buildings)
        log(f"s04 tag fixes: {fixed} tags on {len(fixes)} outlines")
    listing = load(city_id, "listing")
    places = load(city_id, "places")
    by_osm = {b["osm"]: i for i, b in enumerate(buildings)}
    by_qid = {b["tags"]["wikidata"]: i for i, b in enumerate(buildings) if b["tags"].get("wikidata")}
    many = {}
    for i, es in listing.items():
        for e in es:
            many.setdefault(str(e["ListEntry"]), []).append(int(i))
    by_nhle = {n: main_outline(buildings, bs) for n, bs in many.items()}    # one list entry, several outlines
    listed_xy = {str(p["ListEntry"]): (p["x"], p["y"]) for p in load(city_id, "listed")}
    names = {}
    for i, b in enumerate(buildings):
        if b["tags"].get("name"):
            names.setdefault(norm(b["tags"]["name"]), i)
    for p in places:
        if p["b"] is not None and p["name"]:
            if not marker(p["tags"]):          # a plaque or market cross inside a building is not its name
                names.setdefault(norm(p["name"]), p["b"])

    entries, dropped = [], []
    arts = {}

    def refs_of(e):
        """Every page an entry rests on: its source(s), its place's article, its footnotes' pages."""
        return [r for r in [e["source"], e.get("place"), *e.get("sources", []),
                            *(c["source"] for c in e.get("cites", {}).values())] if r]
    for L in layers:
        for e in L["entries"]:
            for ref in refs_of(e):
                if ref in arts or ref.startswith("web:"):     # (another site: written by hand, not read here)
                    continue
                try:
                    arts[ref] = article(ref)
                except Exception as ex:  # noqa: BLE001
                    arts[ref] = None
                    log(f"    {ref}: {ex}")
    T = _tables.get(city_id, {})
    intro_sets = [*layers, *(T.get("TOPICS") or [])]      # (an index's introduction and its chapters')
    for L in intro_sets:
        for c in (L.get("cites") or {}).values():
            if c["source"] not in arts and not c["source"].startswith("web:"):
                try:
                    arts[c["source"]] = article(c["source"])
                except Exception as ex:  # noqa: BLE001
                    arts[c["source"]] = None
                    log(f"    {c['source']}: {ex}")
    for t in T.get("RULERS") or []:        # a rulers note's pages (notes/rulers/): its dates' source, and its footnotes'
        for r in [t["source"], *(c["source"] for c in t["cites"].values())]:
            if r not in arts and not r.startswith("web:"):
                try:
                    arts[r] = article(r)
                except Exception as ex:  # noqa: BLE001
                    arts[r] = None
                    log(f"    {r}: {ex}")
    for L in layers:   # list entries that could not be fetched: check against the quoted passages instead
        for e in L["entries"]:
            for ref in refs_of(e):
                if arts.get(ref) is None and ref.startswith("he:") and e.get("quote"):
                    num = ref[3:]
                    arts[ref] = {"text": " ".join(e["quote"]).lower(), "title": f"List entry {num}",
                                 "url": f"https://historicengland.org.uk/listing/the-list/list-entry/{num}",
                                 "qid": None, "coords": None, "nhle": [num], "kind": "Historic England"}
                elif arts.get(ref) is None and ref.startswith("he:") and e.get("checked"):
                    num = ref[3:]       # checked by hand (checked: date): kept unchecked, like another site's page
                    arts[ref] = {"text": "", "title": f"List entry {num}", "read": e["checked"],
                                 "url": f"https://historicengland.org.uk/listing/the-list/list-entry/{num}",
                                 "qid": None, "coords": None, "nhle": [num], "kind": "Historic England"}
            for c in (e.get("cites") or {}).values():   # a footnote to a list entry, with the date it was read
                r = c["source"]
                if arts.get(r) is None and r.startswith("he:") and c.get("read"):
                    arts[r] = {"text": "", "title": f"List entry {r[3:]}", "read": c["read"],
                               "url": f"https://historicengland.org.uk/listing/the-list/list-entry/{r[3:]}",
                               "qid": None, "coords": None, "nhle": [r[3:]], "kind": "Historic England"}
    nhle = nhle_of(sorted({a["qid"] for a in arts.values() if a and a["qid"]}))
    person_qids = sorted({arts[e["source"]]["qid"] for L in layers if L.get("kind") == "people"
                          for e in L["entries"] if arts.get(e["source"]) and arts[e["source"]]["qid"]})
    try:
        occ = occupations(person_qids)
    except Exception as ex:  # noqa: BLE001
        log(f"    occupations from Wikidata failed: {ex}")
        occ = {}

    def page(r, e, read=None, title=None):
        """A source's page: fetched (Wikipedia, Historic England) or written by hand from another site."""
        if r.startswith("web:"):
            return written_by_hand({"source": r, "name": e["name"], "read": read, "title": title})
        return arts.get(r)

    def read_ok(d):
        return bool(d and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(d)))

    for L in layers:
        kept = 0
        for e in L["entries"]:
            hand = e["source"].startswith("web:")
            src = page(e["source"], e, e.get("read"), e.get("title"))
            more = [page(r, e, e.get("read")) for r in e.get("sources", [])]
            a = arts.get(e["place"]) if e.get("place") else src     # the article that places the entry
            why = None
            fetched = [s for s in [src, *more] if s and s.get("kind") != "web" and not s.get("read")] + \
                ([a] if e.get("place") and a else [])
            if any(r.startswith("web:") for r in [e["source"], *e.get("sources", [])]) and not read_ok(e.get("read")):
                why = "a story written from another site needs the date it was read (read: 2026-11-14)"
            elif hand and not e.get("unplaced") and not (e.get("at", "").startswith(("pin:", "osm:", "name:", "nhle:")) and e["at"] != "pin:article"):
                why = "a story written from another site needs its place (at: an OpenStreetMap link, or a pin)"
            elif not hand and (src is None or (e.get("place") and a is None)) or any(s is None for s in more):
                why = "Wikipedia article not found"
            elif fetched and not e.get("checked"):     # (checked: by hand against a list entry)
                text = "\n".join(s["text"] for s in fetched)
                # the architects it names: their surnames at least must be in the article
                facts = list(e.get("facts", ())) + re.findall(r"\d{4}", e.get("year", "")) \
                    + [n.split()[-1] for n, _ in e.get("architect", [])]
                missing = [f for f in dict.fromkeys(facts) if f.lower() not in text]
                if missing:
                    why = "articles do not mention: " + ", ".join(missing)
            # (only other sites: checked by hand when they were read, no check words)
            cites = {}
            for k, c in (e.get("cites") or {}).items():       # footnotes: each page checked for its own words
                cp = page(c["source"], e, c.get("read"), c.get("title"))
                if why:
                    break
                if c["source"].startswith("web:"):
                    if not read_ok(c.get("read")):
                        why = f"footnote [^{k}] is another site's page: it needs the date it was read (— read: 2026-11-14)"
                elif cp is None:
                    why = f"footnote [^{k}]: Wikipedia article not found"
                else:
                    missing = [f for f in c.get("check", ()) if f.lower() not in cp["text"]]
                    if missing:
                        why = f"footnote [^{k}]'s page does not mention: " + ", ".join(missing)
                if cp:
                    cites[k] = cp
            b = how = None
            if not why and e.get("unplaced"):
                pass                 # a person's own text: on their card, not on a place
            elif not why:
                at = e.get("at", "")
                if at in ("pin", "pin:article"):     # a pin at the article's own point: a village, a site with no building
                    if a["coords"]:
                        at = "pinned"
                        e = {**e, "_how": "pin at the article's coordinates"}
                    else:
                        why = "the article has no coordinates for its pin"
                elif at.startswith("pin:"):       # an explicit point "lon,lat", for places the article does not locate
                    a = {**a, "coords": tuple(float(v) for v in at[4:].split(","))}
                    at = "pinned"
                if at.startswith("nhle:"):
                    if at[5:] in by_nhle:
                        b, how = by_nhle[at[5:]], "Historic England list entry"
                    elif at[5:] in listed_xy:
                        a, at, how = {**a, "coords": listed_xy[at[5:]]}, "pinned", None
                        e = {**e, "_how": "pin at the Historic England list entry's point"}
                if at.startswith("name:") and norm(at[5:]) in names:
                    b, how = names[norm(at[5:])], "name in OpenStreetMap"
                if at == "pinned":
                    pass
                elif b is None and at.startswith("osm:") and at[4:] in by_osm:
                    b, how = by_osm[at[4:]], "OpenStreetMap outline"
                if b is None and at != "pinned" and a["qid"] in by_qid:
                    b, how = by_qid[a["qid"]], "Wikidata tag on the outline"
                if b is None and at != "pinned":
                    for n in a["nhle"] + nhle.get(a["qid"], []):
                        if n in by_nhle:
                            b, how = by_nhle[n], "Historic England list entry"
                            break
                if b is None and at != "pinned" and a["coords"]:
                    radius = int(at[5:]) if at.startswith("near:") and at[5:].isdigit() else 15
                    b = building_at(buildings, *a["coords"], near=radius)
                    how = f"article coordinates (within {radius} m)" if b is not None else None
                if b is None and at != "pinned":
                    key = norm(at[5:] if at.startswith("name:") else e["name"])
                    if key in names:
                        b, how = names[key], "name in OpenStreetMap"
                if b is None and a["coords"]:
                    how = e.get("_how") or "pin where the story file puts it" if at == "pinned" else "pin at the article's coordinates (no building there: a bridge, a ground, a square)"
                elif b is None:
                    why = "could not place it on a building, and the article has no coordinates"
            if not why and L.get("groups") and L.get("kind") != "people" and e.get("group") not in {k for k, _ in L["groups"]}:
                log(f"    {L['id']} / {e['name']}: group {e.get('group')!r} is not one of the layer's groups: put in the first")
                e = {**e, "group": L["groups"][0][0]}
            if why:
                dropped.append({"layer": L["id"], "name": e["name"], "why": why})
                continue
            group = e.get("group", L["id"])
            if L.get("kind") == "people":
                group = "people-" + (e.get("group") or people_group(occ.get(src["qid"], [])) or "other")
            kept += 1

            def cited(s):
                return {"title": s["title"], "url": s["url"], "kind": s["kind"], **({"read": s["read"]} if s.get("read") else {})}
            # each sentence footnoted to the page that holds its check words, and each date to the page giving it
            pages = [p for p in [src, *more] if p]
            checked = [p for p in pages if p.get("kind") != "web" and not p.get("read")]
            story, auto = footnoted(e["story"], list(e.get("facts", ())), checked, cites)
            dated = {}
            for k in ("when", "made"):
                if e.get(k) and re.search(r"\d", e[k]):         # (a period, "Roman times", has no page to give it)
                    p = date_page(e[k], checked + list(cites.values())) or noted_page(e[k], e["story"], cites) \
                        or (pages[0] if pages and not checked else None)
                    if p:
                        dated[k + "Src"] = cited(p)
                    else:
                        log(f"    {L['id']} / {e['name']}: its {k}: {e[k]} is in none of its pages: shown without a source")
            entries.append({"layer": L["id"], "group": group, "b": b, "name": e["name"],
                            **({"pin": list(a["coords"])} if b is None and not e.get("unplaced") else {}),
                            "story": story, "how": how,
                            "source": cited(src),
                            **({"sources": [cited(s) for s in more]} if more else {}),
                            **({"cites": {k: cited(s) for k, s in {**cites, **auto}.items()}} if cites or auto else {}),
                            **dated,
                            **{k: e[k] for k in ("links", "weblinks", "note", "type", "who", "unplaced", "when", "made") if e.get(k)},
                            **({"place": {"title": a["title"], "url": a["url"], "kind": a["kind"]}} if e.get("place") else {}),
                            **({"year": list(parse_year(e["year"]))} if e.get("year") and parse_year(e["year"]) else {}),
                            **({"architect": e["architect"]} if e.get("architect") else {}),
                            **({"names": False} if e.get("names") is False else {}),
                            **({"see": e["see"]} if e.get("see") else {}),
                            **({"where": e["where"]} if e.get("where") else {}),
                            **({"approx": e["approx"]} if e.get("approx") and b is None else {})})
        log(f"s04 {L['id']}: {kept}/{len(L['entries'])} stories kept")
    for d in dropped:
        log(f"    dropped {d['layer']} / {d['name']}: {d['why']}")
    # an introduction's footnotes, each checked for its own words as a story's are; one that fails is left out (its
    # mark with it), and the log says so
    def intro_cites(L, what="introduction's footnote"):
        out = {}
        for k, c in (L.get("cites") or {}).items():
            why = None
            if c["source"].startswith("web:"):
                p = written_by_hand({"source": c["source"], "name": L["title"], "read": c.get("read"), "title": c.get("title")})
                if not read_ok(c.get("read")):
                    why = "another site's page: it needs the date it was read (— read: 2026-11-14)"
            elif (p := arts.get(c["source"])) is None:
                why = "Wikipedia article not found"
            elif missing := [f for f in c.get("check", ()) if f.lower() not in p["text"]]:
                why = "its page does not mention: " + ", ".join(missing)
            if why:
                log(f"    dropped {L['id']} / {what} [^{k}]: {why}")
            else:
                out[k] = {"title": p["title"], "url": p["url"], "kind": p["kind"], **({"read": p["read"]} if p.get("read") else {})}
        return out
    for L in intro_sets:
        if L.get("cites"):
            L["cites"] = intro_cites(L)
    # a rulers track's pages, each checked for its own words: the track's dates' page, then its footnotes'. One that
    # fails drops the track (the log says so): a list of reigns nobody checked is not shown
    rulers = {}
    for t in T.get("RULERS") or []:
        pages = {"dates": {"source": t["source"], "check": t["facts"], "read": t.get("read"), "title": t.get("title")}, **t["cites"]}
        got = intro_cites({"id": "rulers", "title": t["id"], "cites": pages}, f"{t['id']}'s source")
        if len(got) == len(pages):
            first, *more = got.values()
            link = lambda p: {"title": p["title"], "url": p["url"]}  # noqa: E731
            rulers[t["id"]] = {"label": t["label"], "source": link(first), **({"sources": [link(p) for p in more]} if more else {}),
                               "list": t["list"]}
    meta = []
    for L in layers:
        m = {k: L[k] for k in ("id", "title", "intro", "kind", "groups", "area", "asListed", "cites") if k in L}
        if L.get("kind") == "people":
            used = {e["group"] for e in entries if e["layer"] == L["id"]}
            m["groups"] = [["people-" + k, t] for k, t, _ in PEOPLE_GROUPS if "people-" + k in used]
        meta.append(m)
    save(city_id, "curated", {"layers": meta, "entries": entries, "dropped": dropped, "rulers": rulers,
                              **{k.lower(): T.get(k) or default for k, default in (
                                  ("WIKIPEDIA", {}), ("PLAQUES", {}), ("PLAQUE_PEOPLE", {}), ("TOPICS", []),
                                  ("NOTES", {}),
                                  ("COLLECTIONS", []), ("NAMES", {}),
                                  ("TITLES", {}), ("CREDITS", {}), ("ARCHITECTS", {}), ("PHOTO_ARTICLES", {}))}})
