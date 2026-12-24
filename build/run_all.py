"""Rebuild everything: fresh nflverse stats, every build step, then the page smoke test.

    py build/run_all.py                 # full rebuild
    py build/run_all.py --no-download   # use the nflverse files already in data/nflverse
    py build/run_all.py --no-bbmdb      # skip the bbmdb.com fetch (keeps the last copy; ~10 min for all pods)
    py build/run_all.py --copy-downloads  # first copy new milly / roster exports, the DraftKings entry history, Underdog exposure exports and Underdog's transactions file from Downloads

Writes docs/data/site.json. Commit and push docs/ afterwards.
"""
import argparse
import glob
import re
import os
import shutil
import subprocess
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DOWNLOADS, NFLVERSE, RAW, ROOT, SEASON  # noqa: E402

UA = 'bestball-portfolio-analysis/1.0 (personal research; low volume)'
SOURCES = {
    f'stats_player_week_{SEASON}.csv':
        f'https://github.com/nflverse/nflverse-data/releases/download/stats_player/stats_player_week_{SEASON}.csv',
    'games.csv': 'https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv',
}
# finished seasons (the Seasons tab and hall of fame score their finalists): downloaded once
PAST = {f'stats_player_week_{y}.csv':
        f'https://github.com/nflverse/nflverse-data/releases/download/stats_player/stats_player_week_{y}.csv'
        for y in (2024, 2025)}
STEPS = ['milly_store', 'load_dk', 'history', 'enrich_dk', 'score_dk', 'dk_history', 'sim', 'fetch_bbmdb', 'ud', 'ud_bbmdb',
         'dk_w15', 'dk_groups', 'sweat', 'analyze', 'season', 'week15', 'late_weeks', 'ud_freeze', 'teams', 'seasons', 'playoffs', 'sheet_2025', 'dk_2025',
         'fetch_ud_public', 'ud_seasons', 'ud_money']


def download():
    os.makedirs(NFLVERSE, exist_ok=True)
    todo = dict(SOURCES)
    todo.update({n: u for n, u in PAST.items() if not os.path.exists(os.path.join(NFLVERSE, n))})
    for name, url in todo.items():
        req = urllib.request.Request(url, headers={'User-Agent': UA})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        if len(data) < 10_000:
            raise SystemExit(f'{name}: only {len(data)} bytes from {url}; refusing to overwrite')
        tmp = os.path.join(NFLVERSE, name + '.part')
        with open(tmp, 'wb') as f:
            f.write(data)
        os.replace(tmp, os.path.join(NFLVERSE, name))
        print(f'downloaded {name} ({len(data) / 1e6:.1f} MB)')


PLAYOFF_RE = re.compile(r'\((?:Playoff|Divisional-Super Bowl) Tournament\)')


def copy_dk_exposure_past():
    """DraftKings exposure exports of finished seasons (Downloads/dk_exposure*.csv: draftId, pick, player, position):
    every roster of a past season, and every playoff draft. Each draft counts from the newest export that has it, and only those exports are
    copied, to data/raw/dk_exposure_past/dk_exposure_{file date}.csv. Returns how many were copied."""
    import csv
    import filecmp
    import time
    newest = {}
    for src in sorted(glob.glob(os.path.join(DOWNLOADS, 'dk_exposure*.csv')), key=os.path.getmtime):
        try:
            with open(src, newline='', encoding='utf-8-sig') as fh:
                drafts = {r['draftId']: (r['timestamp'][:7], PLAYOFF_RE.search(r.get('contestName') or '') is not None)
                          for r in csv.DictReader(fh) if r.get('draftId') and r.get('timestamp')}
        except (OSError, KeyError, csv.Error, UnicodeDecodeError):
            continue
        for d, (ym, playoff) in drafts.items():
            # drafted before this season's year (December playoff drafts belong to that year), or a playoff draft of
            # any year (build/playoffs.py: this December's drafts for the January contests)
            if int(ym[:4]) < SEASON or playoff:
                newest[d] = src
    n, used = 0, set()
    for src in sorted(set(newest.values()), key=os.path.getmtime):
        day = time.strftime('%Y-%m-%d', time.localtime(os.path.getmtime(src)))
        if day in used:                 # two exports of one day: the later one gets its time too
            day = time.strftime('%Y-%m-%d_%H%M%S', time.localtime(os.path.getmtime(src)))
        used.add(day)
        dst = os.path.join(RAW, 'dk_exposure_past', f'dk_exposure_{day}.csv')
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if not (os.path.exists(dst) and filecmp.cmp(src, dst, shallow=False)):
            shutil.copy2(src, dst)
            n += 1
            print('copied', os.path.basename(src), '->', os.path.relpath(dst, ROOT))
    return n


def copy_downloads():
    """Copy milly portfolio exports and DK roster exports that data/raw doesn't have yet."""
    import filecmp
    n = copy_dk_exposure_past()
    for pat in ('milly_portfolio*.json', 'dk_bb_my_rosters_*.csv'):
        have = glob.glob(os.path.join(RAW, pat))
        for src in glob.glob(os.path.join(DOWNLOADS, pat)):
            dst = os.path.join(RAW, os.path.basename(src))
            # already saved under another name (books are kept dated): skip the duplicate
            dup = any(os.path.getsize(h) == os.path.getsize(src) and filecmp.cmp(h, src, shallow=False) for h in have)
            if not os.path.exists(dst) and not dup:
                shutil.copy2(src, dst)
                n += 1
                print('copied', os.path.basename(src))
    # DraftKings' contest entry history (My Contests > History > Download): one dated copy per day
    src = os.path.join(DOWNLOADS, 'draftkings-contest-entry-history.csv')
    if os.path.exists(src):
        import time
        day = time.strftime('%Y-%m-%d', time.localtime(os.path.getmtime(src)))
        dst = os.path.join(RAW, 'dk_entry_history', f'draftkings-contest-entry-history_{day}.csv')
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if not os.path.exists(dst) or os.path.getmtime(src) > os.path.getmtime(dst):
            shutil.copy2(src, dst)
            n += 1
            print('copied', os.path.basename(dst))
    # DraftKings contest standings exports (a contest's page > Export Lineups): the finals' rosters for the hall of fame
    for src in glob.glob(os.path.join(DOWNLOADS, 'contest-standings-*.csv')):
        dst = os.path.join(RAW, 'dk_standings', os.path.basename(src))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if not os.path.exists(dst) or os.path.getmtime(src) > os.path.getmtime(dst):
            shutil.copy2(src, dst)
            n += 1
            print('copied', os.path.basename(dst))
    # Underdog exposure exports, every slate and season ({user}_{slate}_{date}.csv): the 2024/2025 rosters
    uuid = r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}'
    ud_name = re.compile(rf'^{uuid}(_{uuid})?_\d{{4}}-\d{{2}}-\d{{2}}\.csv$')
    for src in glob.glob(os.path.join(DOWNLOADS, '*.csv')):
        if not ud_name.match(os.path.basename(src)):
            continue
        dst = os.path.join(RAW, 'ud_exposure_all', os.path.basename(src))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if not os.path.exists(dst) or os.path.getmtime(src) > os.path.getmtime(dst):
            shutil.copy2(src, dst)
            n += 1
    # Underdog's transactions file (Account > Transactions > Download): transactions_{from}_{to}.csv, every entry and prize
    for src in glob.glob(os.path.join(DOWNLOADS, 'transactions_*.csv')):
        if not re.match(r'^transactions_\d{4}-\d{2}-\d{2}_\d{4}-\d{2}-\d{2}\.csv$', os.path.basename(src)):
            continue
        dst = os.path.join(RAW, 'ud_transactions', os.path.basename(src))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if not os.path.exists(dst):
            shutil.copy2(src, dst)
            n += 1
            print('copied', os.path.basename(dst))
    print(f'{n} new export(s) copied from Downloads')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--no-download', action='store_true')
    ap.add_argument('--no-bbmdb', action='store_true')
    ap.add_argument('--copy-downloads', action='store_true')
    a = ap.parse_args()

    if a.copy_downloads:
        copy_downloads()
    if not a.no_download:
        download()
    here = os.path.dirname(os.path.abspath(__file__))
    for step in STEPS:
        if step == 'fetch_bbmdb' and a.no_bbmdb:
            print('-- skipping fetch_bbmdb')
            continue
        print(f'-- {step}', flush=True)
        subprocess.run([sys.executable, os.path.join(here, step + '.py')], cwd=ROOT, check=True)
    print('-- tests', flush=True)
    subprocess.run([sys.executable, os.path.join(ROOT, 'tests', 'test_props_proj.py')], cwd=ROOT, check=True)
    print('-- smoke test', flush=True)
    subprocess.run(['node', os.path.join(ROOT, 'tests', 'smoke.js'), os.path.join(ROOT, 'docs')], cwd=ROOT, check=True)
    print('done: docs/data/site.json rebuilt')


if __name__ == '__main__':
    main()
