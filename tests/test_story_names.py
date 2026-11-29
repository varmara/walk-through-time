import unittest

from pipeline.s06_names import names_building


class StoryNamesBuilding(unittest.TestCase):
    def test_a_story_names_its_building(self):
        self.assertTrue(names_building({"layer": "houses", "type": "story", "name": "Thurland Hall"}))

    def test_an_event_does_not(self):
        self.assertFalse(names_building({"layer": "houses", "type": "event", "name": "The rioters at Wollaton, 1831"}))

    def test_a_person_does_not(self):
        self.assertFalse(names_building({"layer": "people", "type": "person", "name": "Eric Irons"}))

    def test_names_no_does_not(self):
        self.assertFalse(names_building({"layer": "houses", "type": "story", "name": "Won at cards", "names": False}))


if __name__ == "__main__":
    unittest.main()
