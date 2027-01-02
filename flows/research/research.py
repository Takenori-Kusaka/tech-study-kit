"""Actions of the research flow (stdlib only). They only read <slug>-guide/research/findings.json."""
import json
import os
import re
import sys

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'publish'))
from actions import ROOT, SLUG, must, read  # noqa: E402

FILE = 'research/findings.json'
STATUS = ('裏付けあり', '割れている', '不明')
KINDS = ('書籍', '標準', '公式', '論文', '事例', '実測')


def repo(payload):
    if not re.fullmatch(SLUG, payload['slug']):
        raise ValueError(f"slug の形が違う: {payload['slug']}")
    return os.path.join(ROOT, f"{payload['slug']}-guide")


def load(payload):
    got = read(os.path.join(repo(payload), FILE))
    if got is None:
        raise RuntimeError(f'{FILE} が無い。形は playbook/12-phases.md')
    return got


def problems(got):
    out = [f'{k} が空' for k in ('question', 'findings') if not got.get(k)]
    kinds = set()
    for i, f in enumerate(got.get('findings') or [], 1):
        sources = f.get('sources') or []
        kinds |= {s.get('kind') for s in sources}
        if not f.get('finding') or f.get('status') not in STATUS:
            out.append(f"{i}: finding か status（{'・'.join(STATUS)}）が無い")
        if f.get('status') == '裏付けあり' and len({s.get('where') for s in sources}) < 2:
            out.append(f'{i}: 裏付けが 2 つ未満')
        if not f.get('counter'):
            out.append(f'{i}: counter（反対の根拠。探して無ければ、どこを探したか）が無い')
        out += [f'{i}: 出どころに kind・where・checked（YYYY-MM-DD）がそろっていない' for s in sources
                if s.get('kind') not in KINDS or not s.get('where') or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', s.get('checked', ''))]
    if got.get('findings') and '書籍' not in kinds and not got.get('no_book'):
        out.append('書籍の裏付けが無い（使わないなら、no_book に理由）')
    return out


def findings(payload, dry_run=False):
    if dry_run:
        return {'ok': True}, '見ていない（dry_run）'
    got = load(payload)
    bad = problems(got)
    if bad:
        raise RuntimeError('裏付けが足りない: ' + ' ■ '.join(bad[:10]))
    ok = bool(got.get('reply'))
    return {'ok': ok}, '返事がある' if ok else 'ユーザーの返事を待っている'


def kept(payload, dry_run=False):
    if dry_run:
        return {}, '見ていない（dry_run）'
    path = repo(payload)
    must('git', 'fetch', '-q', 'origin', 'main', cwd=path)
    if json.loads(must('git', 'show', f'origin/main:{FILE}', cwd=path)) != load(payload):
        raise RuntimeError(f'{FILE} が、手元と同じ形で main に無い')
    return {}, '次のフェーズが使える形で固まった'
