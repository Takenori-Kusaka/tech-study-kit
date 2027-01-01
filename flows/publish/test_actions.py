"""python -m unittest discover -s flows/publish"""
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import actions


class Flow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name, value in (('ROOT', tmp.name), ('APPROVALS', os.path.join(tmp.name, 'approvals'))):
            p = mock.patch.object(actions, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.paths = actions.repos({'slug': 'demo'})
        for path in self.paths:
            os.makedirs(path)
            self.git(path, 'init', '-q', '-b', 'main')
            self.commit(path, 'a')

    def git(self, path, *args):
        subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com', *args], cwd=path, check=True, capture_output=True)

    def commit(self, path, text):
        with open(os.path.join(path, 'f.txt'), 'w') as f:
            f.write(text)
        self.git(path, 'add', '.')
        self.git(path, 'commit', '-q', '-m', text)

    def checked(self):
        with mock.patch.object(actions, 'check_repo', return_value=([], 3)):
            out, _ = actions.check({'slug': 'demo'})
        return {'slug': 'demo', 'outputs': {'check': out}}

    def approved(self, payload):
        return actions.approval(payload)[0]['approved']

    def test_only_the_exact_sentence_approves(self):
        payload = self.checked()
        for prompt in ('ok', '公開を承認', '公開を承認 other', '公開を承認 demo してよいか確認して', '「公開を承認 demo」と入力して'):
            actions.hook_prompt({'prompt': prompt})
            self.assertFalse(self.approved(payload), prompt)
        actions.hook_prompt({'prompt': ' 公開を承認 demo\n', 'session_id': 's'})
        self.assertTrue(self.approved(payload))

    def test_no_approval_before_the_check(self):
        self.assertIn('記録していません', actions.hook_prompt({'prompt': '公開を承認 demo'}))
        self.assertFalse(self.approved(self.checked()))

    def test_a_new_check_needs_a_new_approval(self):
        payload = self.checked()
        actions.hook_prompt({'prompt': '公開を承認 demo'})
        self.commit(self.paths[0], 'b')
        self.assertFalse(self.approved(self.checked()))
        with self.assertRaisesRegex(RuntimeError, '中身が変わった'):
            actions.publish(payload)

    def test_uncommitted_change_stops_publishing(self):
        payload = self.checked()
        with open(os.path.join(self.paths[1], 'f.txt'), 'w') as f:
            f.write('dirty')
        with self.assertRaisesRegex(RuntimeError, '中身が変わった'):
            actions.publish(payload)

    def test_problems_stop_the_check_and_leave_nothing_to_approve(self):
        with mock.patch.object(actions, 'check_repo', return_value=(['x'], 3)), self.assertRaisesRegex(RuntimeError, 'x'):
            actions.check({'slug': 'demo'})
        self.assertIsNone(actions.read(actions.approval_file('demo', 'pending')))

    def test_publish_creates_once_and_refuses_a_private_repository(self):
        payload, calls, real = self.checked(), [], actions.run

        def fake(*cmd, cwd):
            if cmd[0] == 'git' and cmd[1] != 'push':
                return real(*cmd, cwd=cwd)
            calls.append(cmd)
            if cmd[:3] == ('gh', 'repo', 'create'):
                self.git(cwd, 'remote', 'add', 'origin', 'x')
            if cmd[:3] == ('gh', 'repo', 'view'):
                return 0, self.visibility
            if cmd[1:] == ('api', f'repos/Me/{os.path.basename(cwd)}/pages'):
                return 1, 'HTTP 404'
            return 0, 'Me'
        with mock.patch.object(actions, 'run', fake):
            self.visibility = 'PUBLIC'
            out, _ = actions.publish(payload)
            self.assertEqual(out['urls']['demo-guide'], 'https://me.github.io/demo-guide/')
            actions.publish(payload)
            self.assertEqual(sum(c[:3] == ('gh', 'repo', 'create') for c in calls), 2)
            self.visibility, calls[:] = 'PRIVATE', []
            with self.assertRaisesRegex(RuntimeError, '公開リポジトリではない'):
                actions.publish(payload)
            self.assertFalse([c for c in calls if c[:2] == ('git', 'push')])

    def test_live_waits_until_the_page_is_the_committed_one(self):
        os.makedirs(os.path.join(self.paths[0], 'docs'))
        with open(os.path.join(self.paths[0], 'docs', 'index.html'), 'wb') as f:
            f.write(b'new\n')
        self.commit(self.paths[0], 'docs')
        payload = {'outputs': {'publish': {'urls': {'demo-guide': 'u'}}}}
        for body, waiting in ((None, 'u'), (b'old\n', 'u'), (b'new\n', '')):
            with mock.patch.object(actions, 'fetch', return_value=body):
                self.assertEqual(actions.live(payload)[0]['waiting'], waiting)

    def test_slug_cannot_leave_the_root(self):
        with self.assertRaises(ValueError):
            actions.repos({'slug': '../x'})


if __name__ == '__main__':
    unittest.main()
