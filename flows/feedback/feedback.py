"""Actions of the feedback flow (stdlib only). They only read: every write is done by hand or by the tools of each repository."""
import json
import os
import re
import sys

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'publish'))
from actions import KIT, ROOT, SLUG, must, read  # noqa: E402

# What one returned item is: claim id / PR number / path in the kit.
TARGETS = {'tech-study-kit': str, 'kusaka-books': str, 'kusaka-ai-skills': int, 'kusaka-brand': int}
OWNER = 'Takenori-Kusaka'


def record(payload):
    slug = payload['slug']
    if not re.fullmatch(SLUG, slug):
        raise ValueError(f'slug の形が違う: {slug}')
    return f'rounds/feedback/{slug}.json'


def load(payload):
    got = read(os.path.join(KIT, record(payload)))
    if got is None:
        raise RuntimeError(f'{record(payload)} が無い。形は playbook/11-feedback.md')
    return got


def on_main(repo_path, file):
    """Content of a file on the pushed main, or None."""
    must('git', 'fetch', '-q', 'origin', 'main', cwd=repo_path)
    if not must('git', 'ls-tree', '--name-only', 'origin/main', '--', file, cwd=repo_path):
        return None
    return must('git', 'show', f'origin/main:{file}', cwd=repo_path)


def sort_problems(got):
    problems = [] if got.get('repos') else ['repos（この回で公開したリポジトリ）が空']
    targets = got.get('targets', {})
    problems += [f'知らない戻し先: {t}' for t in targets if t not in TARGETS]
    for name, kind in TARGETS.items():
        t = targets.get(name, {})
        items, reason = t.get('returned'), t.get('none')
        if bool(items) == bool(reason):
            problems.append(f'{name}: 戻したもの（returned）か、戻さない理由（none）の、どちらか 1 つを書く')
        elif items and not all(type(i) is kind for i in items):
            problems.append(f'{name}: returned の形が違う（{kind.__name__} の一覧）')
        elif reason and len(reason) < 15:
            problems.append(f'{name}: 理由が短い。何を見て、なぜ戻さないかを書く')
    return problems


def sort(payload, dry_run=False):
    if dry_run:
        return {}, '見ていない（dry_run）'
    problems = sort_problems(load(payload))
    if problems:
        raise RuntimeError('仕分けが終わっていない: ' + ' ■ '.join(problems))
    return {}, '戻し先 4 つの仕分けがそろった'


def books(payload, dry_run=False):
    got = {} if dry_run else load(payload)
    want = [] if dry_run else got['targets']['kusaka-books'].get('returned')
    if not want:
        return {}, '索引には戻さない' if not dry_run else '見ていない（dry_run）'
    data = json.loads(on_main(os.path.join(ROOT, 'kusaka-books'), 'catalog/assets.json'))
    claims, repos = {c['id'] for c in data['claims']}, {a.get('repo') for a in data['assets']}
    missing = [c for c in want if c not in claims] + [r for r in got['repos'] if f'{OWNER}/{r}' not in repos]
    if missing:
        raise RuntimeError('索引の main に無い: ' + '、'.join(missing))
    return {}, f'索引に、リポジトリ {len(got["repos"])} 件と主張 {len(want)} 件がある'


def prs(payload, dry_run=False):
    if dry_run:
        return {'waiting': ''}, '見ていない（dry_run）'
    states = {}
    for name, kind in TARGETS.items():
        for n in (load(payload)['targets'][name].get('returned') or []) if kind is int else []:
            states[f'{name}#{n}'] = must('gh', 'pr', 'view', str(n), '-R', f'{OWNER}/{name}', '--json', 'state', '--jq', '.state', cwd=KIT)
    waiting = ' '.join(k for k, s in states.items() if s not in ('MERGED', 'CLOSED'))
    return {'waiting': waiting, 'states': states}, f'ユーザーの判断を待っている: {waiting}' if waiting else '開いたままの PR は無い'


def close(payload, dry_run=False):
    if dry_run:
        return {}, '見ていない（dry_run）'
    got, file = load(payload), record(payload)
    pushed = on_main(KIT, file)
    problems = [] if pushed and json.loads(pushed) == got else [f'{file} が、手元と同じ形で main に無い']
    problems += [f'main に無い: {p}' for p in got['targets']['tech-study-kit'].get('returned') or [] if on_main(KIT, p) is None]
    table = on_main(KIT, 'examples/projects.md') or ''
    problems += [f'examples/projects.md に {r} の行が無い' for r in got['repos'] if r not in table]
    if problems:
        raise RuntimeError('締めが終わっていない: ' + ' ■ '.join(problems))
    states = payload['outputs']['prs'].get('states', {})
    return {}, '戻し終えた。' + ('、'.join(f'{k} {s}' for k, s in states.items()) or 'PR は無し')
