"""Actions of the publish flow, and the hook that records the user's approval (stdlib only).

  python actions.py hook-prompt   UserPromptSubmit hook: 「公開を承認 <slug>」 typed by the user becomes an approval
"""
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from glob import glob

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ROOT = os.environ.get('FLOW_ROOT') or os.path.dirname(KIT)
APPROVALS = os.path.join(os.environ.get('FLOW_STATE') or os.path.join(KIT, '.loop', 'flows'), 'approvals')
SLUG = r'[a-z0-9][a-z0-9-]*'


def run(*cmd, cwd):
    """Return (exit code, output). The name is resolved first because npm and node are .cmd files on some PCs."""
    r = subprocess.run([shutil.which(cmd[0]) or cmd[0], *cmd[1:]], cwd=cwd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    return r.returncode, (r.stdout + r.stderr).strip()


def must(*cmd, cwd):
    code, out = run(*cmd, cwd=cwd)
    if code:
        raise RuntimeError(f"{' '.join(cmd)}: {out[-600:]}")
    return out


def repos(payload):
    slug = payload['slug']
    if not re.fullmatch(SLUG, slug):
        raise ValueError(f'slug の形が違う: {slug}')
    return [os.path.join(ROOT, f'{slug}-{kind}') for kind in ('guide', 'casestudy')]


def heads(paths):
    return {os.path.basename(p): must('git', 'rev-parse', 'HEAD', cwd=p) for p in paths}


def approval_file(slug, kind):
    return os.path.join(APPROVALS, f'{slug}.{kind}.json')


def read(path):
    if not os.path.isfile(path):
        return None
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def dirty(path):
    # Not "git status": with autocrlf it also lists files whose line endings alone were rewritten.
    return run('git', 'diff', '--quiet', 'HEAD', cwd=path)[0] != 0 or bool(must('git', 'ls-files', '--others', '--exclude-standard', cwd=path))


def tail(out):
    bad = [line.strip() for line in out.splitlines() if '✖' in line]
    return ' / '.join(bad[:8]) or out[-400:]


def check_repo(path, guide):
    """Return (problems, slide count) of one repository at its current commit."""
    name, problems, slides = os.path.basename(path), [], 0
    decks = glob(os.path.join(path, 'slides', '*', 'deck.json'))
    tools = os.path.join(path, 'scripts', 'slides')
    if not decks:
        problems.append('slides/<題材>/deck.json が無い')
    elif not os.path.isfile(os.path.join(tools, 'reviews.mjs')):
        problems.append('scripts/slides/reviews.mjs が無い（直近の回のリポジトリから写す）')
    else:
        if not os.path.isdir(os.path.join(path, 'node_modules')):
            must('npm', 'ci', cwd=path)
        for deck in decks:
            topic = os.path.basename(os.path.dirname(deck))
            code, out = run('node', 'scripts/slides/reviews.mjs', topic, cwd=path)
            if code:
                problems.append(f'点検の記録（{topic}）: {tail(out)}')
            code, out = run('node', 'scripts/slides/run.mjs', topic, '--qa', cwd=path)
            if code:
                problems.append(f'組み立てと検査（{topic}）: {tail(out)}')
                continue
            with open(os.path.join(path, '.tmp', 'slides', topic, 'qa', 'overflow.txt'), encoding='utf-8-sig') as f:
                over = [line for line in f.read().splitlines() if line.strip()]
            if over:
                problems.append(f'はみ出し・重なり（{topic}）{len(over)} 件: ' + ' / '.join(over[:5]))
            slides += read(os.path.join(os.path.dirname(deck), 'meta.json'))['slides']
        web = len(glob(os.path.join(path, 'docs', 'slides', 's*.webp')))
        if web != slides:
            problems.append(f'Web 版が {web} 枚で、原稿の {slides} 枚と違う（docs/ を作り直す）')
    tool = os.path.join(guide, 'tools', 'prepublish_check.py')
    if not os.path.isfile(tool):
        problems.append('ガイドに tools/prepublish_check.py が無い（直近の回のリポジトリから写す）')
    else:
        code, out = run(sys.executable, tool, cwd=path)
        if code or not re.search(r'\bproblems 0\b', out):
            problems.append('公開前の検査: ' + out[-600:])
    if path == guide and not re.search(r'(^|/)reviews/expert', must('git', 'ls-files', cwd=path), re.M):
        problems.append('専門家レビューの記録（reviews/expert*.md）が無い')
    # Last, because the build above rewrites tracked files when they were stale.
    if dirty(path):
        problems.append('コミットしていない変更がある（検査が meta.json を書き直した場合を含む）')
    if must('git', 'branch', '--show-current', cwd=path) != 'main':
        problems.append('main の枝ではない')
    return [f'{name}: {p}' for p in problems], slides


def check(payload, dry_run=False):
    paths = repos(payload)
    if dry_run:
        return {'heads': {}, 'slides': {}}, '点検はしていない（dry_run）'
    missing = [p for p in paths if not os.path.isdir(os.path.join(p, '.git'))]
    if missing:
        raise RuntimeError('リポジトリが無い: ' + ', '.join(missing))
    for kind in ('pending', 'approved'):  # an approval belongs to one check; a new check needs a new one
        if os.path.isfile(approval_file(payload['slug'], kind)):
            os.remove(approval_file(payload['slug'], kind))
    problems, slides = [], {}
    for p in paths:
        found, slides[os.path.basename(p)] = check_repo(p, paths[0])
        problems += found
    if problems:
        raise RuntimeError('公開できない点が残っている: ' + ' ■ '.join(problems))  # one line: the CLI shows only the first
    checked = {'heads': heads(paths), 'slides': slides}
    write(approval_file(payload['slug'], 'pending'), checked)
    return checked, '点検を通った: ' + '、'.join(f'{k} {v} 枚' for k, v in slides.items())


def approval(payload, dry_run=False):
    if dry_run:
        return {'approved': True}, '承認は確かめていない（dry_run）'
    got = read(approval_file(payload['slug'], 'approved'))
    ok = bool(got) and got['heads'] == payload['outputs']['check']['heads']
    return {'approved': ok}, '承認を確かめた' if ok else 'ユーザーの承認を待っている'


def publish(payload, dry_run=False):
    paths = repos(payload)
    if dry_run:
        return {'urls': {}}, '公開していない（dry_run）'
    if heads(paths) != payload['outputs']['check']['heads'] or any(dirty(p) for p in paths):
        raise RuntimeError('点検の後に中身が変わった。rewind --from_stage=check で、点検と承認をやり直す')
    owner, urls = must('gh', 'api', 'user', '--jq', '.login', cwd=ROOT), {}
    for p in paths:
        name = os.path.basename(p)
        full = f'{owner}/{name}'
        if 'origin' not in must('git', 'remote', cwd=p).split():
            must('gh', 'repo', 'create', full, '--public', '--source', '.', '--remote', 'origin', cwd=p)
        if must('gh', 'repo', 'view', full, '--json', 'visibility', '--jq', '.visibility', cwd=p) != 'PUBLIC':
            raise RuntimeError(f'{full} が公開リポジトリではない。公開範囲はユーザーが変える')
        must('git', 'push', '-u', 'origin', 'main', cwd=p)
        code, out = run('gh', 'api', f'repos/{full}/pages', cwd=p)
        if code and '404' not in out:
            raise RuntimeError(f'{full} の Pages を確かめられない: {out[-300:]}')
        if code:
            must('gh', 'api', '-X', 'POST', f'repos/{full}/pages', '-f', 'source[branch]=main', '-f', 'source[path]=/docs', cwd=p)
        urls[name] = f'https://{owner.lower()}.github.io/{name}/'
    return {'urls': urls}, '公開した: ' + ' '.join(urls.values())


def fetch(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'Cache-Control': 'no-cache'}), timeout=20) as r:
            return r.read()
    except (urllib.error.URLError, TimeoutError):
        return None


def live(payload, dry_run=False):
    if dry_run:
        return {'waiting': ''}, '確かめていない（dry_run）'
    waiting = []
    for name, url in payload['outputs']['publish']['urls'].items():
        want = subprocess.run(['git', 'show', 'HEAD:docs/index.html'], cwd=os.path.join(ROOT, name), capture_output=True, check=True).stdout
        if fetch(url) != want:
            waiting.append(url)
    return {'waiting': ' '.join(waiting)}, '反映を待っている: ' + ' '.join(waiting) if waiting else 'Web 版が手元と一致した'


def hook_prompt(event):
    """Return the context to add, or None when the prompt is not an approval."""
    m = re.fullmatch(rf'公開を承認\s+({SLUG})', event.get('prompt', '').strip())
    if not m:
        return None
    slug = m.group(1)
    pending = read(approval_file(slug, 'pending'))
    if not pending:
        return f'{slug} には、承認を待っている点検がありません。承認は記録していません。点検を先に通してください。'
    write(approval_file(slug, 'approved'), {**pending, 'session': event.get('session_id'), 'at': datetime.now(timezone.utc).isoformat()})
    return f'{slug} の公開の承認を記録しました。bash scripts/flow.sh resume --log_id=publish-{slug} で公開へ進めます。'


if __name__ == '__main__':
    if sys.argv[1:] != ['hook-prompt']:
        sys.exit(__doc__)
    text = hook_prompt(json.loads(sys.stdin.buffer.read().decode('utf-8') or '{}'))
    if text:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'UserPromptSubmit', 'additionalContext': text}}))
