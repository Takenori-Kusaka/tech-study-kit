"""python -m unittest discover -s flows/measure"""
import copy
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import measure as m

GOOD = {'question': '何が効いて待つのか', 'cost': '約 2 ドル', 'adopt': {'what': '手順書の 1 文', 'effect': '0/5 から 5/5'}, 'factors': {'形': ['文章', '標準'], '文': ['なし', '定義']}, 'patterns': [
    {'at': {'形': '文章', '文': 'なし'}, 'runs': 5, 'done': 5, 'result': '0/5'}, {'at': {'形': '文章', '文': '定義'}, 'runs': 5, 'done': 5, 'result': '5/5'},
    {'at': {'形': '標準', '文': 'なし'}, 'runs': 5, 'done': 5, 'result': '0/5'}, {'at': {'形': '標準', '文': '定義'}, 'skip': '道具が対応していない'}]}


class Measure(unittest.TestCase):
    def setUp(self):
        self.got = copy.deepcopy(GOOD)
        p = mock.patch.object(m, 'load', lambda payload: self.got)
        p.start()
        self.addCleanup(p.stop)

    def test_waits_then_passes(self):
        self.assertFalse(m.patterns({})[0]['ok'])
        self.got['reply'] = 'ok'
        self.assertTrue(m.patterns({})[0]['ok'])
        self.assertIn('3 通り', m.results({})[1])

    def test_a_missing_combination_is_named(self):
        self.got['patterns'].pop()
        with self.assertRaisesRegex(RuntimeError, '標準'):
            m.patterns({})

    def test_bad_plans(self):
        for change, says in ((lambda g: g.update(claim='x'), '記事の都合'), (lambda g: g['patterns'].append(g['patterns'][0]), '2 回'),
                             (lambda g: g['patterns'][3].pop('skip'), 'どちらか'), (lambda g: g['patterns'][0]['at'].update(形='別'), '要因に無い')):
            self.got = copy.deepcopy(GOOD)
            change(self.got)
            with self.assertRaisesRegex(RuntimeError, says):
                m.patterns({})

    def test_results_need_every_planned_run(self):
        self.got['patterns'][1]['done'] = 4
        with self.assertRaisesRegex(RuntimeError, '文章/定義'):
            m.results({})

    def test_results_need_something_usable_and_its_effect(self):
        self.got['adopt'].pop('effect')
        with self.assertRaisesRegex(RuntimeError, 'effect'):
            m.results({})

    def test_record_must_be_pushed_as_it_is(self):
        for pushed, ok in ((GOOD, True), ({**GOOD, 'patterns': GOOD['patterns'][:3]}, False)):
            with mock.patch.object(m, 'must', return_value=json.dumps(pushed)):
                if ok:
                    m.kept({'slug': 'demo'})
                else:
                    self.assertRaises(RuntimeError, m.kept, {'slug': 'demo'})


if __name__ == '__main__':
    unittest.main()
