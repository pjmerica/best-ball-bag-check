"""The week's chances and expected winnings over time, for plotting: docs/data/week{N}_history.json.

build/live.py adds a snapshot each time it publishes the week's page (and commits the two together). Every page it
published before this file existed is a commit of docs/data/week{N}.json, so `--backfill` rebuilds the list from git:
nothing from before the recording started is lost.

A snapshot ("points", oldest first):
  t        when the pass read ESPN (UTC); the build time for a version made before the live refresh
  games    the games final and on at that moment, e.g. "4 final | CIN 20-16 IND Half"
  ud, dk   Underdog teams expected to reach the next week, DraftKings group wins expected
  ud_ev, dk_ev   expected winnings from here (null in versions from before they were added)
  p, ev    each team's chance and expected winnings ({code: value}); a settled result counts as 1 or 0. Week 17 on
           our own projection (no bbmdb): p is each team's chance of first (p_is 'first'), ev its expected finals prize
  ev_from  "later seat values" on a point from before the page showed expected winnings (filled in from the seats)
"teams" keeps each team's site, contest and newest seat value once. Team codes only: no usernames, as on the page.

    py build/live_history.py --backfill [--week 16]     # rebuild from git, then keep appending
"""
import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, 'docs')


def path(week):
    return os.path.join(DOCS, 'data', f'week{week}_history.json')


def _r(v, n):
    return None if v is None else round(float(v), n)


def games_label(J):
    L = J.get('live') or {}
    G = L.get('games') or []
    if not G:
        return 'before kickoff'
    bits = [f"{sum(g['state'] == 'final' for g in G)} final"]
    for g in G:
        if g['state'] == 'in':
            when = 'Half' if 'Halftime' in (g.get('detail') or '') else f"Q{g.get('quarter')} {g.get('clock')}"
            bits.append(f"{g['away']} {g.get('a_score')}-{g.get('h_score')} {g['home']} {when}")
    return ' | '.join(bits)


def snapshot(J):
    """one point from a week{N}.json (any version since the Week 16 tab began); None if it has no teams"""
    U, K = J.get('ud') or {}, J.get('dk') or {}
    P = J.get('preview') or {}
    if P.get('sweat') and not (U.get('teams') or K.get('teams')):        # week 17 on our own projection (no bbmdb)
        S = P['sweat']
        p = {c: _r(t.get('p_first'), 6) for c, t in S['teams'].items()}
        ev = {c: _r(t.get('ev'), 2) for c, t in S['teams'].items()}
        teams = {t['code']: dict(site='UD', contest=t['contest'], seat=t.get('seat')) for t in P['teams']}
        return dict(t=J.get('live_updated') or J.get('built'), games=games_label(J), ud=None, dk=None,
                    ud_ev=_r(S['total']['ev'], 2), dk_ev=None, p=p, ev=ev, p_is='first'), teams
    if not (U.get('teams') or K.get('teams')):
        return None
    p, ev, teams = {}, {}, {}
    ud_final = bool(U.get('final'))
    for t in U.get('teams') or []:
        x = float(t['now']) if ud_final and t.get('now') is not None else t.get('p_sim')
        p[t['code']] = _r(x, 4)
        ev[t['code']] = _r(x * t['seat'], 2) if x is not None and t.get('seat') else None
        teams[t['code']] = dict(site='UD', contest=t.get('t'), seat=t.get('seat'))
    for t in K.get('teams') or []:
        res = t.get('res') if t.get('res') and t['res'].get('settled') else None
        x = float(res['adv']) if res else t.get('p_win')
        p[t['code']] = _r(x, 4)
        ev[t['code']] = _r(x * t['seat'] + (1 - x) * (t.get('lose') or 0), 2) if x is not None and t.get('seat') else None
        teams[t['code']] = dict(site='DK', contest=t.get('contest'), seat=t.get('seat'), lose=t.get('lose'), settled=bool(res))
    uh, kh = U.get('head') or {}, K.get('head') or {}
    return dict(t=J.get('live_updated') or J.get('built'), games=games_label(J),
                ud=_r(uh.get('sim'), 3), dk=_r(kh.get('exp'), 3),
                ud_ev=_r(uh.get('ev'), 2), dk_ev=_r(kh.get('ev'), 2), p=p, ev=ev), teams


def _same(a, b):
    return {k: v for k, v in a.items() if k != 't'} == {k: v for k, v in b.items() if k != 't'}


def load(week):
    f = path(week)
    return json.load(open(f, encoding='utf-8')) if os.path.exists(f) else dict(week=week, teams={}, points=[])


def save(H):
    H['points'].sort(key=lambda x: x['t'] or '')
    with open(path(H['week']), 'w', encoding='utf-8') as f:
        json.dump(H, f, separators=(',', ':'))


def add(H, J):
    """add J's snapshot unless it repeats the newest one (numbers and games unchanged); True if added"""
    got = snapshot(J)
    if not got:
        return False
    pt, teams = got
    for c, v in teams.items():          # keep a known seat value when an older version had none
        H['teams'][c] = dict(v, seat=v['seat'] if v.get('seat') is not None else (H['teams'].get(c) or {}).get('seat'))
    if H['points'] and (H['points'][-1]['t'] == pt['t'] or _same(H['points'][-1], pt)):
        return False
    H['points'].append(pt)
    return True


def record(week, J):
    """build/live.py: add this pass to the week's history file; returns its path if it changed"""
    H = load(week)
    if add(H, J):
        save(H)
        return path(week)
    return None


def backfill(week):
    rel = f'docs/data/week{week}.json'
    log = subprocess.run(['git', '-C', ROOT, 'log', '--reverse', '--format=%H', '--', rel],
                         capture_output=True, text=True, check=True).stdout.split()
    H = dict(week=week, teams={}, points=[])
    for h in log:
        s = subprocess.run(['git', '-C', ROOT, 'show', f'{h}:{rel}'], capture_output=True, text=True, encoding='utf-8')
        if s.returncode:
            continue
        try:
            add(H, json.loads(s.stdout))
        except (ValueError, KeyError, TypeError) as e:
            print(f'{h[:7]}: skipped ({e.__class__.__name__}: {e})')
    cur = os.path.join(DOCS, 'data', f'week{week}.json')       # the working copy, if newer than the last commit
    if os.path.exists(cur):
        add(H, json.load(open(cur, encoding='utf-8')))
    # versions from before expected winnings were on the page: each team's chance times its seat value as it is now
    # (a seat value is fixed until DraftKings settles the team, so this is the number those versions would have shown)
    n = 0
    for pt in H['points']:
        if pt['ud_ev'] is None and pt['dk_ev'] is None:
            for c, x in pt['p'].items():
                seat = H['teams'][c].get('seat')
                pt['ev'][c] = _r(x * seat, 2) if x is not None and seat else None
            for site, f in (('UD', 'ud_ev'), ('DK', 'dk_ev')):
                v = [pt['ev'][c] for c in pt['ev'] if H['teams'][c]['site'] == site and pt['ev'][c] is not None]
                pt[f] = _r(sum(v), 2) if v else None
            pt['ev_from'] = 'later seat values'
            n += 1
    save(H)
    if n:
        print(f'{n} older points got expected winnings from the seat values now on the page')
    print(f'{path(week)}: {len(H["points"])} points from {len(log)} commits, {len(H["teams"])} teams, '
          f'{H["points"][0]["t"]} to {H["points"][-1]["t"]}')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--backfill', action='store_true', help='rebuild the file from every committed version of the page')
    ap.add_argument('--week', type=int, default=16)
    a = ap.parse_args()
    if a.backfill:
        backfill(a.week)
    else:
        sys.exit('nothing to do: --backfill rebuilds the file (live.py appends to it on its own)')
