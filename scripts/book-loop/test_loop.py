"""python -m unittest discover -s scripts/book-loop"""
import contextlib, io, json, os, sys, tempfile, unittest
from datetime import datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import loop

T = lambda s: datetime.fromisoformat(s).replace(tzinfo=loop.JST)


def write(path, obj):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(json.dumps(obj) + '\n')


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = self.tmp.name
        os.makedirs(os.path.join(d, 'rounds'))
        q = {'settings': {'model': 'opus', 'stop_at_percent': 99, 'auto_merge': {}},
             'books': [{'id': '00', 'title': 'x', 'slug': 'x', 'status': 'done'}, {'id': '01', 'title': 'a', 'slug': 'a', 'status': 'queued'},
                       {'id': '02', 'title': 'b', 'slug': 'b', 'status': 'queued'}]}
        for k, v in dict(KIT=d, QUEUE=os.path.join(d, 'rounds', 'queue.json'), DIR=os.path.join(d, '.loop'), STATE=os.path.join(d, '.loop', 'state.json'),
                         LOG=os.path.join(d, '.loop', 'loop.log'), PROJECTS=os.path.join(d, 'projects'), USAGE=os.path.join(d, 'usage.json')).items():
            p = mock.patch.object(loop, k, v)
            p.start()
            self.addCleanup(p.stop)
        write(loop.QUEUE, q)
        os.environ.pop('ORCA_TERMINAL_HANDLE', None)
        p = mock.patch.object(loop, 'rename_tab')
        self.rename = p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(loop, 'unpublished', return_value={})
        self.unpublished = p.start()
        self.addCleanup(p.stop)
        self.at('2026-12-30T12:00')
        self.run_('resume')

    def at(self, s):
        self.t = T(s)
        p = mock.patch.object(loop, 'now', lambda: self.t)
        p.start()
        self.addCleanup(p.stop)

    def run_(self, *argv, session='S1'):
        out = io.StringIO()
        with mock.patch.object(sys, 'argv', ['loop', argv[0], '--session', session, *argv[1:]]), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            out.reconfigure = lambda **k: None
            try:
                loop.main()
            except SystemExit as e:
                return (0 if e.code in (0, None) else 1), out.getvalue() or str(e.code)

    def transcript(self, session, entry, at):
        d = os.path.join(loop.PROJECTS, 'p')
        os.makedirs(d, exist_ok=True)
        f = os.path.join(d, session + '.jsonl')
        write(f, entry)
        os.utime(f, (at.timestamp(),) * 2)

    def gate(self):
        return self.run_('gate')


class Schedule(Base):
    def test_week_starts_wednesday_noon(self):
        self.assertEqual(loop.week_start(T('2026-12-30T11:59')), T('2026-12-23T12:00'))
        self.assertEqual(loop.week_start(T('2026-12-30T12:00')), T('2026-12-30T12:00'))
        self.assertEqual(loop.week_start(T('2027-01-05T09:00')), T('2026-12-30T12:00'))

    def test_one_book_per_week_and_order(self):
        self.assertEqual(self.gate()[0], 0)
        self.assertIn('"id": "01"', self.run_('claim')[1])
        for s in loop.STAGES:
            self.run_('claim')
            self.assertEqual(self.run_('done', s, '--note', 'ok')[0], 0)
        self.assertIn('this week already', self.gate()[1])
        self.at('2027-01-06T12:00')
        self.assertEqual(self.gate(), (0, 'new book 02\n'))

    def test_marked_book_waits_for_the_user_before_publishing(self):
        q = loop.load_queue()
        q['books'][1]['review_before_publish'] = True
        write(loop.QUEUE, q)
        self.assertEqual(self.run_('approve')[0], 1)
        before = loop.STAGES[:loop.STAGES.index(loop.PUBLISH)]
        for s in before[:-1]:
            self.run_('claim')
            self.assertEqual(self.run_('done', s, '--note', 'ok')[0], 0)
        self.run_('claim')
        self.assertIn('--review', self.run_('done', before[-1], '--note', 'ok')[1])
        self.assertEqual(loop.load()['stage'], before[-1])
        out = self.run_('done', before[-1], '--note', 'ok', '--review', loop.QUEUE)[1]
        self.assertIn('あなたの確認を待って止まる', out)
        self.assertIn('queue.json', out)
        self.assertIn('waiting for the user', self.gate()[1])
        self.assertIn('"claimed": false', self.run_('claim')[1])
        self.run_('resume')
        self.assertEqual(self.gate()[0], 1)
        self.assertEqual(len(loop.load()['human']), 1)
        self.assertEqual(self.run_('approve')[0], 0)
        self.assertEqual(loop.load()['human'], [])
        self.assertIn('start 01 s11-publish', self.gate()[1])

    def test_merge_stage_stays_open_until_every_channel_is_out(self):
        for s in loop.STAGES[:loop.STAGES.index('s12-merge')]:
            self.run_('claim')
            if s == 's10-review':
                self.assertEqual(self.run_('channel', 'linkedin', 'skip', '--reason', 'x')[0], 1)
                self.assertEqual(self.run_('channel', 'note', 'skip', '--reason', 'x')[0], 0)
            self.run_('done', s, '--note', 'ok')
        self.run_('claim')
        self.unpublished.return_value = {'note': 'x', 'linkedin': 'not in the ledger'}
        self.assertIn('not published yet: linkedin', self.run_('done', 's12-merge', '--note', 'ok')[1])
        self.assertEqual(self.run_('channel', 'linkedin', 'wait', '--reason', 'token')[0], 0)
        self.assertEqual(self.run_('done', 's12-merge', '--note', 'ok')[0], 0)
        self.assertIn('linkedin が未投稿', loop.load()['human'][0]['what'])

    def test_zenn_limit_does_not_stop_the_round(self):
        for s in loop.STAGES[:loop.STAGES.index('s12-merge')]:
            self.run_('claim')
            self.run_('done', s, '--note', 'ok')
        self.run_('claim')
        page = 'the page does not open'
        for bad in ({'linkedin': 'not in the ledger'}, {'zenn': page, 'note': page}, {'zenn': 'no manuscript on main'}):
            self.unpublished.return_value = bad
            self.assertEqual(self.run_('hold')[0], 1, bad)
        self.unpublished.return_value = {'zenn': page, 'linkedin': 'not in the ledger', 'bluesky': 'not in the ledger'}
        self.assertEqual(self.run_('hold')[0], 0)
        self.assertEqual(self.run_('done', 's12-merge', '--note', 'ok')[0], 0)
        self.assertEqual(loop.load()['human'], [])
        self.assertIn('"held"', self.run_('claim')[1])
        self.unpublished.return_value = {'bluesky': 'x'}
        self.run_('published', '--book', '01')
        self.assertEqual(loop.load()['held'], {'01': ['bluesky']})
        self.unpublished.return_value = {}
        self.run_('published', '--book', '01')
        self.assertEqual(loop.load()['held'], {})

    def test_a_finished_stage_says_what_comes_next(self):
        self.run_('claim')
        self.assertEqual(self.rename.call_args[0][1], '▶ 本01 1/13 本の読解')
        self.at('2026-12-30T12:40')
        out = self.run_('done', 's01-claims', '--note', 'ok')[1]
        self.assertIn('本01 1/13 本の読解 完了', out)
        self.assertIn('2/13 調査。12/30 13:00 ごろ', out)
        self.assertIn('あなたの作業：なし', out)
        self.run_('claim')
        self.assertIn('01/02 09:00', self.run_('defer', '--until', '2027-01-02T09:00', '--reason', 'x')[1])

    def test_unfinished_book_continues_next_week(self):
        self.run_('claim')
        self.run_('yield', '--note', 'half')
        self.at('2027-01-06T12:30')
        self.assertIn('start 01 s01', self.gate()[1])

    def test_pause_not_before_defer(self):
        self.run_('pause')
        self.assertEqual(self.gate()[0], 1)
        self.run_('resume', '--not-before', '2026-12-31T12:00')
        self.assertIn('not before', self.gate()[1])
        self.at('2026-12-31T12:00')
        self.run_('claim')
        self.run_('defer', '--until', '2027-01-01T12:00', '--reason', 'zenn')
        self.assertIn('deferred', self.gate()[1])
        self.at('2027-01-01T12:01')
        self.assertEqual(self.gate()[0], 0)


class Liveness(Base):
    def test_working_then_silent(self):
        self.run_('claim')
        self.transcript('S1', {'type': 'assistant'}, self.t + timedelta(minutes=50))
        self.at('2026-12-30T13:00')
        self.assertIn('working', self.gate()[1])
        self.at('2026-12-30T13:20')
        self.assertIn('resume 01', self.gate()[1])

    def test_only_one_session_holds_the_stage(self):
        self.run_('claim')
        self.assertIn('"claimed": false', self.run_('claim', session='S2')[1])
        self.at('2026-12-30T13:00')
        self.assertEqual(self.run_('claim', session='S2')[0], 0)
        self.assertIn('does not hold', self.run_('done', 's01-claims', '--note', 'late')[1])

    def test_busy_is_capped(self):
        self.run_('claim')
        self.run_('busy', '--until', '2027-01-09T00:00', '--reason', 'run')
        self.at('2026-12-30T17:30')
        self.assertIn('long run', self.gate()[1])
        self.at('2026-12-30T18:30')
        self.assertEqual(self.gate()[0], 0)

    def test_usage_limit_waits_and_is_not_a_failure(self):
        self.run_('claim')
        reset = T('2026-12-30T17:00')
        self.transcript('S1', {'type': 'assistant', 'apiError': 'usage_limit_reached',
                               'apiErrorParams': {'rate_limit_info': {'resetsAt': int(reset.timestamp())}}}, self.t)
        self.at('2026-12-30T17:20')
        self.assertIn('usage limit', self.gate()[1])
        self.at('2026-12-30T17:31')
        self.assertEqual(self.gate()[0], 0)
        self.assertIn('"attempt": 1', self.run_('claim', session='S2')[1])

    def test_orca_reading(self):
        pts = lambda n: {'points': [[0, n, int(T('2027-01-06T12:00').timestamp())]]}
        write(loop.USAGE, {'series': {'local|claude|default|weekly': pts(99), 'local|claude|default|fableWeekly': pts(10)}})
        self.assertIn('weekly 99%', self.gate()[1])
        write(loop.USAGE, {'series': {'local|claude|default|weekly': pts(50), 'local|claude|default|fableWeekly': pts(100)}})
        self.assertEqual(self.gate()[0], 0)


class Stops(Base):
    def test_repeated_stops_diagnose_then_block(self):
        for i in range(1, 7):
            self.at(f'2026-12-30T{11 + i}:00')
            out = self.run_('claim', session=f'S{i}')[1]
            self.assertIn('"mode": "%s"' % ('diagnose' if i >= 5 else 'work'), out)
        self.at('2026-12-30T19:00')
        self.assertIn('BLOCK', self.gate()[1])
        self.assertIn('blocked', self.gate()[1])
        self.run_('resume')
        self.assertEqual(self.gate()[0], 0)

    def test_sessions_that_never_claim(self):
        for _ in range(4):
            self.assertEqual(self.gate()[0], 0)
        self.assertIn('never claim', self.gate()[1])

    def test_old_terminals_are_closed(self):
        closed = []
        with mock.patch.object(loop, 'close_terminals', closed.extend):
            for i in range(6):
                with mock.patch.dict(os.environ, {'ORCA_TERMINAL_HANDLE': f'term_{i}'}):
                    self.run_('claim', session=f'S{i}')
                self.run_('yield', '--note', 'x', session=f'S{i}')
        self.assertEqual(closed, ['term_0', 'term_1'])

    def test_question_hook_only_for_the_unattended_session(self):
        self.run_('claim')
        for sid, denied in (('S1', True), ('other', False)):
            fake = mock.Mock(buffer=io.BytesIO(json.dumps({'session_id': sid}).encode()))
            with mock.patch.object(sys, 'stdin', fake):
                self.assertEqual('deny' in self.run_('hook-ask')[1], denied)


class Docswell(Base):
    def test_collect_and_mark(self):
        self.run_('claim')
        f = os.path.join(self.tmp.name, 'item.json')
        item = dict(repo='x-guide', pdf='slides/x.pdf', title='t', description='d', tags=['a'], web_url='https://e/x', articles=['x-guide'])
        write(f, {**item, 'web_url': ''})
        self.assertIn('missing: web_url', self.run_('docswell', '--add', f)[1])
        write(f, item)
        self.run_('docswell', '--add', f)
        self.assertEqual(self.run_('docswell', '--add', f)[1].count('waiting'), 1)
        self.assertEqual(self.run_('docswell', '--uploaded', '0', '--url', 'x')[0], 1)
        self.assertIn('0 uploaded', self.run_('docswell', '--uploaded', '0', '--url', 'https://www.docswell.com/s/6174/ZN7D3V')[1])


class Merge(unittest.TestCase):
    PR = dict(state='OPEN', isDraft=False, isCrossRepository=False, baseRefName='main', headRefName='feat/book-ops-x', mergeable='MERGEABLE',
              statusCheckRollup=[{'name': 'validate', 'conclusion': 'SUCCESS'}])
    FILES = ['articles/ops-x-guide.md', 'articles/ops-x-guide.review.yaml', 'platforms/note/public/ops-x-guide.md', 'social/posts/ops-x-2027-01.yaml',
             'images/ops-x/a.png', 'docs/records/reviews/zenn--ops-x-guide/ab12.json', 'lint/policies/review.json']

    def test_good(self):
        self.assertEqual(loop.merge_problems(self.PR, self.FILES, 'ops-x', True), [])

    def test_refused(self):
        bad = [({'headRefName': 'feat/other'}, self.FILES, True), ({'isCrossRepository': True}, self.FILES, True), ({'isDraft': True}, self.FILES, True),
               ({'statusCheckRollup': []}, self.FILES, True), ({'statusCheckRollup': [{'name': 'validate', 'conclusion': 'FAILURE'}]}, self.FILES, True),
               ({'mergeable': 'UNKNOWN'}, self.FILES, True), ({}, self.FILES, False), ({}, [], True)]
        bad += [({}, self.FILES + [f], True) for f in ('AGENTS.md', '.github/workflows/validate.yml', 'articles/jwt-claims-design-guide.md',
                                                       'scripts/x.mjs', 'images/ops-x/../../AGENTS.md')]
        for change, files, rule in bad:
            self.assertTrue(loop.merge_problems({**self.PR, **change}, files, 'ops-x', rule), (change, files[-1:], rule))

    def test_prose_policy_takes_only_this_books_types(self):
        rule = 'book-study-auto-merge ... lint/policies/prose.json'
        old = {'types': {'articles/other.md': '解説'}, 'max': 3}
        def check(new, rule=rule): return loop.prose_problems(json.dumps(old), json.dumps(new), 'ops-x', rule)
        mine = {**old['types'], 'articles/ops-x-guide.md': '解説', 'social/posts/ops-x-2027-01.yaml': '告知'}
        self.assertEqual(check({**old, 'types': mine}), [])
        self.assertTrue(check({**old, 'types': mine}, 'book-study-auto-merge'))      # the owner's rule must name the file
        self.assertTrue(check({'types': mine, 'max': 9}))                            # a loosened limit
        self.assertTrue(check({**old, 'types': {**mine, 'articles/other.md': '手順'}}))
        self.assertTrue(check({**old, 'types': {'articles/ops-x-guide.md': '解説'}}))  # dropped another manuscript
        self.assertTrue(check({'max': 3}))
        self.assertEqual(loop.merge_problems(self.PR, self.FILES + [loop.PROSE], 'ops-x', True), [])

    def test_switches(self):
        social = 'id: a\nstatus: ready\nlinkedin:\n  enabled: true\n  text: |-\n    x\n\n    y\nbluesky:\n  enabled: false\n'
        texts = {'articles/a.md': '---\npublished: true\n---\n', 'platforms/qiita/public/a.md': '---\nprivate: true\n---\nprivate: false\n',
                 'platforms/note/public/a.md': '---\nstatus: draft\n---\n', 'social/posts/a.yaml': social}
        self.assertEqual(set(loop.switched_on(texts)), {'zenn', 'linkedin'})
        texts['social/posts/a.yaml'] = social.replace('false', 'true')
        texts['platforms/qiita/public/a.md'] = "---\nprivate: false\nid: null\n---\n"
        texts['platforms/note/public/a.md'] = '---\nstatus: ready\n---\n'
        self.assertEqual(set(loop.switched_on(texts)), set(loop.CHANNELS))

    def test_tool_repositories(self):
        protected = loop.TOOL_REPOS['kusaka-ai-skills'][1]
        pr = {**self.PR, 'statusCheckRollup': []}
        self.assertEqual(loop.tool_problems(pr, ['plugins/slides/skills/slide-deck/SKILL.md'], 'ops-x', protected), [])
        self.assertTrue(loop.tool_problems(pr, ['scripts/lint-skills.mjs'], 'ops-x', protected))
        self.assertTrue(loop.tool_problems({**pr, 'headRefName': 'main'}, ['README.md'], 'ops-x', protected))
        self.assertTrue(loop.tool_problems({**pr, 'statusCheckRollup': [{'name': 'x', 'conclusion': 'FAILURE'}]}, ['README.md'], 'ops-x', protected))


if __name__ == '__main__':
    unittest.main()
