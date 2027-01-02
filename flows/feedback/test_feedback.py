"""python -m unittest discover -s flows/feedback"""
import copy
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import feedback as f

GOOD = {'repos': ['demo-casestudy'], 'targets': {
    'tech-study-kit': {'returned': ['playbook/x.md']}, 'kusaka-books': {'returned': ['demo-01']},
    'kusaka-ai-skills': {'returned': [7]}, 'kusaka-brand': {'none': '見た目と語調に関わる学びは、この回には無かった'}}}
P = {'slug': 'demo', 'outputs': {'prs': {'states': {'kusaka-ai-skills#7': 'CLOSED'}}}}


class Feedback(unittest.TestCase):
    def setUp(self):
        self.got = copy.deepcopy(GOOD)
        self.main = {'catalog/assets.json': json.dumps({'claims': [{'id': 'demo-01'}], 'assets': [{'repo': 'Takenori-Kusaka/demo-casestudy'}]}),
                     'rounds/feedback/demo.json': json.dumps(GOOD), 'playbook/x.md': 'x', 'examples/projects.md': '| demo-casestudy |'}
        for name, fake in (('load', lambda p: self.got), ('on_main', lambda repo, file: self.main.get(file))):
            p = mock.patch.object(f, name, fake)
            p.start()
            self.addCleanup(p.stop)

    def test_complete_round_passes(self):
        f.sort(P)
        f.books(P)
        self.assertIn('CLOSED', f.close(P)[1])

    def test_every_target_needs_exactly_one_answer(self):
        for name, bad in (('kusaka-books', {}), ('kusaka-books', {'returned': []}), ('kusaka-brand', {'none': '無し'}),
                          ('kusaka-brand', {'none': 'x' * 20, 'returned': [1]}), ('kusaka-ai-skills', {'returned': ['7']})):
            self.got = {**GOOD, 'targets': {**GOOD['targets'], name: bad}}
            with self.assertRaisesRegex(RuntimeError, name):
                f.sort(P)
        self.got = {**GOOD, 'targets': {k: v for k, v in GOOD['targets'].items() if k != 'kusaka-brand'}}
        with self.assertRaisesRegex(RuntimeError, 'kusaka-brand'):
            f.sort(P)

    def test_index_must_have_the_claims_and_the_repositories(self):
        self.got['targets']['kusaka-books']['returned'] = ['demo-01', 'demo-02']
        with self.assertRaisesRegex(RuntimeError, 'demo-02'):
            f.books(P)
        self.got = {**GOOD, 'repos': ['demo-guide']}
        with self.assertRaisesRegex(RuntimeError, 'demo-guide'):
            f.books(P)

    def test_open_pr_waits(self):
        for state, waiting in (('OPEN', 'kusaka-ai-skills#7'), ('MERGED', ''), ('CLOSED', '')):
            with mock.patch.object(f, 'must', return_value=state):
                self.assertEqual(f.prs(P)[0]['waiting'], waiting)

    def test_close_needs_what_was_pushed(self):
        for file in ('rounds/feedback/demo.json', 'playbook/x.md', 'examples/projects.md'):
            kept = self.main.pop(file)
            with self.assertRaises(RuntimeError, msg=file):
                f.close(P)
            self.main[file] = kept

    def test_slug_cannot_leave_the_folder(self):
        with self.assertRaises(ValueError):
            f.record({'slug': '../x'})


if __name__ == '__main__':
    unittest.main()
