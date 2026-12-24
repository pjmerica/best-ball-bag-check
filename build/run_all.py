"""Rebuild the site: copy new downloads, fresh nflverse stats, every build step that has something new to read,
the tests, then a summary of what changed and what to download next.

    py build/run_all.py                 # the usual run (steps whose inputs and code are unchanged are skipped)
    py build/run_all.py --week          # the late-week refresh only: bbmdb, the DraftKings history and groups, the
                                        # sweat, the Week 16 / 17 tabs, the saved results, ids, Seasons, Underdog money
    py build/run_all.py --no-bbmdb      # keep the last bbmdb copy (the fetch takes ~10 minutes)
    py build/run_all.py --no-download   # keep the nflverse files in data/nflverse
    py build/run_all.py --no-copy       # don't copy anything from Downloads (copied by default; see downloads.py)
    py build/run_all.py --force         # run every step, changed or not
    py build/run_all.py --only sweat late_weeks   # just these steps (in pipeline order)

Writes docs/data/. Then publish with `py build/publish.py "what changed"` (it drops build-time-only changes, runs the
smoke test and a privacy scan, commits docs/ and pushes).
"""
import argparse
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import NFLVERSE, ROOT, SEASON, write_schedule  # noqa: E402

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
# --week: what weeks 16 and 17 need. The season-long steps keep their last outputs.
WEEK_STEPS = [s for s in STEPS if s in {'dk_history', 'fetch_bbmdb', 'ud_bbmdb', 'dk_groups', 'sweat', 'late_weeks', 'ud_freeze',
                                         'teams', 'seasons', 'ud_money'}]
BUILD = os.path.dirname(os.path.abspath(__file__))
# games.csv columns that change all week and that no step reads: betting lines, weather, the expected quarterbacks, the
# referee. A new games.csv that differs from the copy on file only in these is not saved, so the 15 steps that read
# games.csv don't re-run for a new betting line. A step that starts reading one of them must take it off this list.
GAMES_VOLATILE = ['away_moneyline', 'home_moneyline', 'spread_line', 'away_spread_odds', 'home_spread_odds', 'total_line',
                  'under_odds', 'over_odds', 'temp', 'wind', 'away_qb_id', 'home_qb_id', 'away_qb_name', 'home_qb_name',
                  'referee']


def same_games(path, data):
    """the games.csv on file and a new download are the same apart from GAMES_VOLATILE"""
    import io
    import pandas as pd
    try:
        a = pd.read_csv(path, dtype=str, keep_default_na=False)
        b = pd.read_csv(io.BytesIO(data), dtype=str, keep_default_na=False)
    except (OSError, ValueError):
        return False
    if list(a.columns) != list(b.columns) or len(a) != len(b):
        return False
    keep = [c for c in a.columns if c not in GAMES_VOLATILE]
    return a[keep].equals(b[keep])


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
        dst = os.path.join(NFLVERSE, name)
        if os.path.exists(dst) and open(dst, 'rb').read() == data:
            print(f'nflverse {name}: unchanged')
            continue
        if name == 'games.csv' and os.path.exists(dst) and same_games(dst, data):
            print('nflverse games.csv: only betting lines, weather or expected quarterbacks changed; kept the copy on file')
            continue
        tmp = dst + '.part'
        with open(tmp, 'wb') as f:
            f.write(data)
        os.replace(tmp, dst)
        print(f'downloaded {name} ({len(data) / 1e6:.1f} MB)')


def run_steps(steps, force=False):
    """Runs each step through stepcache.py, skipping the unchanged ones. Returns [(step, 'ran'/'skipped', seconds, why)]."""
    import stepcache
    cache = stepcache.load_cache()
    chk = stepcache.Checker()
    log = []
    for step in steps:
        rec = cache['steps'].get(step)
        why = chk.why_run(step, rec, force)
        if why is None:
            print(f'-- {step}: unchanged, skipped (took {rec.get("seconds", 0):.0f} s last time)', flush=True)
            log.append((step, 'skipped', 0.0, None))
            continue
        print(f'-- {step} ({why})', flush=True)
        fd, trace = tempfile.mkstemp(prefix=f'bbbc_{step}_', suffix='.json')
        os.close(fd)
        t0 = time.time()
        try:
            r = subprocess.run([sys.executable, '-I', os.path.join(BUILD, 'stepcache.py'), os.path.join(BUILD, step + '.py'),
                                trace], cwd=ROOT)
            if r.returncode:
                cache['steps'].pop(step, None)
                stepcache.save_cache(cache)
                raise SystemExit(f'\n{step}.py failed (exit {r.returncode}). Fix it and run again: the steps before it '
                                 'are kept and will be skipped if nothing changed.')
            import json
            with open(trace, encoding='utf-8') as f:
                cache['steps'][step] = json.load(f)
        finally:
            os.remove(trace)
        stepcache.save_cache(cache)
        dt = time.time() - t0
        print(f'   {step}: {dt:.1f} s', flush=True)
        log.append((step, 'ran', dt, why))
    return log


def quiet(cmd, name):
    """run a check; print only its last line, or all of it if it fails"""
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
    out = (r.stdout + r.stderr).strip()
    if r.returncode:
        print(out)
        raise SystemExit(f'{name} failed (exit {r.returncode})')
    print(f'   {name}: {out.splitlines()[-1] if out else "ok"}', flush=True)


def run_tests():
    print('-- tests', flush=True)
    for t in sorted(f for f in os.listdir(os.path.join(ROOT, 'tests')) if f.startswith('test_') and f.endswith('.py')):
        quiet([sys.executable, '-I', os.path.join(ROOT, 'tests', t)], t)
    quiet(['node', os.path.join(ROOT, 'tests', 'smoke.js'), os.path.join(ROOT, 'docs')], 'smoke test')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--no-download', action='store_true', help='keep the nflverse files in data/nflverse')
    ap.add_argument('--no-bbmdb', action='store_true', help='keep the last bbmdb copy')
    ap.add_argument('--no-copy', action='store_true', help="don't copy new files from Downloads")
    ap.add_argument('--copy-downloads', action='store_true', help=argparse.SUPPRESS)   # the default now; kept for old notes
    ap.add_argument('--week', action='store_true', help='only the steps weeks 16 and 17 need')
    ap.add_argument('--only', nargs='+', metavar='STEP', help='only these steps')
    ap.add_argument('--force', action='store_true', help='run every step even if nothing it reads changed')
    ap.add_argument('--no-tests', action='store_true', help=argparse.SUPPRESS)
    a = ap.parse_args()

    if not sys.flags.isolated:          # downloaded files are read only by isolated Python (-I)
        sys.exit(subprocess.run([sys.executable, '-I', os.path.abspath(__file__)] + sys.argv[1:]).returncode)

    if a.only:
        bad = [s for s in a.only if s not in STEPS and not os.path.exists(os.path.join(BUILD, s + '.py'))]
        if bad:
            raise SystemExit(f'unknown step(s): {", ".join(bad)}; the steps are: {" ".join(STEPS)}')
        steps = [s for s in STEPS if s in a.only] + [s for s in a.only if s not in STEPS]
    else:
        steps = WEEK_STEPS if a.week else STEPS

    import summary
    t_all = time.time()
    before = summary.snapshot()
    copied = []
    if not a.no_copy:
        import downloads
        copied = downloads.copy_downloads(quiet=True)
    if not a.no_download:
        download()
    if write_schedule():
        print('schedule changed (data/nflverse/schedule_*.csv)')
    if a.no_bbmdb:
        steps = [s for s in steps if s != 'fetch_bbmdb']
    log = run_steps(steps, a.force)
    if not a.no_tests:
        run_tests()
    summary.report(before, log, copied=copied, seconds=time.time() - t_all, bbmdb_skipped=a.no_bbmdb)


if __name__ == '__main__':
    main()
