"""Story notes' groups and cross-links (indexes' groups, notes' see:): every group an entry
names is one its layer declares, every declared group is used (by a story, or by a place's people), and every "see" finds exactly one other story;
and the build turns a "see" into a link to where that story is (pipeline/s06_layers.py: cross_links)."""
import unittest
from pathlib import Path

from pipeline import stories_md
from pipeline.s06_layers import cross_links

ROOT = Path(__file__).resolve().parent.parent


class Files(unittest.TestCase):
    def test_every_city(self):
        for folder in sorted((ROOT / "stories").iterdir()):
            if not folder.is_dir():
                continue
            loaded = stories_md.load(folder)
            layers = [L for L in loaded["CURATED"] if L.get("kind") not in ("people", "facts")]
            people = set(loaded["NOTES"]["people"])         # see: may name a person with a note
            by_name, by_full = {}, {}
            for L in layers:
                for e in L["entries"]:
                    by_name.setdefault(e["name"].lower(), []).append(e)
                    by_full[f"{L['id']}/{e['name']}".lower()] = e
            # a place's thread may give a chapter to its people alone (Wilford's sportsmen)
            members = {T["id"]: {T["keys"].get(m["group"]) for m in T["members"] if m["group"]}
                       for T in loaded["TOPICS"] if T.get("place")}
            for L in layers:
                keys = [k for k, _ in L.get("groups", [])]
                used = set(members.get(L["id"], ()))
                for e in L["entries"]:
                    where = f"{folder.name} / {L['id']} / {e['name']}"
                    if keys:
                        self.assertIn(e.get("group"), keys, f"{where}: its group is not one the layer declares")
                        used.add(e.get("group"))
                    for name in e.get("see", []):
                        if name in people:
                            continue
                        by_note = [x for L2 in layers for x in L2["entries"] if (x.get("note") or "").lower() == name.lower()]   # (a note shown under a shorter name:)
                        hits = by_note or ([by_full[name.lower()]] if name.lower() in by_full else by_name.get(name.lower(), []))
                        hits = list({id(h): h for h in hits}.values())
                        if len({h.get("note") for h in hits}) == 1 and hits[0].get("note"):
                            hits = hits[:1]          # (one note told in several places is one story)
                        self.assertEqual(len([h for h in hits if h is not e]), 1,
                                         f"{where}: see {name!r} must find exactly one other story (layer/heading if two share it)")
                self.assertEqual(set(keys) - used, set(), f"{folder.name} / {L['id']}: groups no story uses")


class Parse(unittest.TestCase):
    def test_links_resolve(self):
        pin, story, third = {"name": "Two"}, {"text": "One's story"}, {"text": "Three's story"}
        es = [{"layer": "x", "name": "One", "b": 12, "see": ["Two", "Nowhere"], "_story": story},
              {"layer": "y", "name": "Two", "b": "p3", "_story": pin},
              {"layer": "y", "name": "Three", "b": 12, "see": ["One"], "_story": third}]
        cross_links(es, {"x", "y"})
        self.assertEqual(story["see"], [["Two", "p3"]])
        self.assertNotIn("see", pin)
        self.assertNotIn("see", third)          # the same building: already on its card
        self.assertTrue(all("_story" not in e for e in es))

    def test_events_marked(self):
        # an event linked from a story is marked, so the card lists it under Events, not Places
        a, b = {"text": "A"}, {"text": "B"}
        es = [{"layer": "x", "name": "Castle", "b": 1, "see": ["Riot, 1831", "Mill"], "_story": a},
              {"layer": "x", "name": "Riot, 1831", "b": 2, "type": "event", "_story": b},
              {"layer": "x", "name": "Mill", "b": 3, "_story": {}}]
        cross_links(es, {"x"})
        self.assertEqual(a["see"], [["Riot, 1831", "2", "e"], ["Mill", "3"]])


if __name__ == "__main__":
    unittest.main()
