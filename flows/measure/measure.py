"""Actions of the measure flow (stdlib only). They only read.

The plan lives in the casestudy repository as research/patterns.json. It must not mention an article: what is measured
is decided by what is unknown, not by what somebody wants to write.
"""
import itertools
import json
import os
import re
import sys

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'publish'))
from actions import ROOT, SLUG, must, read  # noqa: E402

FILE = 'research/patterns.json'
ARTICLE = ('claim', 'reader', 'article', 'title', '主張', '読者', '読み手', '記事')


def repo(payload):
    if not re.fullmatch(SLUG, payload['slug']):
        raise ValueError(f"slug の形が違う: {payload['slug']}")
    return os.path.join(ROOT, f"{payload['slug']}-casestudy")


def load(payload):
    got = read(os.path.join(repo(payload), FILE))
    if got is None:
        raise RuntimeError(f'{FILE} が無い。形は playbook/12-phases.md')
    return got


def key(at):
    return tuple(sorted(at.items()))


def pattern_problems(got):
    """Every combination of the factors is listed once, and is either measured or has a reason."""
    out = [f'{k} が空' for k in ('question', 'factors', 'patterns', 'cost') if not got.get(k)]
    if out:
        return out
    out += [f'記事の都合（{k}）は、実測の計画に書かない' for k in got if k in ARTICLE]
    names = list(got['factors'])
    want = {key(dict(zip(names, v))) for v in itertools.product(*got['factors'].values())}
    have = [key(p['at']) for p in got['patterns']]
    show = lambda keys: '、'.join('/'.join(v for _, v in k) for k in sorted(keys)[:5])  # noqa: E731
    if want - set(have):
        out.append(f'一覧に無い組み合わせが {len(want - set(have))} 件: {show(want - set(have))}')
    if set(have) - want:
        out.append(f'要因に無い組み合わせ: {show(set(have) - want)}')
    if len(have) != len(set(have)):
        out.append('同じ組み合わせが 2 回ある')
    out += [f"{show([key(p['at'])])}: 測る回数（runs）か、測らない理由（skip）の、どちらか 1 つを書く" for p in got['patterns'] if bool(p.get('runs')) == bool(p.get('skip'))]
    return out


def patterns(payload, dry_run=False):
    if dry_run:
        return {'ok': True}, '見ていない（dry_run）'
    got = load(payload)
    problems = pattern_problems(got)
    if problems:
        raise RuntimeError('一覧が足りない: ' + ' ■ '.join(problems))
    ok = bool(got.get('reply'))
    return {'ok': ok}, '一覧への返事がある' if ok else 'ユーザーの返事を待っている'


def results(payload, dry_run=False):
    if dry_run:
        return {}, '見ていない（dry_run）'
    got = load(payload)
    short = ['/'.join(p['at'].values()) for p in got['patterns'] if p.get('runs') and (p.get('done', 0) < p['runs'] or not p.get('result'))]
    problems = pattern_problems(got) + ([f"回数か結果が足りない（{len(short)} 件）: {'、'.join(short[:5])}"] if short else [])
    adopt = got.get('adopt') or {}
    problems += [f'adopt.{k} が空（{says}）' for k, says in (('what', '仕事に入れられる仕組みの場所。無ければ、無いと分かった理由'), ('effect', '入れる前と後の結果')) if not adopt.get(k)]
    if adopt.get('path') and not os.path.exists(os.path.join(repo(payload), adopt['path'])):
        problems.append(f"adopt.path が無い: {adopt['path']}")
    if problems:
        raise RuntimeError('測り終えていない: ' + ' ■ '.join(problems))
    return {}, f"{sum(1 for p in got['patterns'] if p.get('runs'))} 通りを測り終えた"


def kept(payload, dry_run=False):
    if dry_run:
        return {}, '見ていない（dry_run）'
    path = repo(payload)
    must('git', 'fetch', '-q', 'origin', 'main', cwd=path)
    if json.loads(must('git', 'show', f'origin/main:{FILE}', cwd=path)) != load(payload):
        raise RuntimeError(f'{FILE} が、手元と同じ形で main に無い')
    return {}, '効かなかった結果と、測らなかったものも記録に残った'
