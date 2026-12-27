"""Book rounds: decides when the next stage may start, and records who is working on what.

Standard library only. The gate runs as an Orca automation precheck and never calls a model.

  gate        exit 0 = start a session now, 1 = nothing to do (the reason is logged)
  claim       the session takes the current stage; prints the assignment as JSON
  done        the stage is complete; moves to the next stage or closes the book
  approve     the user has reviewed a book marked review_before_publish; publishing may start
  channel     leave out Qiita or note with a reason, or record a channel that waits for the user
  hold        Zenn held the article back (its limit): close the stage, it comes out with the next merge
  published   check that the book is out on all five channels
  yield       the stage needs another session; progress was saved
  busy        keep the claim alive until a time (a long run with a silent transcript)
  defer       do not start anything before a time (e.g. waiting for a published page)
  human       add / clear an item only the owner can do
  block       stop until the owner resumes
  pause / resume / status
  merge       check a pull request of the current book against the rules, then merge it
  docswell    collect slides for the next batch upload (needs the owner's login), list them, or mark one as done
  hook-ask    PreToolUse hook: refuses AskUserQuestion in a claimed (unattended) session
"""
import argparse, contextlib, glob, json, os, re, subprocess, sys, tempfile, time, urllib.request
from datetime import datetime, timedelta, timezone

KIT = os.environ.get('BOOK_LOOP_KIT') or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
QUEUE = os.path.join(KIT, 'rounds', 'queue.json')
DIR = os.path.join(KIT, '.loop')
STATE = os.path.join(DIR, 'state.json')
LOG = os.path.join(DIR, 'loop.log')
PROJECTS = os.environ.get('BOOK_LOOP_PROJECTS') or os.path.expanduser('~/.claude/projects')
USAGE = os.environ.get('BOOK_LOOP_USAGE') or os.path.join(os.environ.get('APPDATA', ''), 'orca', 'orca-usage-readings.json')
JST = timezone(timedelta(hours=9))
IDLE = timedelta(minutes=25)        # a transcript silent for longer than this is not working
AFTER_RESET = timedelta(minutes=30)  # Claude Code may continue by itself after a reset
MAX_ATTEMPTS = 5                     # the fifth attempt diagnoses instead of repeating
KEEP_TERMINALS = 3                   # finished sessions left open to read; each one holds memory
MAX_LAUNCHES = 4                     # launches in a row that never claimed

STAGES = ['s01-claims', 's02-research', 's03-plan', 's04-bench', 's05-measure', 's06-guide', 's07-guide-review',
          's08-casestudy-deck', 's09-article', 's10-review', 's11-publish', 's12-merge', 's13-feedback']
PUBLISH = 's11-publish'
LABELS = dict(zip(STAGES, ['本の読解', '調査', '題材と計画', '実験の準備', '実測', 'ガイドの作成', 'ガイドの点検', 'ケーススタディの作成と点検',
                           '記事の原稿', '最終レビュー', '公開', '記事のマージ', '道具への反映']))


def now():
    v = os.environ.get('BOOK_LOOP_NOW')
    return parse(v) if v else datetime.now(JST)


def parse(s):
    d = datetime.fromisoformat(s)
    return d if d.tzinfo else d.replace(tzinfo=JST)


def stamp(d=None):
    return (d or now()).astimezone(JST).isoformat(timespec='minutes')


def week_start(d):
    """The latest Wednesday 12:00 JST, when the weekly limit resets."""
    d = d.astimezone(JST)
    w = (d - timedelta(days=(d.weekday() - 2) % 7)).replace(hour=12, minute=0, second=0, microsecond=0)
    return w if w <= d else w - timedelta(days=7)


def read_json(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def load_queue():
    return read_json(QUEUE)


def empty():
    return {'paused': True, 'not_before': None, 'book': None, 'stage': None, 'last_book_started': None, 'attempts': 0,
            'launches': 0, 'defer_until': None, 'blocked': None, 'active': None, 'finished': [], 'approved': [], 'channels': {}, 'held': {}, 'human': [], 'history': [], 'terminals': []}


def load():
    if not os.path.exists(STATE):
        return empty()
    with open(STATE, encoding='utf-8') as f:
        return {**empty(), **json.load(f)}


def save(st):
    tmp = STATE + '.tmp'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    os.replace(tmp, STATE)


def log(msg):
    os.makedirs(DIR, exist_ok=True)
    with open(LOG, 'a', encoding='utf-8', newline='\n') as f:
        f.write(f'{stamp()} {msg}\n')


@contextlib.contextmanager
def locked():
    os.makedirs(DIR, exist_ok=True)
    path = os.path.join(DIR, 'lock')
    for _ in range(100):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL)
            break
        except (FileExistsError, PermissionError):
            with contextlib.suppress(OSError):
                if time.time() - os.path.getmtime(path) > 60:
                    os.remove(path)
            time.sleep(0.1)
    else:
        sys.exit('state is locked')
    try:
        yield
    finally:
        os.close(fd)
        with contextlib.suppress(OSError):
            os.remove(path)


def transcripts(sid):
    base = glob.glob(os.path.join(PROJECTS, '*', sid + '.jsonl'))
    return base, base + glob.glob(os.path.join(PROJECTS, '*', sid, '**', '*.jsonl'), recursive=True)


def last_activity(active):
    times = [parse(active['claimed_at'])]
    for p in transcripts(active['session'])[1]:
        with contextlib.suppress(OSError):
            times.append(datetime.fromtimestamp(os.path.getmtime(p), JST))
    return max(times)


def limit_reset(active):
    """Reset time if the last turn of the session ended at a usage limit, else None."""
    for p in transcripts(active['session'])[0]:
        with open(p, 'rb') as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 400_000))
            lines = f.read().decode('utf-8', 'replace').splitlines()
        for line in reversed(lines):
            try:
                o = json.loads(line)
            except ValueError:
                continue
            if o.get('type') not in ('user', 'assistant') or o.get('isSidechain'):
                continue
            if o.get('apiError') != 'usage_limit_reached':
                return None
            at = ((o.get('apiErrorParams') or {}).get('rate_limit_info') or {}).get('resetsAt')
            return datetime.fromtimestamp(at, JST) if at else None
    return None


def usage_full(model, limit):
    """Weekly use from the readings Orca keeps. Unknown counts as not full: the transcript check still applies."""
    try:
        with open(USAGE, encoding='utf-8') as f:
            series = json.load(f)['series']
    except (OSError, ValueError, KeyError):
        return None
    names = ['weekly'] + (['fableWeekly'] if 'fable' in model else [])
    for n in names:
        pts = (series.get('local|claude|default|' + n) or {}).get('points') or []
        if pts:
            _, pct, reset = pts[-1]
            if pct >= limit and datetime.fromtimestamp(reset, JST) > now():
                return f'{n} {pct}%, resets {stamp(datetime.fromtimestamp(reset, JST))}'
    return None


def next_book(st, q):
    done = {f['id'] for f in st['finished']}
    return next((b for b in q['books'] if b['status'] == 'queued' and b['id'] not in done), None)


def needs_approval(st, q):
    book = next((b for b in q['books'] if b['id'] == st['book']), {})
    return bool(st['stage'] == PUBLISH and book.get('review_before_publish') and st['book'] not in st['approved'])


def decide(st, q):
    """Return (start?, reason)."""
    t = now()
    if st['paused']:
        return False, 'paused'
    if st['blocked']:
        return False, 'blocked: ' + st['blocked']
    if needs_approval(st, q):
        return False, f"waiting for the user to review book {st['book']} before publishing"
    if st['not_before'] and t < parse(st['not_before']):
        return False, 'not before ' + st['not_before']
    if st['defer_until'] and t < parse(st['defer_until']):
        return False, 'deferred until ' + st['defer_until']
    a = st['active']
    if a:
        if a.get('busy_until') and t < parse(a['busy_until']):
            return False, 'working (long run) until ' + a['busy_until']
        if t - last_activity(a) < IDLE:
            return False, f"working: {st['book']} {st['stage']}"
        reset = limit_reset(a)
        if reset and t < reset + AFTER_RESET:
            return False, 'usage limit, resets ' + stamp(reset)
    full = usage_full(q['settings']['model'], q['settings']['stop_at_percent'])
    if full:
        return False, 'usage limit: ' + full
    if st['launches'] >= MAX_LAUNCHES:
        return False, 'BLOCK sessions start but never claim a stage'
    if st['book']:
        if st['attempts'] > MAX_ATTEMPTS:
            return False, f"BLOCK {st['book']} {st['stage']} stopped {st['attempts']} times"
        return True, f"{'resume' if a else 'start'} {st['book']} {st['stage']}"
    b = next_book(st, q)
    if not b:
        return False, 'no book left'
    if st['last_book_started'] and parse(st['last_book_started']) >= week_start(t):
        return False, 'this week already had its book; next one after the Wednesday reset'
    return True, 'new book ' + b['id']


def cmd_gate(a):
    with locked():
        st, q = load(), load_queue()
        ok, why = decide(st, q)
        if why.startswith('BLOCK '):
            st['blocked'] = why[6:]
            st['human'].append({'at': stamp(), 'what': 'ループが止まった: ' + why[6:]})
            save(st)
        elif ok and not a.dry_run:
            st['launches'] += 1
            save(st)
    log(f"gate {'START' if ok else 'skip'}: {why}")
    print(why)
    return 0 if ok else 1


def close_terminals(handles):
    for h in handles:
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            subprocess.run(['orca', 'terminal', 'close', '--terminal', h, '--tab'], capture_output=True, timeout=20, shell=os.name == 'nt')
            log('closed finished terminal ' + h)


def session_id(a):
    sid = a.session or os.environ.get('CLAUDE_CODE_SESSION_ID')
    if not sid:
        sys.exit('no session id')
    return sid


def cmd_claim(a):
    sid, handle, old = session_id(a), os.environ.get('ORCA_TERMINAL_HANDLE'), []
    with locked():
        st, q = load(), load_queue()
        cur = st['active']
        if not (cur and cur['session'] == sid):
            ok, why = decide(st, q)
            if not ok:
                print(json.dumps({'claimed': False, 'reason': why}, ensure_ascii=False))
                return 1
            if not st['book']:
                st.update(book=next_book(st, q)['id'], stage=STAGES[0], attempts=0, last_book_started=stamp())
            if cur is None or not limit_reset(cur):
                st['attempts'] += 1
            st['active'] = {'session': sid, 'claimed_at': stamp()}
            st.update(launches=0, defer_until=None)
            if handle and re.fullmatch(r'[\w-]+', handle):
                terminals = [h for h in st['terminals'] if h != handle] + [handle]
                old, st['terminals'] = terminals[:-KEEP_TERMINALS - 1], terminals[-KEEP_TERMINALS - 1:]
            save(st)
    close_terminals(old)
    rename_tab(handle, f"▶ 本{st['book']} {place(st)}")
    book = next(b for b in q['books'] if b['id'] == st['book'])
    log(f"claim {st['book']} {st['stage']} attempt {st['attempts']} by {sid[:8]}")
    print(json.dumps({'claimed': True, 'mode': 'diagnose' if st['attempts'] >= MAX_ATTEMPTS else 'work', 'stage': st['stage'],
                      'attempt': st['attempts'], 'kit': KIT.replace('\\', '/'), 'book': book, 'settings': q['settings'],
                      'held': st['held'], 'human': st['human']}, ensure_ascii=False, indent=1))
    return 0


def owned(a):
    st = load()
    if not st['active'] or st['active']['session'] != session_id(a):
        sys.exit('this session does not hold the stage; stop working and end the turn')
    return st


def place(st):
    return f"{STAGES.index(st['stage']) + 1}/{len(STAGES)} {LABELS[st['stage']]}"


def rename_tab(handle, title):
    """Always by handle: without one Orca renames whichever tab has the focus."""
    if handle and re.fullmatch(r'[\w-]+', handle):
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            subprocess.run(['orca', 'terminal', 'rename', '--terminal', handle, '--title', title], capture_output=True, timeout=20)


def closing(st, q, head):
    """Print the lines the session must show last, so that a finished tab does not look like a stalled one."""
    t = now().astimezone(JST)
    tick = t.replace(minute=0, second=0, microsecond=0) + timedelta(minutes=30 * (t.minute // 30 + 1))
    ok, why = decide(st, q)
    mine = 'なし'
    if needs_approval(st, q):
        after, mine = 'あなたの確認を待って止まる', f"公開前の確認。{st['human'][-1]['what']}"
    elif st['blocked']:
        after, mine = '止まっている', st['blocked']
    elif not st['book']:
        b = next_book(st, q)
        start = max(tick, week_start(t) + timedelta(days=7)) if not ok else tick
        after = f"次の本『{b['title']}』を {start:%m/%d %H:%M} 以降に自動で始める" if b else '残りの本は無い'
    else:
        at = max(tick, parse(st['defer_until'])) if st['defer_until'] else tick
        after = f"{place(st)}。{at:%m/%d %H:%M} ごろ、新しいタブで自動で始まる" + ('' if ok or st['defer_until'] else f'（いまは待ち: {why}）')
    if mine == 'なし' and st['human']:
        mine = f"{len(st['human'])} 件（/book-study status で見られる）"
    print('--- 最後のメッセージの末尾に、次の 4 行をそのまま載せる ---')
    print(f'**{head}。このタブの役目は終わりました（止まったのではありません）**\n- 次：{after}\n- あなたの作業：{mine}\n- 全体の状況：`/book-study status`')
    rename_tab(os.environ.get('ORCA_TERMINAL_HANDLE'), '✔ ' + head)


def cmd_done(a):
    with locked():
        st, q = owned(a), load_queue()
        if a.stage != st['stage']:
            sys.exit(f"current stage is {st['stage']}")
        head = f"本{st['book']} {place(st)} 完了"
        ahead = {**st, 'stage': (STAGES + [None])[STAGES.index(st['stage']) + 1]}
        if needs_approval(ahead, q) and not (a.review and os.path.isfile(a.review)):
            sys.exit('the user reviews this book next: write the review request (playbook/09) and give it with --review FILE')
        if a.stage == 's12-merge':
            missing = {c: why for c, why in unpublished(slug_of(st, q), q).items() if c not in {**st['channels'].get(st['book'], {}), **dict.fromkeys(st['held'].get(st['book'], []))}}
            if missing:
                sys.exit('not published yet: ' + '; '.join(f'{c} ({why})' for c, why in missing.items()))
        st['history'].append({'book': st['book'], 'stage': st['stage'], 'at': stamp(), 'attempts': st['attempts'], 'note': a.note})
        i = STAGES.index(st['stage']) + 1
        if i < len(STAGES):
            st['stage'] = STAGES[i]
        else:
            st['finished'].append({'id': st['book'], 'at': stamp()})
            st.update(book=None, stage=None)
        st.update(active=None, attempts=0)
        if needs_approval(st, q):
            st['human'].append({'at': stamp(), 'what': f"本 {st['book']} の公開前の確認。説明と見るもの: {os.path.abspath(a.review)} 。よければ /book-study approve"})
        save(st)
    log(f'done {a.stage}: {a.note}')
    closing(st, q, head)
    return 0


def cmd_approve(a):
    with locked():
        st = load()
        if not needs_approval(st, load_queue()):
            sys.exit('no book is waiting for approval')
        st['approved'].append(st['book'])
        st['human'] = [h for h in st['human'] if not h['what'].startswith(f"本 {st['book']} の公開前の確認")]
        save(st)
    log('approved ' + st['book'])
    print('approved', st['book'])
    return 0


def cmd_yield(a):
    with locked():
        st = owned(a)
        st.update(active=None, attempts=0)
        save(st)
    log('yield: ' + a.note)
    closing(st, load_queue(), f"本{st['book']} {place(st)} 途中で交代")
    return 0


def cmd_busy(a):
    until = min(parse(a.until), now() + timedelta(hours=6))
    with locked():
        st = owned(a)
        st['active']['busy_until'] = stamp(until)
        save(st)
    log(f'busy until {stamp(until)}: {a.reason}')
    return 0


def cmd_defer(a):
    with locked():
        st = owned(a)
        st.update(defer_until=stamp(parse(a.until)), active=None, attempts=0)
        save(st)
    log(f'defer until {a.until}: {a.reason}')
    closing(st, load_queue(), f"本{st['book']} {place(st)} 待ち")
    return 0


def cmd_human(a):
    with locked():
        st = load()
        if a.clear is not None:
            st['human'].pop(a.clear)
        elif a.add:
            st['human'].append({'at': stamp(), 'what': a.add})
        save(st)
    for i, h in enumerate(st['human']):
        print(i, h['at'], h['what'])
    return 0


def cmd_docswell(a):
    path = os.path.join(KIT, 'rounds', 'docswell.json')
    with locked():
        items = read_json(path) if os.path.exists(path) else []
        if a.add:
            st = owned(a)
            with open(a.add, encoding='utf-8') as f:
                item = json.load(f)
            missing = [k for k in ('repo', 'pdf', 'title', 'description', 'tags', 'web_url', 'articles') if not item.get(k)]
            if missing:
                sys.exit('missing: ' + ', '.join(missing))
            items = [i for i in items if (i['repo'], i['pdf']) != (item['repo'], item['pdf'])]
            items.append({**item, 'book': st['book'], 'added': stamp(), 'docswell_url': item.get('docswell_url'), 'status': 'waiting'})
        elif a.uploaded is not None:
            if not re.fullmatch(r'https://www\.docswell\.com/s/[\w-]+/[\w-]+', a.url or ''):
                sys.exit('give the public Docswell address with --url')
            items[a.uploaded].update(status='uploaded', docswell_url=a.url, uploaded=stamp())
        if a.add or a.uploaded is not None:
            with open(path, 'w', encoding='utf-8', newline='\n') as f:
                json.dump(items, f, ensure_ascii=False, indent=1)
    for i, x in enumerate(items):
        print(i, x['status'], x['repo'], x['pdf'], x['title'], x['docswell_url'] or '')
    return 0


def cmd_block(a):
    with locked():
        st = owned(a)
        st.update(blocked=a.reason, active=None)
        st['human'].append({'at': stamp(), 'what': '止めた: ' + a.reason})
        save(st)
    log('block: ' + a.reason)
    closing(st, load_queue(), f"本{st['book']} {place(st)} 停止")
    return 0


def cmd_pause(a):
    with locked():
        st = load()
        st['paused'] = True
        save(st)
    log('paused')
    return 0


def cmd_resume(a):
    with locked():
        st = load()
        st.update(paused=False, blocked=None, launches=0, attempts=0)
        if a.not_before:
            st['not_before'] = stamp(parse(a.not_before))
        save(st)
    log(f"resumed (not before {st['not_before']})")
    return 0


def cmd_status(a):
    st, q = load(), load_queue()
    ok, why = decide(st, q)
    done = {f['id'] for f in st['finished']}
    left = [b for b in q['books'] if b['status'] == 'queued' and b['id'] not in done]
    print(f"いま: {'本' + st['book'] + ' ' + place(st) if st['book'] else '(本なし)'} / 判定: {'開始できる' if ok else '待ち'} ({why})")
    print(f"完了 {len(done)} 冊 / 残り {len(left)} 冊 / 次: {left[0]['title'] if left else 'なし'}")
    for h in st['history'][-5:]:
        print(f"  済 {h['at']} {h['book']} {h['stage']} — {h['note']}")
    path = os.path.join(KIT, 'rounds', 'docswell.json')
    waiting = [x for x in read_json(path) if x['status'] == 'waiting'] if os.path.exists(path) else []
    print(f'  Docswell のまとめ公開を待つスライド: {len(waiting)} 件')
    for c, why in st['channels'].get(st['book'], {}).items():
        print(f'  出さない・待ちの媒体 {c}: {why}')
    for b, cs in st['held'].items():
        print(f"  次のマージで公開される待ち: 本{b} {', '.join(cs)}")
    for i, h in enumerate(st['human']):
        print(f"  人の作業 {i}: {h['what']}")
    return 0


# --- merge -----------------------------------------------------------------------------------------------------

MARKER = 'book-study-auto-merge'  # the rule must exist in AGENTS.md on main before anything is merged


def allowed(path, slug):
    s = re.escape(slug)
    return '..' not in path and any(re.fullmatch(p, path) for p in (
        rf'articles/{s}[\w.-]*', rf'platforms/(note|qiita)/public/{s}[\w.-]*', rf'social/posts/{s}[\w.-]*',
        rf'images/(slides/)?{s}[\w-]*/[\w./-]+', rf'images/social-cards/{s}[\w./-]*', rf'docs/records/reviews/[a-z]+--{s}[\w-]*/[\w.-]+',
        rf'lint/(terms|claims)/{s}[\w-]*\.(yaml|json)', r'lint/policies/(review|prose)\.json'))  # prose.json: see prose_problems


PROSE = 'lint/policies/prose.json'


def prose_problems(before, after, slug, rule):
    """The document-type table may change only by entries for this book. before / after: the file at the merge base and at the commit to merge."""
    out = [] if PROSE in rule else [f'the auto-merge rule in AGENTS.md on main does not cover {PROSE} yet']
    try:
        old, new = json.loads(before), json.loads(after)
        a, b = old.pop('types'), new.pop('types')
    except (ValueError, KeyError, AttributeError):
        return out + [f'{PROSE}: cannot be read']
    if old != new:
        out.append(f'{PROSE}: changes more than the document types')
    other = [k for k in sorted({*a, *b}) if a.get(k) != b.get(k) and not (allowed(k, slug) and re.match('articles/|platforms/|social/posts/', k))]
    return out + ([f'{PROSE}: document types of other manuscripts: ' + ', '.join(other[:8])] if other else [])


CHANNELS = ('zenn', 'qiita', 'note', 'linkedin', 'bluesky')
OPTIONAL = ('qiita', 'note')  # these two do not suit every book; the others always do


def slug_of(st, q):
    return next(b['slug'] for b in q['books'] if b['id'] == st['book'])


def drafts(path, ref, slug):
    """{path: text} of this book's manuscripts at a commit of publishing-hub."""
    s = re.escape(slug)
    names = run('git', 'ls-tree', '-r', '--name-only', ref, 'articles', 'platforms', 'social/posts', cwd=path).splitlines()
    return {n: run('git', 'show', f'{ref}:{n}', cwd=path) for n in names
            if re.fullmatch(rf'(articles|platforms/(qiita|note)/public)/{s}[\w-]*\.md|social/posts/{s}[\w-]*\.yaml', n)}


def switched_on(texts):
    """{channel: path} of the manuscripts whose publication switch is on."""
    out = {}
    for n, t in texts.items():
        t = t.replace('\r\n', '\n')
        head = t.split('\n---', 1)[0]
        on = lambda line, text=head: re.search(rf'^{line}\s*$', text, re.M)
        if n.startswith('articles/') and on('published: true'):
            out['zenn'] = n
        elif '/qiita/' in n and on('private: false') and not on('ignorePublish: true'):
            out['qiita'] = n
        elif '/note/' in n and on('status: (ready|published)'):
            out['note'] = n
        elif n.startswith('social/') and on('status: ready', t):
            for c in ('linkedin', 'bluesky'):
                if re.search(rf'^{c}:\n(?:(?:[ ].*)?\n)*?  enabled: true\s*$', t, re.M):
                    out[c] = n
    return out


def opens(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=20) as r:
            return r.status == 200
    except OSError:
        return False


def unpublished(slug, q):
    """{channel: reason} for every channel where the book is not out, from main, the ledgers and the live pages."""
    path = q['settings']['publishing_hub_path']
    run('git', 'fetch', '-q', 'origin', 'main', 'social-ledger:refs/remotes/origin/social-ledger', cwd=path)
    texts = drafts(path, 'origin/main', slug)
    on = switched_on(texts)
    out = {c: 'no manuscript on main with its switch on' for c in CHANNELS if c not in on}
    stem = lambda c: os.path.splitext(os.path.basename(on[c]))[0]
    if 'zenn' in on and not opens(f"https://zenn.dev/takenori_kusaka/articles/{stem('zenn')}"):
        out['zenn'] = 'the page does not open'
    if 'qiita' in on:
        m = re.search(r"^id: ['\"]?([0-9a-f]{20})", texts[on['qiita']], re.M)
        if not m or not opens('https://qiita.com/api/v2/items/' + m[1]):
            out['qiita'] = 'the page does not open' if m else 'not synced (no id)'
    if 'note' in on:
        post = json.loads(run('git', 'show', 'origin/main:platforms/note/ledger.json', cwd=path))['posts'].get(stem('note')) or {}
        if not post.get('url') or not opens(post['url']):
            out['note'] = 'the page does not open' if post else 'not in the ledger'
    for c in ('linkedin', 'bluesky'):
        if c in on:
            rows = [json.loads(x) for x in run('git', 'show', f'origin/social-ledger:ledger/{c}.jsonl', cwd=path).splitlines() if x.strip()]
            pid = re.search(r'^id: (\S+)', texts[on[c]], re.M)
            if not any(r['status'] == 'published' and pid and r['post_id'] == pid[1] for r in rows):
                out[c] = 'not in the ledger as published'
    return out


def cmd_channel(a):
    with locked():
        st = owned(a)
        if a.action == 'skip' and (a.name not in OPTIONAL or STAGES.index(st['stage']) > STAGES.index('s10-review')):
            sys.exit('only Qiita and note may be left out, and only before publishing')
        if a.action == 'wait':
            if st['stage'] != 's12-merge':
                sys.exit('wait is for a failed publication in s12-merge')
            st['human'].append({'at': stamp(), 'what': f"本 {st['book']} の {a.name} が未投稿: {a.reason}"})
        st['channels'].setdefault(st['book'], {})[a.name] = f'{a.action}: {a.reason}'
        save(st)
    log(f"channel {st['book']} {a.name} {a.action}: {a.reason}")
    return 0


def cmd_hold(a):
    with locked():
        st, q = owned(a), load_queue()
        if st['stage'] != 's12-merge':
            sys.exit('hold is for s12-merge')
        missing = {c: why for c, why in unpublished(slug_of(st, q), q).items() if c not in st['channels'].get(st['book'], {})}
        # the social posts wait for the Zenn page, so they are held with it; anything else is a failure of its own
        other = [c for c in missing if c not in ('zenn', 'linkedin', 'bluesky') or 'manuscript' in missing[c]]
        if missing.get('zenn') != 'the page does not open' or other:
            sys.exit('not a held Zenn article: ' + '; '.join(f'{c} ({why})' for c, why in missing.items()))
        st['held'][st['book']] = sorted(missing)
        save(st)
    log(f"held {st['book']}: {', '.join(sorted(missing))} until the next merge to main")
    return 0


def cmd_published(a):
    q = load_queue()
    book = a.book or load()['book']
    missing = unpublished(a.slug or next(b['slug'] for b in q['books'] if b['id'] == book), q)
    for c in CHANNELS:
        print(c, 'MISSING: ' + missing[c] if c in missing else 'ok')
    if not a.slug:
        with locked():
            st = load()
            if book in st['held']:
                st['held'][book] = [c for c in st['held'][book] if c in missing]
                if not st['held'][book]:
                    del st['held'][book]
                    log(f'held channels of {book} are out')
                save(st)
    return 1 if missing else 0


def merge_problems(pr, files, slug, rule_on_main):
    out = []
    if not rule_on_main:
        out.append('the auto-merge rule is not in AGENTS.md on main yet')
    if pr['state'] != 'OPEN' or pr['isDraft']:
        out.append('not an open, ready pull request')
    if pr['isCrossRepository'] or pr['baseRefName'] != 'main':
        out.append('wrong source or base')
    if not re.fullmatch(rf'feat/book-{re.escape(slug)}[\w-]*', pr['headRefName']):
        out.append('branch does not belong to the current book: ' + pr['headRefName'])
    if pr['mergeable'] != 'MERGEABLE':
        out.append('mergeable: ' + pr['mergeable'])
    checks = pr['statusCheckRollup'] or []
    bad = [c.get('name') or c.get('context') for c in checks if (c.get('conclusion') or c.get('state')) not in ('SUCCESS', 'SKIPPED', 'NEUTRAL')]
    if not any((c.get('name') == 'validate' and c.get('conclusion') == 'SUCCESS') for c in checks):
        out.append('the validate check has not passed')
    if bad:
        out.append('checks not green: ' + ', '.join(map(str, bad)))
    extra = [f for f in files if not allowed(f, slug)]
    if extra:
        out.append('files outside this book: ' + ', '.join(extra[:8]))
    if not files:
        out.append('no changed files')
    return out


def run(*cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding='utf-8')
    if r.returncode:
        sys.exit(f"{' '.join(cmd[:4])}: {r.stderr.strip()}")
    return r.stdout


# These two repositories have no CI, so their own checks run here on the exact commit that will be merged.
# Files that define the checks or the licence stay with the owner.
TOOL_REPOS = {
    'kusaka-ai-skills': (['node scripts/lint-skills.mjs'], r'\.github/.*|LICENSE.*|scripts/lint-skills\.mjs'),
    'kusaka-brand': (['npm ci --silent', 'npm run check'], r'\.github/.*|LICENSE.*|scripts/check-contrast\.mjs'),
}


def tool_problems(pr, files, slug, protected):
    out = [p for p in merge_problems({**pr, 'statusCheckRollup': [{'name': 'validate', 'conclusion': 'SUCCESS'}]}, files, slug, True)
           if not p.startswith('files outside')]
    out += [f"check not green: {c.get('name') or c.get('context')}" for c in pr['statusCheckRollup'] or []
            if (c.get('conclusion') or c.get('state')) not in ('SUCCESS', 'SKIPPED', 'NEUTRAL')]
    kept = [f for f in files if re.fullmatch(protected, f)]
    return out + (['the owner decides changes to: ' + ', '.join(kept)] if kept else [])


def run_checks(path, sha, commands):
    tree = tempfile.mkdtemp(prefix='book-merge-')
    try:
        run('git', '-c', 'core.autocrlf=false', 'worktree', 'add', '-q', '--detach', tree, sha, cwd=path)  # checks compare bytes
        for c in commands:
            r = subprocess.run(c, cwd=tree, shell=True, capture_output=True, text=True, encoding='utf-8', errors='replace')
            if r.returncode:
                return [f'{c} failed: {(r.stdout + r.stderr).strip()[-600:]}']
        return []
    finally:
        subprocess.run(['git', 'worktree', 'remove', '--force', tree], cwd=path, capture_output=True)


def cmd_merge(a):
    st, q = owned(a), load_queue()
    hub = a.repo == 'publishing-hub'
    if st['stage'] != ('s12-merge' if hub else 's13-feedback') or not q['settings']['auto_merge'].get(a.repo):
        sys.exit('auto merge is not allowed here')
    slug = slug_of(st, q)
    repo = q['settings']['publishing_hub_repo'].split('/')[0] + '/' + a.repo
    path = os.path.join(os.path.dirname(q['settings']['publishing_hub_path']), a.repo)
    fields = 'state,isDraft,isCrossRepository,baseRefName,headRefName,headRefOid,mergeable,statusCheckRollup'
    pr = json.loads(run('gh', 'pr', 'view', str(a.pr), '-R', repo, '--json', fields))
    files = run('gh', 'api', '--paginate', f'repos/{repo}/pulls/{a.pr}/files', '--jq', '.[] | .filename, (.previous_filename // empty)').splitlines()
    run('git', 'fetch', '-q', 'origin', 'main', f'pull/{a.pr}/head', cwd=path)
    if hub:
        left_out = st['channels'].get(st['book'], {})
        # the hub's own check wants the reason for a skipped channel in this file
        mine = [f for f in files if not (left_out and f == 'lint/policies/channels.json')]
        rule = next((x for x in run('git', 'show', 'origin/main:AGENTS.md', cwd=path).splitlines() if MARKER in x), '')
        problems = merge_problems(pr, mine, slug, bool(rule))
        if PROSE in files:
            base = run('git', 'merge-base', 'origin/main', pr['headRefOid'], cwd=path).strip()
            problems += prose_problems(*(run('git', 'show', f'{c}:{PROSE}', cwd=path) for c in (base, pr['headRefOid'])), slug, rule)
        on = switched_on(drafts(path, pr['headRefOid'], slug))
        problems += [f'{c}: no manuscript with its switch on' for c in CHANNELS if c not in on and c not in left_out]
    else:
        commands, protected = TOOL_REPOS[a.repo]
        problems = tool_problems(pr, files, slug, protected) or run_checks(path, pr['headRefOid'], commands)
    if problems:
        print('NOT MERGED\n- ' + '\n- '.join(problems))
        return 1
    if a.dry_run:
        print('would merge')
        return 0
    run('gh', 'pr', 'merge', str(a.pr), '-R', repo, '--merge', '--match-head-commit', pr['headRefOid'])
    log(f'merged {a.repo} PR {a.pr} at {pr["headRefOid"][:8]}')
    print('merged')
    return 0


def cmd_hook_ask(a):
    event = json.loads(sys.stdin.buffer.read().decode('utf-8') or '{}')
    active = load()['active']
    if active and active['session'] == event.get('session_id'):
        print(json.dumps({'hookSpecificOutput': {
            'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
            'permissionDecisionReason': '無人の回なので、質問には誰も答えません。playbook/10-unattended-defaults.md の既定で決め、'
            'ガイドのリポジトリの research/decisions.md に「決めたこと・理由・見直す条件」を書いて続けてください。'
            '人にしかできないことは loop.py human --add に登録し、その部分を飛ばして進めてください。'}}, ensure_ascii=True))
    return 0


def main():
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding='utf-8')
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)

    def add(name, fn, *args):
        s = sub.add_parser(name)
        s.set_defaults(fn=fn)
        s.add_argument('--session')
        for names, kw in args:
            s.add_argument(*names, **kw)
    req = {'required': True}
    add('gate', cmd_gate, (['--dry-run'], {'action': 'store_true'}))
    add('claim', cmd_claim)
    add('done', cmd_done, (['stage'], {'choices': STAGES}), (['--note'], req), (['--review'], {'metavar': 'REQUEST.md'}))
    add('approve', cmd_approve)
    add('channel', cmd_channel, (['name'], {'choices': CHANNELS}), (['action'], {'choices': ['skip', 'wait']}), (['--reason'], req))
    add('hold', cmd_hold)
    add('published', cmd_published, (['--slug'], {}), (['--book'], {}))
    add('yield', cmd_yield, (['--note'], req))
    add('busy', cmd_busy, (['--until'], req), (['--reason'], req))
    add('defer', cmd_defer, (['--until'], req), (['--reason'], req))
    add('human', cmd_human, (['--add'], {}), (['--clear'], {'type': int}))
    add('docswell', cmd_docswell, (['--add'], {'metavar': 'ITEM.json'}), (['--uploaded'], {'type': int}), (['--url'], {}))
    add('block', cmd_block, (['--reason'], req))
    add('pause', cmd_pause)
    add('resume', cmd_resume, (['--not-before'], {}))
    add('status', cmd_status)
    add('merge', cmd_merge, (['--repo'], {'choices': ['publishing-hub', *TOOL_REPOS], 'default': 'publishing-hub'}),
        (['--pr'], {'type': int, 'required': True}), (['--dry-run'], {'action': 'store_true'}))
    add('hook-ask', cmd_hook_ask)
    a = p.parse_args()
    sys.exit(a.fn(a))


if __name__ == '__main__':
    main()
