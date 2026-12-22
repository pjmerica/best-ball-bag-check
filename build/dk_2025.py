"""DraftKings 2025: the owner's rosters from their 2025 tracker sheet (build/sheet_2025.py), tied to their real results
in DraftKings' contest entry history.

The entry history has one row per lineup per week of round 1 (that week's points and place in the pod) and one row
per lineup that reached round 2, 3 or the final, but no roster and nothing linking a lineup's rows. So each complete
roster is scored week by week with DraftKings' rules (as the Hall of fame does) and its rows are found by points to
the cent: week 1 in the same tournament, weeks 2-14, then week 15 (round 2), 16 and 17. A roster whose 14 weeks are
all found is "matched"; it reached week 15 if a round-2 row of its tournament has its week-15 points. Two of the
owner's lineups can score the same in a week; then that week's place is left blank unless their rows agree.

Writes docs/data/dk_2025.json: teams D25-001 ... (no draft ids, no contest keys, no usernames), the players and
builds on them with their real advance rates.
"""
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DOCS, ROOT, load_weekly, norm_name  # noqa: E402
from seasons import ROUND_WEEK, cents, load, other_positions, r2, score_roster, tname  # noqa: E402
from ud_seasons import BUILD_DIMS, build_of  # noqa: E402

SEASON = 2025
ROSTERS = os.path.join(ROOT, 'data', 'external', 'ud_sheet_2025', 'dk_rosters.csv')
OUT = os.path.join(DOCS, 'data', 'dk_2025.json')
# DraftKings' points where its stats differ from nflverse's (stat corrections). Found from the rosters themselves:
# Caleb Williams week 6 counted in 5 rosters, all of which miss DraftKings' week-6 total by exactly his -0.50
# (DraftKings 19.88, nflverse 20.38: 5 rushing yards), and in none of the 159 that match every week.
DK_CORRECTIONS = {('caleb williams', 6): -0.5}


def main():
    if not os.path.exists(ROSTERS):
        print(f'no {ROSTERS}: run build/sheet_2025.py first; skipped')
        return
    R = pd.read_csv(ROSTERS, dtype={'draft': str})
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
        for rnd in (2, 3, 4):
            m = X[(X['round'] == rnd) & (X.tk == tk) & (X.c == cents(tot[ROUND_WEEK[rnd] - 1]))]
            if len(m) == 1:
                r = m.iloc[0]
                t[f'r{rnd}'] = {'place': int(r.Place), 'size': int(r.Contest_Entries), 'pts': r2(r.Points), 'cash': r2(r.cash),
                                'ticket': r2(r.ticket)}
            elif len(m) > 1:
                t[f'r{rnd}'] = {'ambiguous': int(len(m))}
            else:
                break
        t['adv'] = 'r2' in t
        t['won'] = r2(sum((t.get(f'r{k}') or {}).get('cash') or 0 for k in (2, 3, 4)))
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
    n, adv = len(teams), sum(t['adv'] for t in teams)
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
    players = sorted(({'name': p['name'], 'pos': p['pos'], 'n': p['n'], 'my_pct': round(100 * p['n'] / n, 1), 'adv': p['adv'],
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
        builds[dim] = [{'v': v, 'n': c, 'adv': a, 'rate': round(a / c, 4)} for v, (c, a) in vals.items()]
    tours = []
    for tk, g in pd.DataFrame(teams).groupby('tournament'):
        allx = r1[(r1.week == 1) & (r1.tk == tk)]
        tours.append({'tournament': tk, 'teams': len(g), 'entries': int(len(allx)), 'adv': int(g.adv.sum()),
                      'all_adv': int(((X['round'] == 2) & (X.tk == tk)).sum()), 'fee': r2(g.fee.median()),
                      'avg_pts': r2(g.pts.mean())})
    for t in teams:
        for k in ('_draft', '_players', '_pos'):
            t.pop(k)
    out = {'built': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'season': SEASON,
           'sheet_drafts': int(R.draft.nunique()), 'complete': int(R[R.complete].draft.nunique()), 'matched': n,
           'entries': entries, 'entries_adv': int((X['round'] == 2).sum()), 'sheet_through': str(R.drafted.max()),
           'adv': adv, 'base': round(base, 4), 'won': r2(sum(t['won'] for t in teams)), 'fees': r2(sum(t['fee'] for t in teams)),
           'teams': teams, 'players': players, 'builds': builds, 'tours': sorted(tours, key=lambda t: -t['teams'])}
    txt = json.dumps(out, separators=(',', ':'))
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write(txt)
    print(f'DraftKings {SEASON}: {out["sheet_drafts"]} rosters in the sheet, {out["complete"]} complete, {n} matched to the entry '
          f'history ({len(unmatched)} not); {adv} reached week 15 ({100 * base:.1f}%), of all {entries} entries {out["entries_adv"]} did')
    print(f'wrote {OUT}')


if __name__ == '__main__':
    main()
