"""The end-of-run summary (run_all.py) and the page comparison publish.py uses.

  py build/summary.py          # just the checks: inputs getting old and what to download next

Three parts, in plain words:
  Pages     each docs/data file: unchanged, only its build time changed (publish.py leaves those out), or changed,
            with its headline numbers before -> after ("Week 16: Underdog expected to reach week 17 4.51 -> 4.44")
  Inputs    the nflverse stats, the props, the bbmdb read, the DraftKings entry history, the standings exports of
            your groups and finals, and the Underdog transactions file, each against the NFL schedule
  Next      what to download, and when
Only counts, times and the site's team codes are printed: no ids or user names.
"""
import glob
import json
import os
import re
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DOCS, NFLVERSE, PROC, RAW, SEASON  # noqa: E402

DATA = os.path.join(DOCS, 'data')
BUILD_TIME = re.compile(r'^(built|.+_built)$')      # when a file or part of it was built: not a change by itself
PAGES = {
    'site.json': 'Overview and the season-long tabs', 'ud_pods.json': 'Underdog boards', 'season.json': 'Season story',
    'week15.json': 'Week 15', 'week16.json': 'Week 16', 'week17.json': 'Week 17', 'team_ids.json': 'Teams (ids)',
    'seasons.json': 'Seasons 2024-26 and Hall of fame', 'playoffs.json': 'Playoffs', 'dk_2025.json': 'Seasons: DraftKings 2025',
    'ud_seasons.json': 'Seasons: Underdog 2024-25', 'ud_money.json': 'Seasons: Underdog money',
}
# headline numbers per page: (label, path); a path the file doesn't have is left out
HEADLINES = {
    'site.json': [('stats through', 'meta.stats_through'), ('bbmdb read', 'meta.bbmdb_fetched')],
    'week16.json': [('Underdog expected to reach week 17', 'ud.head.sim'), ('Underdog in an advancing spot', 'ud.head.now'),
                    ('Underdog reached week 17', 'ud.head.reached'), ('DraftKings expected group wins', 'dk.head.exp'),
                    ('DraftKings groups won', 'dk.head.won'), ('DraftKings cash', 'dk.head.cash'),
                    ('props from', 'props'), ('bbmdb read', 'ud.fetched')],
    'week17.json': [('Underdog expected (simulation)', 'ud.head.sim'), ('Underdog in a paying spot', 'ud.head.now'),
                    ('DraftKings expected', 'dk.head.exp'), ('DraftKings cash', 'dk.head.cash'),
                    ('props from', 'props'), ('bbmdb read', 'ud.fetched')],
    'seasons.json': [('entry history through', 'history_through'), ('lineups still alive', 'alive#'),
                     ('Hall of fame lineups', 'fame#')],
    'playoffs.json': [('entry history through', 'history_through')],
    'ud_money.json': [('transactions through', 'through'), ('all Underdog, net', 'totals.all')],
    'team_ids.json': [('teams with ids', 'teams#')],
}


# ------------------------------------------------------------------------------------------------ comparing pages
def canon(o):
    """the page without its build times, every list sorted: equal canon = nothing a reader would see changed
    (a tie broken the other way reorders rows but changes nothing)"""
    if isinstance(o, dict):
        return {k: canon(v) for k, v in o.items() if not BUILD_TIME.match(k)}
    if isinstance(o, list):
        return sorted((canon(v) for v in o), key=lambda v: json.dumps(v, sort_keys=True))
    return o


def compare(old_bytes, new_bytes):
    """'same' (byte for byte), 'build time' (only build times or the order of tied rows), 'changed', 'new', 'gone'"""
    if old_bytes == new_bytes:
        return 'same'
    if old_bytes is None:
        return 'new'
    if new_bytes is None:
        return 'gone'
    try:
        a, b = json.loads(old_bytes), json.loads(new_bytes)
    except ValueError:
        return 'changed'
    return 'build time' if canon(a) == canon(b) else 'changed'


def snapshot():
    """the bytes of every docs/data/*.json now"""
    out = {}
    for f in glob.glob(os.path.join(DATA, '*.json')):
        with open(f, 'rb') as fh:
            out[os.path.basename(f)] = fh.read()
    return out


def get(o, path):
    count = path.endswith('#')
    for p in path.rstrip('#').split('.'):
        if not isinstance(o, dict) or p not in o:
            return None
        o = o[p]
    return len(o) if count and isinstance(o, (list, dict)) else o


def fmt(v):
    if isinstance(v, float):
        return f'{v:,.2f}'.rstrip('0').rstrip('.') if abs(v) < 1000 else f'{v:,.0f}'
    if isinstance(v, str) and re.match(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}', v):
        return v[5:16].replace('T', ' ') + ' UTC'
    return 'none' if v is None else str(v)


def n_changed(a, b):
    """how many values differ (lists compared as sorted, build times left out)"""
    a, b = canon(a), canon(b)

    def walk(x, y):
        if isinstance(x, dict) and isinstance(y, dict):
            return sum(walk(x.get(k), y.get(k)) for k in set(x) | set(y))
        if isinstance(x, list) and isinstance(y, list):
            return sum(walk(p, q) for p, q in zip(x, y)) + abs(len(x) - len(y))
        return int(x != y)
    return walk(a, b)


def page_changes(before, after=None):
    """[(file, kind, text)] for every page that is not byte-identical"""
    after = snapshot() if after is None else after
    out = []
    for name in sorted(set(before) | set(after)):
        kind = compare(before.get(name), after.get(name))
        if kind == 'same':
            continue
        label = PAGES.get(name, name)
        if kind in ('new', 'gone', 'build time'):
            text = {'new': 'new page file', 'gone': 'file removed',
                    'build time': 'only the build time changed (publish.py leaves it out)'}[kind]
            out.append((name, kind, f'{label}: {text}'))
            continue
        a, b = json.loads(before[name]), json.loads(after[name])
        moved = []
        for lab, path in HEADLINES.get(name, []):
            x, y = get(a, path), get(b, path)
            if x != y:
                moved.append(f'{lab} {fmt(x)} -> {fmt(y)}')
        n = n_changed(a, b)
        text = '; '.join(moved) if moved else 'changed'
        out.append((name, kind, f'{label}: {text} ({n:,} value{"s" if n != 1 else ""} changed)'))
    return out


# ------------------------------------------------------------------------------------------------ inputs and next steps
def now_utc():
    return datetime.now(timezone.utc)


def ts(x):
    import pandas as pd
    t = pd.Timestamp(x)
    return t.tz_localize('UTC') if t.tzinfo is None else t.tz_convert('UTC')


def hours(a, b):
    return (b - a).total_seconds() / 3600


def ago(t, now):
    h = hours(t, now)
    return f'{h:.0f} hours ago' if h < 48 else f'{h / 24:.0f} days ago'


def schedule():
    """{week: dict(first_kick, ends, end, n, final, ...)} for the playoff weeks 15-17, in UTC. A game ends ~4.5 hours
    after kickoff (as common.week_over_at); `end` is the week's last one, by the clock (games.csv may lag the scores)."""
    import pandas as pd
    from common import week_over_at
    g = pd.read_csv(os.path.join(NFLVERSE, 'games.csv'), usecols=['season', 'week', 'game_type', 'game_id', 'gameday', 'gametime',
                                                                  'home_score'])
    g = g[(g.season == SEASON) & (g.game_type == 'REG') & g.week.isin([15, 16, 17])]
    out = {}
    for wk, G in g.groupby('week'):
        kick = pd.to_datetime(G.gameday + ' ' + G.gametime).dt.tz_localize('America/New_York').dt.tz_convert('UTC')
        out[int(wk)] = dict(first_kick=kick.min(), n=len(G), final=int(G.home_score.notna().sum()),
                            ends=(kick + pd.Timedelta(hours=4.5)).reset_index(drop=True), is_final=G.home_score.notna().reset_index(drop=True),
                            end=kick.max() + pd.Timedelta(hours=4.5), over=week_over_at(int(wk)),
                            final_ids=set(G.game_id[G.home_score.notna()]))
    return out


def newest(pattern):
    files = glob.glob(pattern)
    return max(files, key=os.path.getmtime) if files else None


def checks(now=None):
    """(notes on the inputs, what to download next); each check that fails to run says so instead"""
    import pandas as pd
    now = ts(now) if now is not None else ts(now_utc())
    notes, todo = [], []
    try:
        S = schedule()
    except Exception as e:      # noqa: BLE001
        return [f'could not read the NFL schedule: {e}'], []
    # by the clock: the week being played (or next), and the last week whose games are all over
    live = [w for w in sorted(S) if now < S[w]['end']]
    week = live[0] if live else None
    done = [w for w in sorted(S) if now >= S[w]['end']]
    last_done = done[-1] if done else None
    if week is None:
        notes.append('Weeks 15-17 are over.')
    else:
        w = S[week]
        state = (f'kicks off {w["first_kick"]:%a %b %d %H:%M} UTC' if now < w['first_kick']
                 else f'{w["final"]} of {w["n"]} games final in the schedule file')
        notes.append(f'Week {week}: {state}.')
    for wk in sorted(S):
        late = int(((S[wk]['ends'] < now) & ~S[wk]['is_final']).sum())
        if late:
            notes.append(f'The schedule file has no score yet for {late} week-{wk} game{"s" if late > 1 else ""} that '
                         'should be over: run without --no-download (nflverse adds scores within hours).')

    def guard(name, f):
        try:
            f()
        except Exception as e:  # noqa: BLE001
            notes.append(f'could not check {name}: {type(e).__name__}: {e}')

    def nflverse():
        f = os.path.join(NFLVERSE, f'stats_player_week_{SEASON}.csv')
        st = pd.read_csv(f, usecols=['week', 'game_id'], low_memory=False)
        for wk in sorted(S):
            fin = S[wk]['final_ids']
            if not fin:
                continue
            have = fin & set(st.game_id[st.week == wk])
            if len(have) < len(fin):
                notes.append(f'nflverse: week {wk} stats for {len(have)} of {len(fin)} finished games '
                             '(nflverse posts a game some hours after it ends; run again later).')
        notes.append(f'nflverse stats downloaded {ago(ts(datetime.fromtimestamp(os.path.getmtime(f), timezone.utc)), now)}.')

    def props_and_bbmdb():
        if week is None:
            return
        page = os.path.join(DATA, f'week{week}.json')
        J = json.load(open(page, encoding='utf-8')) if os.path.exists(page) else {}
        if J.get('props'):
            p = ts(J['props'])
            stale = hours(p, now) > 12 and S[week]['final'] < S[week]['n']
            notes.append(f'Props from {ago(p, now)}' + (' (old: the props feed updates every few hours; check AI_Agent_Work)' if stale else '') + '.')
        stages = {int(m.group(1)): f for f in glob.glob(os.path.join(PROC, 'ud_real_s*.json'))
                  if (m := re.search(r'ud_real_s(\d+)\.json$', f))}
        if stages:
            stage = max(stages)
            read = ts(json.load(open(stages[stage], encoding='utf-8'))['fetched_at'])
            line = f'bbmdb read {ago(read, now)} (week {stage})'
            if stage != week:
                line += f': bbmdb serves week {stage}, not week {week}; run with the bbmdb fetch once it moves on'
            else:
                ended = int(((S[week]['ends'] > read) & (S[week]['ends'] <= now)).sum())
                if ended:
                    line += f': {ended} game{"s" if ended > 1 else ""} ended since; run without --no-bbmdb'
            notes.append(line + '.')

    def entry_history():
        f = newest(os.path.join(RAW, 'dk_entry_history', '*.csv'))
        if not f:
            todo.append('Download the DraftKings entry history (My Contests > History > Download).')
            return
        t = ts(datetime.fromtimestamp(os.path.getmtime(f), timezone.utc))
        notes.append(f'DraftKings entry history downloaded {ago(t, now)}.')
        if last_done and t < S[last_done]['end']:
            todo.append(f'Download the DraftKings entry history (My Contests > History > Download): it is from before week '
                        f'{last_done} ended, so the page lacks week {last_done}\'s places, cash and tickets.')

    def standings():
        from common import dk_alive
        for wk in (16, 17):
            if wk not in S or now >= S[wk]['end']:
                continue
            alive = dk_alive(wk)
            if not alive:
                if wk == 17 and last_done == 16:
                    notes.append('Week 17: who holds a DraftKings final seat is not known yet (it comes with the entry history).')
                continue
            f = os.path.join(PROC, f'dk_groups_w{wk}.json')
            have = set(json.load(open(f, encoding='utf-8')).get('groups', {})) if os.path.exists(f) else set()
            missing = [a['code'] for a in alive if a['code'] not in have]
            what = 'group' if wk == 16 else 'final'
            if missing:
                todo.append(f'Export the standings of {len(missing)} DraftKings week-{wk} {what}{"s" if len(missing) > 1 else ""} '
                            f'(the contest page > Export Lineups; then run again): {", ".join(missing)}.'
                            + (' Before kickoff is best.' if now < S[wk]['first_kick'] else ''))
            else:
                notes.append(f'DraftKings week {wk}: the standings of all {len(alive)} {what}s are on file.')

    def transactions():
        f = newest(os.path.join(RAW, 'ud_transactions', 'transactions_*.csv'))
        if not f:
            return
        m = re.search(r'_(\d{4}-\d{2}-\d{2})\.csv$', f)
        if m and last_done:
            to = ts(m.group(1))
            if to < S[last_done]['end'].normalize():
                todo.append(f'Download a new Underdog transactions file (Account > Transactions > Download) for the '
                            f'week-{last_done} prizes: the one on file ends {m.group(1)}.')

    def milly():
        f = os.path.join(RAW, 'milly_portfolio_chrome.json')
        if os.path.exists(f):
            s = (json.load(open(f, encoding='utf-8')).get('synced') or {})
            if s.get('book'):
                notes.append(f'Milly Metrics book synced {ago(ts(s["book"]), now)} (it holds the season-long boards).')

    for name, f in (('the nflverse stats', nflverse), ('the props and bbmdb', props_and_bbmdb),
                    ('the entry history', entry_history), ('the standings exports', standings),
                    ('the transactions file', transactions), ('the Milly book', milly)):
        guard(name, f)
    if not todo:
        todo.append('Nothing to download right now.')
    return notes, todo


def report(before, log, copied=(), seconds=None, bbmdb_skipped=False):
    print('\n' + '=' * 100)
    ran = [s for s in log if s[1] == 'ran']
    skipped = [s for s in log if s[1] == 'skipped']
    t = f' in {seconds / 60:.1f} min' if seconds else ''
    print(f'Done{t}: {len(ran)} step(s) ran, {len(skipped)} unchanged and skipped'
          + (', bbmdb not fetched (--no-bbmdb)' if bbmdb_skipped else '') + '.')
    if ran:
        print('  ran: ' + ', '.join(f'{s} {d:.0f} s' for s, _, d, _ in ran))
    if copied:
        print(f'  copied from Downloads: {len(copied)} file(s): ' + ', '.join(os.path.basename(c) for c in copied[:6])
              + (' ...' if len(copied) > 6 else ''))
    print('\nPages')
    ch = page_changes(before)
    for _, _, text in ch:
        print('  ' + text)
    if not ch:
        print('  nothing changed')
    real = [c for c in ch if c[1] in ('changed', 'new', 'gone')]
    if real:
        print('  -> publish: py build/publish.py "<what changed>"')
    notes, todo = checks()
    print('\nInputs')
    for n in notes:
        print('  ' + n)
    print('\nNext')
    for n in todo:
        print('  ' + n)
    print('=' * 100)


if __name__ == '__main__':
    notes, todo = checks()
    print('Inputs')
    for n in notes:
        print('  ' + n)
    print('Next')
    for n in todo:
        print('  ' + n)
