"""python -m unittest discover -s flows/slides"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import storyline as s

GOOD = {'decisions': ['d'], 'review_points': ['r'], 'steps': [{'say': 'a', 'because': 'research/findings.json 1'}]}


class Storyline(unittest.TestCase):
    def test_gate(self):
        for change, want in (({}, False), ({'reply': 'ok'}, True), ({'decisions': []}, None), ({'steps': [{'say': 'a'}]}, None)):
            with mock.patch.object(s, 'load', lambda p, c=change: {**GOOD, **c}):
                if want is None:
                    self.assertRaises(RuntimeError, s.storyline, {})
                else:
                    self.assertEqual(s.storyline({})[0]['ok'], want)


if __name__ == '__main__':
    unittest.main()
