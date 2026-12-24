"""Publish docs/ after a rebuild: drop build-time-only changes, check, commit docs/, push, wait for GitHub Pages.

    py build/publish.py "Week 16: Thursday's game"   # commit docs/ with this message, push, wait for Pages
    py build/publish.py --dry-run                     # every check, no change to any file, no commit, no push
    py build/publish.py "message" --no-push           # commit only

  1. Every changed docs/data/*.json is compared with the last commit: a file whose only change is a build time
     ("built", "..._built") or the order of tied rows is put back as committed (git checkout), so a commit carries
     only real changes.
  2. The page smoke test (node tests/smoke.js docs).
  3. A privacy scan of everything under docs/ (scan(), below). Any hit stops the publish.
  4. git add docs/ and commit with the message as given: plain, no other lines. Refuses if anything outside docs/ is
     staged, or if the branch is not master.
  5. git push, then GitHub Pages' latest build is polled (gh api .../pages/builds/latest) until it has built the
     pushed commit, up to 10 minutes.
"""
import argparse
import csv
import glob
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from summary import PAGES, compare  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, 'docs')
REPO = 'pjmerica/best-ball-bag-check'
SITE = 'https://pjmerica.github.io/best-ball-bag-check/'
IDS_FILE = 'docs/data/team_ids.json'         # the one file allowed to hold ids (owner's call, 2026-12-21)
OWNER_NAMES = {os.environ.get(k, 'pjmerica') for k in ('DK_USERNAME', 'UD_USERNAME', 'BBMDB_USERNAME')}

UUID = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', re.I)
LONG_NUMBER = re.compile(r'(?<![\d.])\d{9,}(?![\d.])')        # an id; decimals are left alone
EMAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
SHEET = re.compile(r'docs\.google\.com|/spreadsheets/d/', re.I)
BANKING = re.compile(r'\b(deposits?|withdrawals?|withdrawn|balances?|bank|routing)\b', re.I)   # in the data, not the page text
ID_KEY = re.compile(r'(?:user|entry|draft|contest)_?(?:id|key)s?$', re.I)


def git(*args, check=True):
    r = subprocess.run(['git', '-C', ROOT] + list(args), capture_output=True, text=True, encoding='utf-8')
    if check and r.returncode:
        raise SystemExit(f'git {" ".join(args)} failed: {r.stderr.strip() or r.stdout.strip()}')
    return r.stdout


def norm(s):
    return re.sub(r'[^a-z0-9]', '', str(s).lower())


def other_usernames():
    """every DraftKings user name on this computer: the standings exports' EntryName and the Milly book's boards
    (users[].userName / displayName). Used only to look for them in docs/; never printed."""
    names = set()
    for f in glob.glob(os.path.join(ROOT, 'data', 'raw', 'dk_standings', '*.csv')):
        with open(f, newline='', encoding='utf-8-sig') as fh:
            for r in csv.DictReader(fh):
                n = re.sub(r'\s*\(\d+/\d+\)\s*$', '', r.get('EntryName') or '').strip()
                if n:
                    names.add(n)
    book = os.path.join(ROOT, 'data', 'raw', 'milly_portfolio_chrome.json')
    if os.path.exists(book):
        def walk(o):
            if isinstance(o, dict):
                for k, v in o.items():
                    if k in ('userName', 'displayName') and isinstance(v, str):
                        names.add(v.strip())
                    else:
                        walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)
        with open(book, encoding='utf-8') as fh:
            walk(json.load(fh).get('dk_boards'))
    return {norm(n) for n in names} - {''}


def player_tokens():
    """every NFL player's name and the words in it (a user name that is also a player's name can't be told apart)"""
    out = set()
    for f in glob.glob(os.path.join(ROOT, 'data', 'nflverse', 'stats_player_week_*.csv')):
        with open(f, newline='', encoding='utf-8') as fh:
            rd = csv.reader(fh)
            i = next(rd).index('player_display_name')
            for row in rd:
                n = row[i]
                out.add(norm(n))
                out.update(norm(t) for t in re.split(r"[\s\-.']+", n))
    return out


def strings(o, path=''):
    """(path, key or string value) for every key and string in a JSON value"""
    if isinstance(o, dict):
        for k, v in o.items():
            yield path + '.' + str(k), str(k)
            yield from strings(v, path + '.' + str(k))
    elif isinstance(o, list):
        for v in o:
            yield from strings(v, path + '[]')
    elif isinstance(o, str):
        yield path, o


def scan(root=DOCS, others=None, owners=None):
    """Privacy problems in docs/: [(file, what, where)]. Never prints a matched user name or id itself.
    others / owners: user names to look for (default: every one on this computer / the owner's)."""
    probs = []
    if others is None:
        others = {n for n in other_usernames() if len(n) >= 5} - player_tokens()
    others = {norm(n) for n in others}
    owners = {norm(n) for n in (OWNER_NAMES if owners is None else owners)}
    for dirpath, _, files in os.walk(root):
        for name in files:
            f = os.path.join(dirpath, name)
            rel = os.path.relpath(f, os.path.dirname(root)).replace(os.sep, '/')
            try:
                txt = open(f, encoding='utf-8').read()
            except UnicodeDecodeError:
                probs.append((rel, 'not text', 'a binary file in docs/'))
                continue
            low = norm(txt)
            for o in owners:
                if o and o in low:
                    probs.append((rel, "the owner's user name", 'somewhere in the file'))
            for what, pat in (('an email address', EMAIL), ('a Google sheet address', SHEET)):
                if pat.search(txt):
                    probs.append((rel, what, f'line {txt[:pat.search(txt).start()].count(chr(10)) + 1}'))
            if rel == IDS_FILE:
                continue
            for what, pat in (('a uuid (an Underdog id)', UUID), ('a number of 9+ digits (an id)', LONG_NUMBER)):
                m = pat.search(txt)
                if m:
                    probs.append((rel, what, f'line {txt[:m.start()].count(chr(10)) + 1}'))
            if not (rel.startswith('docs/data/') and rel.endswith('.json')):
                continue
            try:
                J = json.loads(txt)
            except ValueError:
                probs.append((rel, 'not valid JSON', ''))
                continue
            for path, s in strings(J):
                is_key = path.rsplit('.', 1)[-1] == s
                if is_key and ID_KEY.search(s):
                    probs.append((rel, f'an id field ({s})', path))
                if BANKING.search(s):
                    probs.append((rel, 'a banking word (deposits, withdrawals, balance)', path))
                toks = {norm(t) for t in re.split(r'[^A-Za-z0-9_]+', s) if t} | {norm(s)}
                if toks & others:
                    probs.append((rel, "another user's name", path))
    return probs


def build_time_only():
    """changed docs/data/*.json whose only change is a build time or the order of tied rows: [(path, kind)]"""
    out = []
    for rel in git('diff', '--name-only', 'HEAD', '--', 'docs/data').split():
        if not rel.endswith('.json'):
            continue
        old = subprocess.run(['git', '-C', ROOT, 'show', f'HEAD:{rel}'], capture_output=True).stdout
        f = os.path.join(ROOT, rel)
        new = open(f, 'rb').read() if os.path.exists(f) else None
        out.append((rel, compare(old, new)))
    return out


def pages_build(want=None, timeout=600):
    """GitHub Pages' latest build, waiting (up to timeout seconds) for it to have built commit `want`"""
    t0 = time.time()
    while True:
        r = subprocess.run(['gh', 'api', f'repos/{REPO}/pages/builds/latest'], capture_output=True, text=True)
        if r.returncode:
            return None, r.stderr.strip()
        b = json.loads(r.stdout)
        if want is None or (b.get('commit') == want and b.get('status') in ('built', 'errored')):
            return b, None
        if time.time() - t0 > timeout:
            return b, f'Pages had not built {want[:7]} after {timeout // 60} minutes (latest: {b.get("status")} {str(b.get("commit"))[:7]})'
        time.sleep(10)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('message', nargs='?', help='the commit message (plain words: what changed on the site)')
    ap.add_argument('--dry-run', action='store_true', help='check everything; change nothing, commit nothing, push nothing')
    ap.add_argument('--no-push', action='store_true', help='commit but do not push')
    a = ap.parse_args()
    sys.stdout.reconfigure(line_buffering=True)
    if not a.dry_run and not a.message:
        raise SystemExit('give the commit message: py build/publish.py "Week 16: Sunday\'s games" (or --dry-run)')
    if a.message and re.search(r'co-authored-by|generated with', a.message, re.I):
        raise SystemExit('plain commit messages only (no co-author or tool lines)')

    # 1. build-time-only changes
    print('-- changed page files')
    for rel, kind in build_time_only():
        label = PAGES.get(os.path.basename(rel), rel)
        if kind == 'build time':
            print(f'  {rel} ({label}): only the build time changed -> ' + ('would be put back' if a.dry_run else 'put back'))
            if not a.dry_run:
                git('checkout', 'HEAD', '--', rel)
        else:
            print(f'  {rel} ({label}): {kind}')
    status = git('status', '--porcelain', '--', 'docs').splitlines()
    print(f'  {len(status)} file(s) under docs/ to commit' + (' (before putting back the build-time-only ones)' if a.dry_run else ''))

    # 2. smoke test
    print('-- smoke test')
    r = subprocess.run(['node', os.path.join(ROOT, 'tests', 'smoke.js'), DOCS], cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if r.returncode:
        print(r.stdout + r.stderr)
        raise SystemExit('the smoke test failed: nothing committed')
    print('  ' + ((r.stdout.strip().splitlines() or ['passed'])[-1]))

    # 3. privacy
    print('-- privacy scan of docs/')
    probs = scan()
    if probs:
        for rel, what, where in probs[:40]:
            print(f'  {rel}: {what} ({where})')
        raise SystemExit(f'{len(probs)} privacy problem(s) in docs/: nothing committed. Fix the step that wrote them.')
    print('  clean: no user names, emails, sheet addresses, banking words, or ids outside team_ids.json')

    # 4-5. commit, push, Pages
    branch = git('rev-parse', '--abbrev-ref', 'HEAD').strip()
    staged_elsewhere = [p for p in git('diff', '--cached', '--name-only').split() if not p.startswith('docs/')]
    if a.dry_run:
        what = f'with the message {a.message!r}' if a.message else '(give the commit message)'
        print(f'-- dry run: on branch {branch}; would commit docs/ {what} and push'
              + ('' if branch == 'master' else ' (refused: not master)'))
        if staged_elsewhere:
            print('  would refuse: staged outside docs/: ' + ', '.join(staged_elsewhere))
        b, err = pages_build()
        print('  GitHub Pages now: ' + (err or f'{b.get("status")} at commit {str(b.get("commit"))[:7]} ({b.get("updated_at") or b.get("created_at")})'))
        return
    if branch != 'master':
        raise SystemExit(f'on branch {branch}: publish from master (Pages serves docs/ on master)')
    if staged_elsewhere:
        raise SystemExit('files outside docs/ are staged; unstage them first: ' + ', '.join(staged_elsewhere))
    git('add', '--', 'docs')
    if not git('diff', '--cached', '--name-only', '--', 'docs').strip():
        print('nothing to publish: docs/ is as committed')
        return
    git('commit', '-q', '-m', a.message)
    sha = git('rev-parse', 'HEAD').strip()
    print(f'-- committed {sha[:7]}: {a.message}')
    if a.no_push:
        return
    print('-- pushing')
    r = subprocess.run(['git', '-C', ROOT, 'push'], text=True)
    if r.returncode:
        raise SystemExit('git push failed (the commit is kept; pull, then push again)')
    print('-- waiting for GitHub Pages (about a minute)')
    b, err = pages_build(sha)
    if err:
        raise SystemExit(err)
    if b.get('status') != 'built':
        raise SystemExit(f'GitHub Pages build {b.get("status")}: {(b.get("error") or {}).get("message")}')
    print(f'live: {SITE} (Pages built {sha[:7]} in {b.get("duration", 0) / 1000:.0f} s)')


if __name__ == '__main__':
    main()
