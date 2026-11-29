"""Building dates: when a linked Wikidata item's inception is used."""
import unittest

from pipeline.s05_dates import uses_inception


class Inception(unittest.TestCase):
    def test_used_by_default(self):
        self.assertTrue(uses_inception({"wikidata": "Q7636911"}))

    def test_ignored_when_the_stories_file_says_so(self):
        self.assertFalse(uses_inception({"wikidata": "Q7636911", "wikidata:inception": "ignore"}))


if __name__ == "__main__":
    unittest.main()
