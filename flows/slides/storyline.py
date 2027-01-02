"""Action of the slides flow (stdlib only). It only reads <slug>-guide/research/storyline.json."""
import os
import re
import sys

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'publish'))
from actions import ROOT, SLUG, read  # noqa: E402


def load(payload):
    if not re.fullmatch(SLUG, payload['slug']):
        raise ValueError(f"slug の形が違う: {payload['slug']}")
    got = read(os.path.join(ROOT, f"{payload['slug']}-guide", 'research', 'storyline.json'))
    if got is None:
        raise RuntimeError('research/storyline.json が無い。形は playbook/12-phases.md')
    return got


def storyline(payload, dry_run=False):
    if dry_run:
        return {'ok': True}, '見ていない（dry_run）'
    got = load(payload)
    bad = [f'{k} が空' for k in ('decisions', 'review_points', 'steps') if not got.get(k)]
    bad += [f'{i}: say（言うこと）か because（根拠の所在）が空' for i, s in enumerate(got.get('steps') or [], 1) if not s.get('say') or not s.get('because')]
    if bad:
        raise RuntimeError('筋が足りない: ' + ' ■ '.join(bad))
    ok = bool(got.get('reply'))
    return {'ok': ok}, '返事がある' if ok else 'ユーザーの返事を待っている'
