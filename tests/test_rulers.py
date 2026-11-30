"""Rulers beside a thread's stories (pipeline/rulers.py, notes/rulers/, app/city/rulers.js): the lists' lines, which
ruler a year belongs to, how a chapter's stories are grouped, and that the page's sums are the build's."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from pipeline import notes, rulers
from pipeline.notes import NoteError

ROOT = Path(__file__).resolve().parent.parent
NOTES = ROOT / "stories" / "nottingham" / "notes"
HEAD = "---\ntype: rulers\nid: monarchs\nlabel: Monarch\nsource: https://en.wikipedia.org/wiki/List_of_English_monarchs\n---\n"
NOW = 2026


def track(body, head=HEAD):
    return notes.ruler_track("Monarchs", *_split(head + body))


def _split(text):
    d = Path(tempfile.mkdtemp())
    try:
        (d / "n.md").write_text(text)
        return notes.split(d / "n.md")
    finally:
        shutil.rmtree(d)


def real():
    return notes.load(NOTES)["rulers"][0]["list"]


def name(lst, y):
    i = rulers.ruler_of(lst, y, NOW)
    return None if i is None else lst[i]["name"]


class Parse(unittest.TestCase):
    def test_lines(self):
        t = track("- William I: 1066–1087\n- Stephen: 1135–1154 (war with the Empress Matilda)\n"
                  "- Henry VI: 1422–1461, 1470–1471\n- Edward IV: 1461–1470, 1471–1483\n- Edward V: 1483\n"
                  "- Richard III: 1483–1485\n- (Commonwealth, no monarch): 1649–1660\n- Charles III: 2022–\n")
        self.assertEqual((t["id"], t["label"], t["source"]), ("monarchs", "Monarch", "en:List of English monarchs"))
        by = {r["name"]: r for r in t["list"]}
        self.assertEqual(by["William I"], {"name": "William I", "spans": [[1066, 1087]]})
        self.assertEqual(by["Stephen"]["note"], "war with the Empress Matilda")
        self.assertEqual(by["Henry VI"]["spans"], [[1422, 1461], [1470, 1471]])
        self.assertEqual(by["Edward V"]["spans"], [[1483, 1483]])
        self.assertEqual(by["Commonwealth"], {"name": "Commonwealth", "spans": [[1649, 1660]], "gap": True})
        self.assertEqual(by["Charles III"]["spans"], [[2022, None]])

    def test_text_and_footnotes_are_not_rulers(self):
        t = track("Who reigned.\n\n- John: 1199–1216\n\n[^b]: https://en.wikipedia.org/wiki/List_of_British_monarchs — check: Anne\n")
        self.assertEqual([r["name"] for r in t["list"]], ["John"])
        self.assertEqual(t["cites"]["b"]["check"], ("Anne",))

    def test_spans_as_the_page_writes_them(self):
        lst = real()
        self.assertEqual([rulers.spans_text(r) for r in lst if r["name"] in ("Edward IV", "Edward V", "Charles III")],
                         ["1461–1470, 1471–1483", "1483", "2022–"])

    def test_errors(self):
        for body, why in [("- John: 1216–1199\n", "ends before"),
                          ("- John: 1199–1216\n- Henry III: 1216–1272\n- Richard I: 1189–1199\n", "in order"),
                          ("- John: 1199–1230\n- Henry III: 1216–1272\n", "overlaps"),
                          ("- Henry VI: 1422–1461, 1460–1471\n", "out of order"),
                          ("- Henry VI: 1422–, 1470–1471\n", "only the last"),
                          ("- John 1199–1216\n", "is not a ruler"),
                          ("- John: about 1200\n", "is not a ruler"),
                          ("", "no rulers")]:
            with self.subTest(body=body), self.assertRaisesRegex(NoteError, why):
                track(body)

    def test_reigns_in_parts_may_interleave_but_not_overlap(self):
        track("- Henry VI: 1422–1461, 1470–1471\n- Edward IV: 1461–1470, 1471–1483\n")
        with self.assertRaises(NoteError):
            track("- Henry VI: 1422–1461, 1470–1475\n- Edward IV: 1461–1470, 1471–1483\n")

    def test_unknown_property(self):
        with self.assertRaisesRegex(NoteError, "colour"):
            track("- John: 1199–1216\n", HEAD.replace("label: Monarch", "label: Monarch\ncolour: red"))

    def test_unknown_track_on_an_index(self):
        d = Path(tempfile.mkdtemp())
        try:
            (d / "indexes").mkdir()
            (d / "rulers").mkdir()
            (d / "rulers" / "Monarchs.md").write_text(HEAD + "- John: 1199–1216\n")
            (d / "indexes" / "Crown.md").write_text("---\ntype: index\nid: crown\nrulers: monarchs, prime-ministers\n---\nIntro.\n")
            with self.assertRaisesRegex(NoteError, r"Crown: rulers: 'prime-ministers'"):
                notes.load(d)
            (d / "indexes" / "Crown.md").write_text("---\ntype: index\nid: crown\nrulers: monarchs\n---\nIntro.\n")
            n = notes.load(d)
            self.assertEqual(n["topics"][0]["rulers"], ["monarchs"])
            self.assertEqual([t["id"] for t in n["rulers"]], ["monarchs"])
        finally:
            shutil.rmtree(d)


class Years(unittest.TestCase):
    def test_the_ruler_of_a_year(self):
        lst = real()
        for y, who in [(1066, "William I"), (1087, "William II"), (1100, "Henry I"), (1135, "Stephen"), (1199, "John"),
                       (1461, "Edward IV"), (1470, "Henry VI"), (1471, "Edward IV"), (1476, "Edward IV"),
                       (1483, "Richard III"), (1485, "Henry VII"), (1603, "James I"), (1650, "Commonwealth"),
                       (1688, "James II"), (1689, "William III and Mary II"), (1694, "William III"), (1936, "George VI"),
                       (2022, "Charles III"), (2023, "Charles III"), (2026, "Charles III")]:
            with self.subTest(y=y):
                self.assertEqual(name(lst, y), who)
        self.assertIsNone(name(lst, 1065))
        self.assertIsNone(name(lst, 43))

    def test_a_plain_year_only(self):
        self.assertEqual(rulers.card_year("1476", 1476.0), 1476)
        self.assertEqual(rulers.card_year("c. 1200", None), 1200)
        self.assertEqual(rulers.card_year("", 1642), 1642)
        for d in ("13th century", "1930s", "1642–1651", "c. 1000 BC", "Roman times", "1200 · building 1250"):
            with self.subTest(d=d):
                self.assertIsNone(rulers.card_year(d, 1200))
        self.assertIsNone(rulers.card_year("", None))
        self.assertIsNone(rulers.card_year("", float("nan")))


def shape(lst, rows):
    """Rows as names: ('Stephen', [0]) a ruler's stories, ('pale', ['Henry I']) rulers with none, (None, [2]) no year."""
    return [("pale", [lst[i]["name"] for i in r["rulers"]]) if "rulers" in r
            else (lst[r["ruler"]]["name"] if "ruler" in r else None, r["cards"]) for r in rows]


class Group(unittest.TestCase):
    def test_blocks_pale_lines_and_stories_with_no_year(self):
        lst = real()
        rows = rulers.group(lst, [1140, 1174, None, 1194, 1194, 1264, 1264], "The kings, 1140–1264", NOW)
        self.assertEqual(shape(lst, rows), [("Stephen", [0]), ("Henry II", [1]), (None, [2]), ("Richard I", [3, 4]),
                                            ("pale", ["John"]), ("Henry III", [5, 6])])

    def test_a_story_with_no_year_splits_a_ruler_in_two(self):
        lst = real()
        rows = rulers.group(lst, [1200, None, 1205], None, NOW)
        self.assertEqual(shape(lst, rows), [("John", [0]), (None, [1]), ("John", [2])])

    def test_empty_rulers_between_are_one_line(self):
        lst = real()
        self.assertEqual(shape(lst, rulers.group(lst, [1087, 1154], None, NOW)),
                         [("William II", [0]), ("pale", ["Henry I", "Stephen"]), ("Henry II", [1])])
        # (Edward V reigned in 1483, a year the chapter covers, so he has his line before Richard III)
        self.assertEqual(shape(lst, rulers.group(lst, [1483, 1485], None, NOW)),
                         [("pale", ["Edward V"]), ("Richard III", [0]), ("Henry VII", [1])])
        self.assertEqual(shape(lst, rulers.group(lst, [1476, 1484], None, NOW))[1], ("pale", ["Edward V"]))

    def test_before_and_after_only_rulers_of_the_chapter_years(self):
        lst = real()
        # 1100–1134 is Henry I's: William II's reign ended in 1100 and Stephen's began in 1135, so neither has a line
        self.assertEqual(shape(lst, rulers.group(lst, [1110, 1120], "Henry's peace, 1100–1134", NOW)), [("Henry I", [0, 1])])
        # (a title's last year is a year of the chapter: 1135 is Stephen's)
        self.assertEqual(shape(lst, rulers.group(lst, [1110, 1120], "Henry's peace, 1100–1135", NOW))[1], ("pale", ["Stephen"]))
        # the title's years reach the rulers before and after the stories
        self.assertEqual(shape(lst, rulers.group(lst, [1110], "The reigns, 1087–1154", NOW)),
                         [("pale", ["William II"]), ("Henry I", [0]), ("pale", ["Stephen", "Henry II"])])
        # without them, the stories' own span
        self.assertEqual(shape(lst, rulers.group(lst, [1090, 1110], None, NOW)), [("William II", [0]), ("Henry I", [1])])

    def test_the_commonwealth_is_a_row_of_its_own(self):
        lst = real()
        rows = rulers.group(lst, [1642, 1651, 1660], None, NOW)
        self.assertEqual([lst[r["ruler"]]["name"] for r in rows if "ruler" in r], ["Charles I", "Commonwealth", "Charles II"])
        self.assertTrue(lst[rows[1]["ruler"]].get("gap"))

    def test_no_ruler_at_all(self):
        self.assertIsNone(rulers.group(real(), [None, 800, 43], None, NOW))


class Castle(unittest.TestCase):
    def test_castle_and_crown_has_the_strips_not_the_sentences(self):
        n = notes.load(NOTES)
        T = next(t for t in n["topics"] if t["id"] == "crown")
        self.assertEqual(T["rulers"], ["monarchs"])
        for text in [T["intro"], *T.get("intros", {}).values()]:
            self.assertNotIn("in this chapter:", text)
        self.assertNotIn("kings", T.get("cites", {}))

    def test_the_list_runs_in_order_to_the_present(self):
        lst = real()
        self.assertEqual((lst[0]["name"], lst[0]["spans"]), ("William I", [[1066, 1087]]))
        self.assertEqual((lst[-1]["name"], lst[-1]["spans"]), ("Charles III", [[2022, None]]))


class Share(unittest.TestCase):
    def test_a_thread_page_groups_its_stories(self):
        from pipeline import s09_share
        t = notes.load(NOTES)["rulers"][0]
        track_ = {"label": t["label"], "source": {"title": "List of English monarchs", "url": "https://example.org/l"}, "list": t["list"]}
        feats = [{"properties": {"name": f"B{i}", "stories": [{"layer": "crown", "nm": f"Story {i}", "text": f"Text {i}", "when": w}]}}
                 for i, w in enumerate(["1140", "1194", "13th century"])]
        items = [[f"Story {i}", [i], {"layer": "crown", "y": y}] for i, y in enumerate([1140, 1194, 1200])]
        layers = [{"id": "crown", "title": "Crown", "kind": "topics", "intro": "Intro.", "rulers": ["monarchs"],
                   "groups": [{"key": "crown-a", "title": "Norman, 1140–1194", "count": 3, "items": items}]}]
        out = Path(tempfile.mkdtemp())
        try:
            s09_share.layer_pages({"buildings": {"features": feats}, "pins": {"features": []}, "layers": layers,
                                   "rulers": {"monarchs": track_}, "people": {}, "templates": {}}, "nottingham", "Nottingham", "https://x/", out)
            page = (out / "layer-crown.html").read_text()
        finally:
            shutil.rmtree(out)
        heads = [h for h in page.split('<p class="rhead')[1:]]
        self.assertIn("<b>Stephen</b> 1135–1154 · war with the Empress Matilda", heads[0])
        self.assertIn('rpale">Henry II 1154–1189', heads[1])       # no story of his: a pale line
        self.assertIn("<b>Richard I</b> 1189–1199", heads[2])
        self.assertIn('class="rstrip rnone"', page)               # "13th century": no year, no ruler
        self.assertIn('Reign dates: <a href="https://example.org/l">List of English monarchs</a>', page)


JS = """
import { groupCards, rulerOf, cardYear, spansText } from %s;
const { list, cases } = JSON.parse(process.argv[1]);
console.log(JSON.stringify(cases.map(c => c.kind === 'year' ? rulerOf(list, c.y, %d)
  : c.kind === 'card' ? cardYear(c.date, c.y) : groupCards(list, c.years, c.title, %d))));
"""


@unittest.skipUnless(shutil.which("node"), "node is needed to run the page's own sums")
class PageAgrees(unittest.TestCase):
    """app/city/rulers.js and pipeline/rulers.py give the same answers."""

    def test_same_answers(self):
        lst = real()
        cases = [{"kind": "year", "y": y} for y in range(1060, 2030, 7)] + [{"kind": "year", "y": y} for y in (1087, 1461, 1470, 1471, 1483, 1936)]
        cards = [("1476", 1476), ("c. 1200", None), ("", 1642), ("13th century", 1200), ("1930s", 1930), ("1642–1651", 1642),
                 ("", None), ("1200 · building 1250", 1200), ("Roman times", 43)]
        cases += [{"kind": "card", "date": d, "y": y} for d, y in cards]
        chapters = [([1140, 1174, None, 1194, 1194, 1264, 1264], "The kings, 1140–1264"), ([1110, 1120], "Henry's peace, 1100–1135"),
                    ([1110], "The reigns, 1087–1154"), ([1642, 1651, 1660], "The Civil War, 1642–1651"),
                    ([1461, 1470, 1471, 1476, 1483, 1484, 1487, None, 1586], "The Wars of the Roses and the Tudors"),
                    ([None, 800], None), ([1936, 1936, 2030], "Now")]
        cases += [{"kind": "group", "years": y, "title": t} for y, t in chapters]
        script = JS % (json.dumps((ROOT / "app/city/rulers.js").as_uri()), NOW, NOW)
        got = json.loads(subprocess.run(["node", "--input-type=module", "-e", script, json.dumps({"list": lst, "cases": cases})],
                                        check=True, capture_output=True, text=True).stdout)
        for c, js in zip(cases, got):
            if c["kind"] == "year":
                want = rulers.ruler_of(lst, c["y"], NOW)
                want = -1 if want is None else want
            elif c["kind"] == "card":
                want = rulers.card_year(c["date"], c["y"])
            else:
                want = rulers.group(lst, c["years"], c["title"], NOW)
            with self.subTest(c=c):
                self.assertEqual(js, want)
        self.assertEqual(len(got), len(cases))
        self.assertEqual(spans_in_js(lst), [rulers.spans_text(r) for r in lst])


def spans_in_js(lst):
    script = ("import { spansText } from %s; console.log(JSON.stringify(JSON.parse(process.argv[1]).map(spansText)));"
              % json.dumps((ROOT / "app/city/rulers.js").as_uri()))
    return json.loads(subprocess.run(["node", "--input-type=module", "-e", script, json.dumps(lst)],
                                     check=True, capture_output=True, text=True).stdout)


if __name__ == "__main__":
    unittest.main()
