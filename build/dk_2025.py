"""DraftKings 2025: every one of the owner's 2025 rosters, tied to their real results in DraftKings' contest entry history.

Rosters: DraftKings' own exposure exports of the season (data/raw/dk_exposure_past/, copied from Downloads by
run_all.py --copy-downloads; the newest export has every draft still standing, all 20 picks). A draft that is in an
older export but not in the newest one was dropped by DraftKings (cancelled: no entry). Without exports, the rosters
of the owner's 2025 tracker sheet are used (build/sheet_2025.py; it stops at Jul 24, 2025).

The entry history has one row per lineup per week of round 1 (that week's points and place in the pod) and one row
per lineup that reached round 2, 3 or the final, but no roster and nothing linking a lineup's rows. So each complete
roster is scored week by week with DraftKings' rules (as the Hall of fame does) and its rows are found by points to
the cent: week 1 in the same tournament, weeks 2-14, then week 15 (round 2), 16 and 17. A roster whose 14 weeks are
all found is "matched"; it reached week 15 if a round-2 row of its tournament has its week-15 points. Two of the
owner's lineups can score the same in a week; then that week's place is left blank unless their rows agree.

Writes docs/data/dk_2025.json: teams D25-001 ... (no draft ids, no contest keys, no usernames), the players and
builds on them with their real advance rates.
"""
import glob
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DOCS, RAW, ROOT, load_weekly, norm_name  # noqa: E402
from seasons import ROUND_WEEK, cents, load, other_positions, r2, score_roster, tname  # noqa: E402
from ud_seasons import BUILD_DIMS, build_of  # noqa: E402

SEASON = 2025
EXPORTS = os.path.join(RAW, 'dk_exposure_past')
ROSTERS = os.path.join(ROOT, 'data', 'external', 'ud_sheet_2025', 'dk_rosters.csv')
MARKS = os.path.join(ROOT, 'data', 'external', 'ud_sheet_2025', 'rosters.csv')     # the owner's Adv. to W15/16/17
OUT = os.path.join(DOCS, 'data', 'dk_2025.json')
DK_POS = {1: 'QB', 2: 'RB', 3: 'WR', 4: 'TE'}
# DraftKings' points where its stats differ from nflverse's (stat corrections). Found from the rosters themselves:
# Caleb Williams week 6 counted in 5 rosters, all of which miss DraftKings' week-6 total by exactly his -0.50
# (DraftKings 19.88, nflverse 20.38: 5 rushing yards), and in none of the 159 that match every week.
DK_CORRECTIONS = {('caleb williams', 6): -0.5}


def load_rosters():
    """The season's rosters: DraftKings' exposure exports (newest export per draft), else the tracker sheet.
    Returns the picks (draft, tournament, fee, drafted, pick, player, pos, complete), the source and the drafts
    DraftKings dropped (in an older export only)."""
    parts = []
    for f in sorted(glob.glob(os.path.join(EXPORTS, '*.csv'))):
        x = pd.read_csv(f, dtype={'draftId': str})
        parts.append(x.assign(file=os.path.basename(f)))
    if parts:
        x = pd.concat(parts, ignore_index=True)
        first = pd.to_datetime(x.groupby('draftId').timestamp.transform('min').str[:19])
        x = x[(first.dt.year == SEASON) & (first.dt.month <= 9)]          # the season's drafts (playoff drafts are December)
    if parts and len(x):
        latest = x.file.max()
        dropped = sorted(set(x.draftId) - set(x[x.file == latest].draftId))
        x = x[x.file == latest]
        R = pd.DataFrame({'draft': x.draftId, 'tournament': x.contestName, 'fee': x.fee,
                          'drafted': x.groupby('draftId').timestamp.transform('min').str[:10], 'pick': x.pick.astype(int),
                          'player': (x['first'].fillna('') + ' ' + x['last'].fillna('')).str.strip(),
                          'pos': x.positionId.map(DK_POS)})
        R['complete'] = R.groupby('draft').pick.transform('size') == 20
        return R, f'DraftKings exposure export of {latest[12:22]}', dropped
    if os.path.exists(ROSTERS):
        return pd.read_csv(ROSTERS, dtype={'draft': str}), 'your 2025 tracker sheet', []
    return None, None, []


def load_marks(platform='DraftKings'):
    """The owner's tracker marks per draft id: (week 15, week 16, week 17), 1 = marked Yes (build/sheet_2025.py)."""
    if not os.path.exists(MARKS):
        return {}
    m = pd.read_csv(MARKS, dtype={'draft': str})
    m = m[m.platform == platform].drop_duplicates('draft')
    return {d: (int(a), int(b), int(c)) for d, a, b, c in zip(m.draft, m.adv_w15, m.adv_w16, m.adv_w17)}


def cnt(v):
    """A count that may hold shares: a whole number as an int, else 2 decimals."""
    v = round(float(v), 2)
    return int(v) if v == int(v) else v


def later_rounds(teams, X, marks=None):
    """Weeks 15-17: each round-2/3/4 row of the entry history goes to at most one roster. A row is found by its
    tournament and that week's points; rosters with the same tournament and points share the rows that have them.
    As many rows as rosters: each reached the round (places listed as a range when the rows differ). Fewer rows than
    rosters: the history can't tell which reached it, so each gets an equal share (`maybe`), and the counts add up to
    the history's, unless the owner's tracker marks say which (as many of them marked for that week as there are
    rows: those get the rows, `by_mark`). Sets t['r2'..'r4'], t['adv'] (1, 0 or the share) and t['won'] (cash,
    times the share)."""
    marks = marks or {}
    alive = list(teams)
    for rnd in (2, 3, 4):
        rows = X[X['round'] == rnd]
        groups = {}
        for t in alive:
            groups.setdefault((t['tournament'], cents(t['_tot'][ROUND_WEEK[rnd] - 1])), []).append(t)
        nxt = []
        for (tk, c), ts in groups.items():
            m = rows[(rows.tk == tk) & (rows.c == c)]
            if not len(m):
                continue
            k = len(m)
            by_mark = False
            if len(ts) > k and all(t['_draft'] in marks for t in ts):
                yes = [t for t in ts if marks[t['_draft']][rnd - 2]]
                if len(yes) == k:
                    ts, by_mark = yes, True
            places = sorted(int(p) for p in m.Place)
            cash = float(m.cash.mean())
            for t in ts:
                r = {'size': int(m.Contest_Entries.iloc[0]), 'pts': r2(m.Points.iloc[0]), 'cash': r2(cash), 'ticket': r2(m.ticket.mean())}
                if places[0] == places[-1]:
                    r['place'] = places[0]
                else:
                    r['places'] = [places[0], places[-1]]
                if len(ts) > k:
                    r['maybe'] = {'share': round(k / len(ts), 4), 'rows': k, 'with': [u['code'] for u in ts if u is not t]}
                if by_mark:
                    r['by_mark'] = True
                t[f'r{rnd}'] = r
                nxt.append(t)
        alive = nxt
    for t in teams:
        part = lambda r: r['maybe']['share'] if 'maybe' in r else 1   # noqa: E731
        t['adv'] = part(t['r2']) if 'r2' in t else 0
        t['won'] = r2(sum((t[f'r{k}'].get('cash') or 0) * part(t[f'r{k}']) for k in (2, 3, 4) if f'r{k}' in t))


def main():
    R, source, dropped = load_rosters()
    if R is None:
        print(f'no DraftKings {SEASON} rosters (no exports in {EXPORTS}, no {ROSTERS}); skipped')
        return
    print(f'rosters from {source}: {R.draft.nunique()} drafts; {len(dropped)} dropped by DraftKings (older exports only)')
    h = load()
    X = h[~h.playoff & (h.season == SEASON)].copy()
    X['c'] = X.Points.map(cents)
    r1 = X[X['round'] == 1]
    w = load_weekly(SEASON)
    W = w.groupby(['key', 'week']).dk.sum().unstack().apply(lambda r: r.dropna().to_dict(), axis=1).to_dict()
    for (k, wk), d in DK_CORRECTIONS.items():
        W[k] = {**W[k], wk: W[k][wk] + d}
    entries = int((r1.week == 1).sum())
    teams, unmatched = [], []
    for did, g in R[R.complete].groupby('draft', sort=False):
        g = g.sort_values('pick')
        players = list(zip(g.pos, g.player))
        keys, pts, tot, used = score_roster(players, W, {})
        tk = tname(g.tournament.iloc[0])
        found, places, fee = 0, [], None
        for wk in range(1, 15):
            m = r1[(r1.week == wk) & (r1.c == cents(tot[wk - 1]))]
            if wk == 1:
                m = m[m.tk == tk]
                fee = float(m.fee.iloc[0]) if len(m) and m.fee.nunique() == 1 else None
            found += len(m) > 0
            places.append(int(m.Place.iloc[0]) if len(m) and m.Place.nunique() == 1 else None)
        t = {'_draft': did, 'tournament': tk, 'drafted': g.drafted.iloc[0], 'fee': fee if fee is not None else float(g.fee.iloc[0]),
             'pts': r2(tot[:14].sum()), 'weeks': [r2(v) for v in tot[:14]], 'places': places, 'found': found,
             'top2': int(sum(p <= 2 for p in places if p is not None)),
             'avg_place': r2(np.mean([p for p in places if p is not None])) if any(p is not None for p in places) else None}
        t['_tot'] = tot
        counted = (pts[:14] * used[:14]).sum(axis=0)
        top = np.argsort(-counted)[:3]
        t['top'] = [{'name': players[i][1], 'pos': players[i][0], 'pts': r2(counted[i])} for i in top]
        t['_players'] = [(norm_name(n), p, n, float(counted[i]), int(pk)) for i, ((p, n), pk) in enumerate(zip(players, g.pick))]
        t['_pos'] = [p for p, _ in players]
        (teams if found == 14 else unmatched).append(t)
    for t in unmatched:
        print(f"  not matched: {t['tournament']} drafted {t['drafted']}: {t['found']} of 14 weeks found, {t['pts']} pts")
    # codes in draft order
    teams.sort(key=lambda t: (t['drafted'], t['tournament']))
    for i, t in enumerate(teams, 1):
        t['code'] = f'D25-{i:03d}'
    marks = load_marks()
    later_rounds(teams, X, marks)
    # the owner's tracker marks against the history's results, week by week
    chk = {'teams': 0, 'agree': 0, 'differ': []}
    for t in teams:
        mk = marks.get(t['_draft'])
        if mk is None:
            continue
        got = tuple(int(f'r{k}' in t and 'maybe' not in t[f'r{k}']) for k in (2, 3, 4))
        chk['teams'] += 1
        if got == mk or any('maybe' in t.get(f'r{k}', {}) for k in (2, 3, 4)):
            chk['agree'] += got == mk
        if got != mk:
            chk['differ'].append({'code': t['code'], 'history': list(got), 'marked': list(mk)})
    if marks:
        print(f"tracker marks: {chk['teams']} rosters, {chk['agree']} agree with the history in weeks 15-17; "
              f"differ: {chk['differ'] or 'none'}")
    n, adv = len(teams), cnt(sum(t['adv'] for t in teams))
    base = adv / n if n else 0
    # players on the matched teams and their real advance rate
    P = {}
    for t in teams:
        for k, pos, name, c, pk in t['_players']:
            p = P.setdefault((k, pos), {'name': name, 'pos': pos, 'n': 0, 'adv': 0, 'counted': 0.0, 'pick': 0})
            p['n'] += 1
            p['adv'] += t['adv']
            p['counted'] += c
            p['pick'] += pk
    players = sorted(({'name': p['name'], 'pos': p['pos'], 'n': p['n'], 'my_pct': round(100 * p['n'] / n, 1), 'adv': cnt(p['adv']),
                       'rate': round(p['adv'] / p['n'], 4), 'counted': round(p['counted'] / p['n'], 1),
                       'pick': round(p['pick'] / p['n'], 1)} for p in P.values()), key=lambda r: (-r['n'], r['pick']))
    builds = {}
    tb = [(build_of(t['_pos']), t['adv']) for t in teams]
    for dim in BUILD_DIMS:
        vals = {}
        for b, a in tb:
            v = vals.setdefault(b[dim], [0, 0])
            v[0] += 1
            v[1] += a
        builds[dim] = [{'v': v, 'n': c, 'adv': cnt(a), 'rate': round(a / c, 4)} for v, (c, a) in vals.items()]
    tours = []
    for tk, g in pd.DataFrame(teams).groupby('tournament'):
        allx = r1[(r1.week == 1) & (r1.tk == tk)]
        tours.append({'tournament': tk, 'teams': len(g), 'entries': int(len(allx)), 'adv': cnt(g.adv.sum()),
                      'all_adv': int(((X['round'] == 2) & (X.tk == tk)).sum()), 'fee': r2(g.fee.median()),
                      'avg_pts': r2(g.pts.mean())})
    for t in teams:
        for k in ('_draft', '_players', '_pos', '_tot'):
            t.pop(k)
    out = {'built': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'season': SEASON, 'source': source,
           'rosters': int(R.draft.nunique()), 'complete': int(R[R.complete].draft.nunique()), 'matched': n,
           'unmatched': len(unmatched), 'dropped': len(dropped),
           'entries': entries, 'entries_adv': int((X['round'] == 2).sum()), 'through': str(R.drafted.max()),
           'adv': adv, 'base': round(base, 4), 'won': r2(sum(t['won'] for t in teams)), 'fees': r2(sum(t['fee'] for t in teams)),
           'marks': chk if marks else None,
           'teams': teams, 'players': players, 'builds': builds, 'tours': sorted(tours, key=lambda t: -t['teams'])}
    txt = json.dumps(out, separators=(',', ':'))
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write(txt)
    print(f'DraftKings {SEASON}: {out["rosters"]} rosters ({source}), {out["complete"]} complete, {n} matched to the entry '
          f'history ({len(unmatched)} not); {adv} reached week 15 ({100 * base:.1f}%), of all {entries} entries {out["entries_adv"]} did')
    print(f'wrote {OUT}')


if __name__ == '__main__':
    main()
