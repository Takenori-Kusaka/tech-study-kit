"""python -m unittest discover -s flows/research"""
import copy
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import research as r

S = [{'kind': '書籍', 'where': '本 p.10', 'checked': '2027-01-02'}, {'kind': '公式', 'where': 'https://example.com', 'checked': '2027-01-02'}]
GOOD = {'question': 'q', 'findings': [{'finding': 'f', 'status': '裏付けあり', 'counter': '探した所', 'sources': S}]}


class Research(unittest.TestCase):
    def run_with(self, **change):
        got = copy.deepcopy(GOOD)
        got['findings'][0].update(change)
        with mock.patch.object(r, 'load', lambda p: got):
            return r.findings({})

    def test_waits_for_the_reply(self):
        self.assertFalse(self.run_with()[0]['ok'])
        with mock.patch.object(r, 'load', lambda p: {**GOOD, 'reply': 'ok'}):
            self.assertTrue(r.findings({})[0]['ok'])

    def test_weak_support_is_sent_back(self):
        for change, says in (({'sources': S[:1]}, '2 つ未満'), ({'sources': [S[0], S[0]]}, '2 つ未満'), ({'counter': ''}, 'counter'), ({'status': 'たぶん'}, 'status'),
                             ({'sources': [S[1], {**S[1], 'where': 'x'}]}, '書籍'), ({'sources': [S[0], {**S[1], 'checked': ''}]}, 'checked')):
            with self.assertRaisesRegex(RuntimeError, says):
                self.run_with(**change)

    def test_open_questions_are_allowed(self):
        self.run_with(status='不明', sources=S[:1])


if __name__ == '__main__':
    unittest.main()
