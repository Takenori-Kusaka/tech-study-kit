"""Actions of the article flow (stdlib only). They only read: the record is written by hand, publishing is the owner's merge.

It proves that each step was done on the current text. It cannot tell whether the article is good.
"""
import hashlib
import json
import os
import re
import sys
import unicodedata

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'publish'))
from actions import KIT, ROOT, SLUG, dirty, fetch, must, read, run  # noqa: E402

RECORDS = os.path.join(os.environ.get('FLOW_STATE') or os.path.join(KIT, '.loop', 'flows'), 'articles')
HUB = 'Takenori-Kusaka/publishing-hub'
TITLE_MAX, SNS = 40, ('linkedin', 'bluesky')


def load(payload):
    slug = payload['slug']
    if not re.fullmatch(SLUG, slug):
        raise ValueError(f'slug の形が違う: {slug}')
    got = read(os.path.join(RECORDS, f'{slug}.json'))
    if got is None:
        raise RuntimeError(f'記録が無い: {os.path.join(RECORDS, slug)}.json。形は playbook/12-phases.md')
    return got


def width(text):
    """Length in full-width characters, as Japanese titles are counted."""
    return sum(1 if unicodedata.east_asian_width(c) in 'WFA' else 0.5 for c in text)


def title_of(path):
    """Title of an article (front matter or first heading) or of the article a social post points to."""
    with open(path, encoding='utf-8') as f:
        m = re.search(r'^(?:\s*title:|#)\s*(.+?)\s*$', f.read(), re.M)
    return m.group(1).strip('"\'') if m else ''


def drafts(got):
    return list(dict.fromkeys(s['draft'] for s in got['sites'].values()))


def hashes(got):
    out = {}
    for d in drafts(got):
        with open(os.path.join(got['repo'], d), 'rb') as f:
            out[d] = hashlib.sha256(f.read().replace(b'\r\n', b'\n')).hexdigest()
    return out


def entry_problems(got):
    out = [f'{k} が空' for k in ('repo', 'inputs', 'sites') if not got.get(k)]
    if not all(n in SNS for n in got.get('sites') or {}):  # a post says what the page it points to says
        ideas = got.get('ideas') or []
        out += [] if len(ideas) >= 3 else [f'伝えたいことの案が {len(ideas)} 本（3 本から）']
        out += [f'{i} 番目の案: {k} が空' for i, d in enumerate(ideas, 1) for k in ('line', 'known', 'mine', 'when') if not d.get(k)]
        if got.get('picked') not in [d.get('line') for d in ideas]:
            out.append('picked が、案（ideas の line）の中に無い')
    for name, s in (got.get('sites') or {}).items():
        need = ('persona', 'message', 'opening', 'draft') + (() if name in SNS else ('references',))
        out += [f'{name}: {k} が空' for k in need if not s.get(k)]
        titles = s.get('titles') or []
        if name not in SNS and len(titles) < 3:
            out.append(f'{name}: 題の案が {len(titles)} 本（3 本から）')
        out += [f'{name}: 題が全角 {width(t):g} 字（{TITLE_MAX} 字まで）: {t}' for t in titles if width(t) > TITLE_MAX]
    firsts = [s['titles'][0] for s in (got.get('sites') or {}).values() if s.get('titles')]
    if len(firsts) != len(set(firsts)):
        out.append('別のサイトに、同じ題を使っている（読み手ごとに決める）')
    return out


def not_fixed(got):
    """Inputs of another phase that are not final: a file must be on main, a page must open."""
    out = []
    for i in got['inputs']:
        if i.startswith('https://'):
            ok = fetch(i) is not None
        else:
            name, _, path = i.partition('/')
            where = os.path.join(ROOT, name)
            ok = run('git', 'fetch', '-q', 'origin', 'main', cwd=where)[0] == 0 and run('git', 'cat-file', '-e', f'origin/main:{path}', cwd=where)[0] == 0
        if not ok:
            out.append(i)
    return out


def entry(payload, dry_run=False):
    if dry_run:
        return {}, '見ていない（dry_run）'
    got = load(payload)
    problems = entry_problems(got)
    if not problems:
        problems = [f'前のフェーズの成果が固まっていない: {i}' for i in not_fixed(got)]
    if problems:
        raise RuntimeError('本文に進めない: ' + ' ■ '.join(problems))
    return {}, '題材と入口がそろっている'


def review(payload, dry_run=False):
    if dry_run:
        return {'head': '', 'hashes': {}}, '見ていない（dry_run）'
    got, problems = load(payload), []
    repo = got['repo']
    missing = [d for d in drafts(got) if not os.path.isfile(os.path.join(repo, d))]
    if missing:
        raise RuntimeError('原稿が無い: ' + '、'.join(missing))
    for name, s in got['sites'].items():
        if name not in SNS and title_of(os.path.join(repo, s['draft'])) not in s['titles']:
            problems.append(f'{name}: 題が、案（titles）の中に無い')
        if not os.path.isfile(os.path.join(repo, re.sub(r'\.(md|ya?ml)$', '.review.yaml', s['draft']))):
            problems.append(f'{name}: 査読の記録（.review.yaml）が無い')
    if dirty(repo):
        problems.append('コミットしていない変更がある')
    # Publishing-hub's own gate ties every review record to the hash of the text (R1-R13).
    code, out = run('npm', 'run', 'check', cwd=repo)
    if code:
        problems.append('npm run check: ' + out[-500:].replace('\n', ' / '))
    if problems:
        raise RuntimeError('公開に進めない: ' + ' ■ '.join(problems))
    return {'head': must('git', 'rev-parse', 'HEAD', cwd=repo), 'hashes': hashes(got)}, '査読と検査が、今の版で通った'


def merge(payload, dry_run=False):
    if dry_run:
        return {'merged': True}, '見ていない（dry_run）'
    got = load(payload)
    if not got.get('pr'):
        raise RuntimeError('pr（PR の番号）が記録に無い。査読した版のまま push して PR を作る')
    pr = json.loads(must('gh', 'pr', 'view', str(got['pr']), '-R', HUB, '--json', 'state,headRefOid', cwd=KIT))
    if pr['state'] == 'CLOSED':
        raise RuntimeError(f"PR #{got['pr']} は却下された")
    if pr['headRefOid'] != payload['outputs']['review']['head']:
        raise RuntimeError('PR の版が、査読してユーザーに見せた版と違う')
    return {'merged': pr['state'] == 'MERGED'}, f"PR #{got['pr']} {pr['state']}"


def live(payload, dry_run=False):
    if dry_run:
        return {'waiting': ''}, '確かめていない（dry_run）'
    got = load(payload)
    if not got.get('prefix'):
        raise RuntimeError('prefix（原稿の名前の共通の頭）が記録に無い')
    _, out = run(sys.executable, os.path.join(KIT, 'scripts', 'book-loop', 'loop.py'), 'published', '--slug', got['prefix'], cwd=KIT)
    ok = set(re.findall(r'^(\S+) ok$', out, re.M))
    waiting = [c for c in got['sites'] if c not in ok]
    return {'waiting': ' '.join(waiting)}, '出ていない: ' + ' '.join(waiting) if waiting else '決めた媒体の全部に出た'


def reader(payload, dry_run=False):
    """The owner's words about the published page, kept as they came."""
    if dry_run:
        return {'ok': True}, '見ていない（dry_run）'
    ok = bool(load(payload).get('read_reply'))
    return {'ok': ok}, '読んだ言葉がある' if ok else '公開した記事を、ユーザーが読むのを待っている'
