"""Copy the owner's downloads from Downloads into data/raw (run_all.py does this at the start of every run).

Nothing is overwritten with an older file and nothing is deleted. What is copied:
  milly_portfolio*.json, dk_bb_my_rosters_*.csv     data/raw/ (only files data/raw doesn't hold under any name)
  draftkings-contest-entry-history.csv              data/raw/dk_entry_history/..._{file date}.csv (one per day; a newer
                                                    download of the same day replaces that day's copy)
  contest-standings-*.csv                           data/raw/dk_standings/ (a newer download replaces the copy)
  dk_exposure*.csv                                  data/raw/dk_exposure_past/dk_exposure_{file date}.csv: exports with
                                                    past-season or playoff drafts, the newest export per draft
  {uuid}[_{uuid}]_{date}.csv                        data/raw/ud_exposure_all/ (Underdog exposure exports)
  transactions_{from}_{to}.csv                      data/raw/ud_transactions/ (Underdog's transactions file; never replaced)
"""
import csv
import filecmp
import glob
import os
import re
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DOWNLOADS, RAW, ROOT, SEASON  # noqa: E402

PLAYOFF_RE = re.compile(r'\((?:Playoff|Divisional-Super Bowl) Tournament\)')
UUID = r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}'
UD_EXPOSURE = re.compile(rf'^{UUID}(_{UUID})?_\d{{4}}-\d{{2}}-\d{{2}}\.csv$')
UD_TRANSACTIONS = re.compile(r'^transactions_\d{4}-\d{2}-\d{2}_\d{4}-\d{2}-\d{2}\.csv$')


def file_day(path, with_time=False):
    return time.strftime('%Y-%m-%d_%H%M%S' if with_time else '%Y-%m-%d', time.localtime(os.path.getmtime(path)))


def copy_dk_exposure_past(copied):
    """DraftKings exposure exports of finished seasons (Downloads/dk_exposure*.csv: draftId, pick, player, position):
    every roster of a past season, and every playoff draft. Each draft counts from the newest export that has it, and
    only those exports are copied, to data/raw/dk_exposure_past/dk_exposure_{file date}.csv."""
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
    used = set()
    for src in sorted(set(newest.values()), key=os.path.getmtime):
        day = file_day(src)
        if day in used:                 # two exports of one day: the later one gets its time too
            day = file_day(src, with_time=True)
        used.add(day)
        dst = os.path.join(RAW, 'dk_exposure_past', f'dk_exposure_{day}.csv')
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if not (os.path.exists(dst) and filecmp.cmp(src, dst, shallow=False)):
            shutil.copy2(src, dst)
            copied.append(os.path.relpath(dst, ROOT))


def copy_if_newer(src, dst, copied):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if not os.path.exists(dst) or os.path.getmtime(src) > os.path.getmtime(dst):
        shutil.copy2(src, dst)
        copied.append(os.path.relpath(dst, ROOT))


def copy_downloads(quiet=False):
    """Copy what data/raw doesn't have yet; returns the copies made (paths relative to the repo)."""
    copied = []
    if not os.path.isdir(DOWNLOADS):
        print('no Downloads folder at', DOWNLOADS)
        return copied
    copy_dk_exposure_past(copied)
    # Milly Metrics "Save my book" downloads and DraftKings roster exports: skip one already saved under another name
    for pat in ('milly_portfolio*.json', 'dk_bb_my_rosters_*.csv'):
        have = glob.glob(os.path.join(RAW, pat))
        for src in glob.glob(os.path.join(DOWNLOADS, pat)):
            dst = os.path.join(RAW, os.path.basename(src))
            dup = any(os.path.getsize(h) == os.path.getsize(src) and filecmp.cmp(h, src, shallow=False) for h in have)
            if not os.path.exists(dst) and not dup:
                shutil.copy2(src, dst)
                copied.append(os.path.relpath(dst, ROOT))
    # DraftKings' contest entry history (My Contests > History > Download): one dated copy per day
    src = os.path.join(DOWNLOADS, 'draftkings-contest-entry-history.csv')
    if os.path.exists(src):
        copy_if_newer(src, os.path.join(RAW, 'dk_entry_history', f'draftkings-contest-entry-history_{file_day(src)}.csv'),
                      copied)
    # DraftKings contest standings exports (a contest's page > Export Lineups): your groups and finals
    for src in glob.glob(os.path.join(DOWNLOADS, 'contest-standings-*.csv')):
        copy_if_newer(src, os.path.join(RAW, 'dk_standings', os.path.basename(src)), copied)
    # Underdog exposure exports, every slate and season ({user}_{slate}_{date}.csv): the 2024/2025 rosters
    for src in glob.glob(os.path.join(DOWNLOADS, '*.csv')):
        if UD_EXPOSURE.match(os.path.basename(src)):
            copy_if_newer(src, os.path.join(RAW, 'ud_exposure_all', os.path.basename(src)), copied)
    # Underdog's transactions file (Account > Transactions > Download): every entry and prize; a copy is never replaced
    for src in glob.glob(os.path.join(DOWNLOADS, 'transactions_*.csv')):
        dst = os.path.join(RAW, 'ud_transactions', os.path.basename(src))
        if UD_TRANSACTIONS.match(os.path.basename(src)) and not os.path.exists(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            copied.append(os.path.relpath(dst, ROOT))
    if copied or not quiet:
        for c in copied:
            print('  copied', c)
        print(f'{len(copied)} new download(s) copied from Downloads')
    return copied


if __name__ == '__main__':
    copy_downloads()
