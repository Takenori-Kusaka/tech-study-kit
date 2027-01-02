"""python -m unittest discover -s flows/article"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import article as a

TITLE = '手順書には「何が承認か」を書く'
LONG = '「承認を得てから公開」と書いても、急ぎで頼むと Claude は 15 回中 15 回、返事を待たなかった ― 足した 1 文と、その結果'


class Article(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = tmp.name
        os.makedirs(os.path.join(self.repo, 'articles'))
        self.write('articles/x.md', f'---\ntitle: "{TITLE}"\n---\n本文\n')
        self.write('articles/x.review.yaml', 'schema: 2\n')
        for args in (['init', '-q'], ['add', '.'], ['commit', '-qm', 'x']):
            subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com', *args], cwd=self.repo, check=True, capture_output=True)
        self.zenn = {'persona': 'p', 'message': 'm', 'opening': 'o', 'references': ['https://example.com'], 'titles': [TITLE, 'b', 'c'], 'draft': 'articles/x.md'}
        self.got = {'repo': self.repo, 'inputs': ['x-guide/research/findings.json'], 'sites': {'zenn': self.zenn}, 'pr': 5, 'prefix': 'x', 'picked': 'x',
                    'ideas': [{'line': 'x', 'known': '探した跡', 'mine': 'm', 'when': 'w'}] * 3}
        for name, fake in (('load', lambda p: self.got), ('run', lambda *c, cwd: (0, '')), ('not_fixed', lambda got: [])):
            p = mock.patch.object(a, name, fake)
            p.start()
            self.addCleanup(p.stop)

    def write(self, file, text):
        with open(os.path.join(self.repo, file), 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)

    def reviewed(self):
        return {'slug': 'x', 'outputs': {'review': a.review({'slug': 'x'})[0]}}

    def test_entry_needs_ideas_that_were_looked_up(self):
        idea = self.got['ideas'][0]
        for key, bad, says in (('ideas', [idea], '1 本'), ('ideas', [idea, idea, dict(idea, known='')], 'known'), ('picked', '別', 'picked')):
            with mock.patch.dict(self.got, {key: bad}), self.assertRaisesRegex(RuntimeError, says):
                a.entry({})
        a.entry({})  # complete: goes on without asking anyone

    def test_entry_needs_short_titles_and_an_opening(self):
        for key, bad, says in (('titles', [TITLE, 'b', LONG], '58.5'), ('titles', [TITLE], '1 本'), ('opening', '', 'opening'), ('persona', '', 'persona')):
            with mock.patch.dict(self.zenn, {key: bad}), self.assertRaisesRegex(RuntimeError, says):
                a.entry({})

    def test_each_site_has_its_own_title(self):
        self.got['sites']['note'] = dict(self.zenn, draft='n.md')
        with self.assertRaisesRegex(RuntimeError, '同じ題'):
            a.entry({})

    def test_sns_needs_no_title(self):
        self.got['sites'] = {'bluesky': {'persona': 'p', 'message': 'm', 'opening': 'o', 'draft': 'articles/x.md'}}
        del self.got['ideas']
        a.entry({})

    def test_unfinished_input_is_sent_back(self):
        with mock.patch.object(a, 'not_fixed', lambda got: got['inputs']), self.assertRaisesRegex(RuntimeError, 'findings'):
            a.entry({})

    def test_waits_for_the_words_of_a_reader(self):
        self.assertFalse(a.reader({})[0]['ok'])
        self.got['read_reply'] = '閉じる'
        self.assertTrue(a.reader({})[0]['ok'])

    def test_review_needs_record_shown_title_and_green_check(self):
        with mock.patch.object(a, 'run', lambda *c, cwd: (1, 'R2 古い')), self.assertRaisesRegex(RuntimeError, 'R2'):
            a.review({})
        with mock.patch.dict(self.zenn, titles=['別の題', 'b', 'c']), self.assertRaisesRegex(RuntimeError, '案（titles）'):
            a.review({})
        os.remove(os.path.join(self.repo, 'articles/x.review.yaml'))
        with self.assertRaisesRegex(RuntimeError, '記録'):
            a.review({})

    def test_merge_only_counts_the_reviewed_version(self):
        p = self.reviewed()
        head = p['outputs']['review']['head']
        for state, sha, want in (('OPEN', head, False), ('MERGED', head, True), ('MERGED', 'other', None), ('CLOSED', head, None)):
            with mock.patch.object(a, 'must', return_value=json.dumps({'state': state, 'headRefOid': sha})):
                if want is None:
                    self.assertRaises(RuntimeError, a.merge, p)
                else:
                    self.assertEqual(a.merge(p)[0]['merged'], want)

    def test_live_waits_only_for_chosen_channels(self):
        self.got['sites']['note'] = dict(self.zenn)
        for out, waiting in (('zenn ok\nnote MISSING: x\nqiita MISSING: x', 'note'), ('zenn ok\nnote ok\nqiita MISSING: x', '')):
            with mock.patch.object(a, 'run', lambda *c, cwd, out=out: (1, out)):
                self.assertEqual(a.live({})[0]['waiting'], waiting)


class Load(unittest.TestCase):
    def test_slug_cannot_leave_the_folder(self):
        self.assertRaises(ValueError, a.load, {'slug': '../x'})


if __name__ == '__main__':
    unittest.main()
