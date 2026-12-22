"""Underdog 2024 and 2025: every team in the owner's old exposure exports, scored, with its chance to advance.

The exports (data/raw/ud_exposure_all/, one per slate and date; the newest copy of each entry wins) have every
roster but no results, and Underdog publishes results only for its flagship contests. So:

- Points: each roster scored week by week from that season's nflverse stats with Underdog's rules (half PPR, or
  the tournament's PPR / TE-premium variant) and the best-ball lineup (QB, 2 RB, 3 WR, TE, FLEX), weeks 1-14.
  Checked against Underdog's own points for every team in 40 public Best Ball Mania drafts per season and for the
  owner's teams in the public files.
- Chance to advance: the same season's real Best Ball Mania pods from Underdog's public files
  (build/fetch_ud_public.py). For a team with X points: drop it into each real 12-team pod in place of a random
  team and count how often X makes the top k. That is exact for a BBM-like field; the owner's smaller tournaments
  may have had a softer field, so it is an estimate.
- Advancing spots k per tournament: Best Ball Mania 2 of 12 (Underdog's data says 1 in 6). Others: the 2026
  tournament of the same name (bbmdb's field tables, build/ud.py), else the same contest family when all its 2026
  versions agree, else 2 of 12 ("assumed").
- Exact results where Underdog published them: the owner's Best Ball Mania V and Way Too Early Wild Card teams.

Playoff best ball (6-team pods, 10 rounds, drafted in November) is scored on the wild-card round from the
nflverse postseason rows and measured against the public Way Too Early Wild Card pods.

Writes docs/data/ud_seasons.json (no ids, no usernames; teams are U24-001 ...).
"""
import glob
import json
import os
import re
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (DOCS, LINEUPS, NFLVERSE, POS_CODE, PROC, RAW, ROOT, SKILL, best_ball,  # noqa: E402
                    load_weekly, norm_name, ud_points)

PAST = os.path.join(RAW, 'ud_exposure_all')
PUB = os.path.join(ROOT, 'data', 'external', 'ud_public')
OUT = os.path.join(DOCS, 'data', 'ud_seasons.json')
SEASONS = (2024, 2025)
FIELD = {2024: 'bbm5_rd1', 2025: 'bbm6_rd1'}
PLAYOFF_FIELD = {2024: 'wtewc_rd1'}
WEEKS = list(range(1, 15))
WILD_CARD_WEEK = 19                 # nflverse week number of the wild-card round (in that season's file)
# playoff best ball lineup (6-team drafts, 10 rounds): QB + 4 FLEX (RB/WR/TE). In Underdog's Way Too Early Wild
# Card file no team counts more than 5 players, any mix of RB/WR/TE behind one QB; this lineup reproduces 92% of
# 240 public teams to the cent (QB/RB/WR/TE/FLEX: 67%). The rest: Underdog left a scoring RB/WR out (unexplained).
LINEUPS['ud_po'] = {'QB': 1, 'RB': 0, 'WR': 0, 'TE': 0, 'FLEX': 4, 'SFLEX': 0}
VARIANT = lambda t: 'ud_tep' if 'TEP' in t else ('ud_ppr' if 'PPR' in t else 'ud')  # noqa: E731
UUID = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')


# ------------------------------------------------------------------ inputs
def load_exports():
    parts = []
    for f in sorted(glob.glob(os.path.join(PAST, '*.csv'))):
        m = re.search(r'_(\d{4}-\d{2}-\d{2})\.csv$', f)
        parts.append(pd.read_csv(f).assign(stamp=m.group(1) if m else ''))
    d = pd.concat(parts, ignore_index=True)
    d = d[d.stamp == d.groupby('Draft Entry').stamp.transform('max')]        # newest export of each entry
    d = d.drop_duplicates(['Draft Entry', 'Pick Number'])
    d['when'] = pd.to_datetime(d['Picked At'].str.replace(' UTC', '', regex=False), utc=True)
    d['key'] = (d['First Name'].fillna('') + ' ' + d['Last Name'].fillna('')).map(norm_name)
    d['name'] = (d['First Name'].fillna('') + ' ' + d['Last Name'].fillna('')).str.strip()
    E = d.groupby('Draft Entry').agg(
        tournament=('Tournament Title', 'first'), fee=('Tournament Entry Fee', 'first'), t_size=('Tournament Size', 'first'),
        prizes=('Tournament Total Prizes', 'first'), pod=('Draft Size', 'first'), first=('when', 'min'),
        n_picks=('Pick Number', 'size')).reset_index().rename(columns={'Draft Entry': 'entry'})
    E['playoff'] = (E.pod < 12) | (E.n_picks <= 12)
    yr, mo = E['first'].dt.year, E['first'].dt.month
    E['season'] = np.where(E.playoff, np.where(mo >= 9, yr, yr - 1), yr)
    E = E[E.season.isin(SEASONS)].reset_index(drop=True)
    return E, d[d['Draft Entry'].isin(E.entry)]


def weekly_table(season, weeks, post=False):
    """Points by (key, position) and week, every Underdog variant."""
    if post:
        w = pd.read_csv(os.path.join(NFLVERSE, f'stats_player_week_{season}.csv'), low_memory=False)
        w = w[(w.season_type == 'POST') & w.week.isin(weeks)].copy()
        w['key'] = w.player_display_name.map(norm_name)
        w = w[w.position.isin(SKILL + ('FB',))]
        w['ud'] = ud_points(w)
        w['ud_ppr'] = w.ud + 0.5 * w.receptions.fillna(0)
        w['ud_tep'] = w.ud + 0.5 * w.receptions.fillna(0) * (w.position == 'TE')
    else:
        w = load_weekly(season)
        w = w[w.week.isin(weeks)]
    w = w.assign(pos=w.position.replace({'FB': 'RB'}))
    tabs = {}
    for v in ('ud', 'ud_ppr', 'ud_tep'):
        t = w.pivot_table(index=['key', 'pos'], columns='week', values=v, aggfunc='sum').reindex(columns=weeks).fillna(0.0)
        by = {}
        for (k, p), row in zip(t.index, t.to_numpy(float)):
            by.setdefault(k, {})[p] = row
            by.setdefault('~' + k.replace(' ', ''), {})[p] = row      # Underdog's files drop hyphens: "SmithNjigba"
        tabs[v] = (by, len(weeks))
    return tabs


def lookup(tab, key, pos):
    """A player's weekly points: by name and position, else the name alone (the highest-scoring if two)."""
    by, W = tab
    if key not in by:
        key = '~' + key.replace(' ', '')
    if key not in by:
        return np.zeros(W), False
    rows = by[key]
    if pos in rows:
        return rows[pos], True
    return max(rows.values(), key=lambda r: r.sum()), True


def score(players, tab, fmt='ud'):
    """players: list of (key, pos). Returns weekly totals, the player x week points and the counted mask."""
    n, W = len(players), tab[1]
    S = np.zeros((n, W))
    miss = []
    for i, (k, p) in enumerate(players):
        S[i], ok = lookup(tab, k, p)
        if not ok:
            miss.append(k)
    P = np.array([POS_CODE.get(p, -1) for _, p in players])
    wk = np.zeros(W)
    used = np.zeros((n, W), dtype=bool)
    for j in range(W):
        wk[j], used[:, j] = best_ball(S[:, j], P, fmt, return_used=True)
    return wk, S, used, miss


# ------------------------------------------------------------------ the field: real pods
def load_field(key):
    t = pd.read_csv(os.path.join(PUB, f'{key}_teams.csv'))
    size = t.groupby('draft_id').size()
    n = int(size.mode().iloc[0])
    all_teams = len(t)
    t = t[t.draft_id.isin(size[size == n].index)].sort_values(['draft_id', 'roster_points'], ascending=[True, False])
    S = t.roster_points.to_numpy(float).reshape(-1, n)
    # how many advanced: the next round's file (round 1's made_playoffs is 0 on every row)
    nxt = json.load(open(os.path.join(PUB, key.replace('_rd1', '_rd2') + '.json')))
    rate = nxt['teams'] / all_teams
    return {'key': key, 'n': n, 'S': S, 'all': np.sort(S.ravel()), 'adv_rate': rate, 'k': int(round(rate * n)),
            'pods': len(S), 'teams': S.size, 'next_round': nxt['teams']}


def p_adv(x, F, k):
    """Chance that X points finish top k in a real pod (X takes a random team's place)."""
    S, n = F['S'], F['n']
    k = min(k, n - 1)
    A = F.setdefault(('A', k), np.sort(S[:, k]))        # others' k-th best when the replaced team was in the top k
    B = F.setdefault(('B', k), np.sort(S[:, k - 1]))    # ... and when it was not
    fa = np.searchsorted(A, x, 'left') / len(A)
    fb = np.searchsorted(B, x, 'left') / len(B)
    return k / n * fa + (n - k) / n * fb


def pctile(x, F):
    return float(np.searchsorted(F['all'], x, 'left') / len(F['all']))


# ------------------------------------------------------------------ checks against Underdog's own points
def check_sample(key, tab, fmt):
    f = os.path.join(PUB, f'{key}_sample.csv')
    if not os.path.exists(f):
        return None
    s = pd.read_csv(f)
    s['key'] = s.player_name.map(norm_name)
    diffs, missing = [], set()
    for e, g in s.groupby('draft_entry_id'):
        wk, _, _, miss = score(list(zip(g.key, g.position_name)), tab, fmt)
        missing.update(miss)
        diffs.append(wk.sum() - g.roster_points.iloc[0])
    d = np.abs(np.array(diffs))
    out = {'teams': len(d), 'exact': round(float((d < 0.015).mean()), 4), 'within_1': round(float((d < 1).mean()), 4),
           'mean_abs': round(float(d.mean()), 3), 'max_abs': round(float(d.max()), 2)}
    if fmt != 'ud_po':        # in the postseason most players' teams simply did not play
        out['missing'] = sorted(missing)
    return out


def kmap_2026():
    p = os.path.join(PROC, 'ud_teams.parquet')
    if not os.path.exists(p):
        return {}
    u = pd.read_parquet(p)
    u = u[u.field_alive_rate.between(0.03, 0.5)]
    return u.groupby('tournament').k_adv.first().astype(int).to_dict()


def k_for(t, k26):
    if t.startswith('Best Ball Mania'):
        return 2, "Best Ball Mania: 2 of 12 (Underdog's data)"
    if t in k26:
        return k26[t], f'{k26[t]} of 12, as in 2026'
    base = re.sub(r'\s+\d+$', '', t)
    ks = {v for name, v in k26.items() if re.sub(r'\s+\d+$', '', name) == base}
    if len(ks) == 1:
        k = ks.pop()
        return k, f'{k} of 12, as {base} in 2026'
    return 2, 'assumed 2 of 12'


def season_2026():
    """2026 as the Underdog tab has it: every pod settled (site.json), so the actual count is real."""
    p = os.path.join(DOCS, 'data', 'site.json')
    if not os.path.exists(p):
        return None
    J = json.load(open(p, encoding='utf-8'))
    h, pods = J['head'], J['ud']['pods']
    fees = [t['fee'] for t in J['ud']['teams'] if t.get('fee') is not None]
    return {'season': 2026, 'teams': h['ud_pods'], 'fees': round(float(sum(fees)), 2), 'fees_known': len(fees),
            'avg_pts': round(float(np.mean([p['tot'] for p in pods if p.get('tot') is not None])), 1),
            'median_pctile': None, 'expected': h['ud_est_adv'], 'even': h['ud_base_exp'],
            'known': h['ud_pod_known'], 'known_adv': h['ud_pod_adv'], 'current': True,
            'note': (f"advanced = top k of {h['ud_pod_known']} real pods with a known cut; expected = from points, for the "
                     f"{h['ud_teams']} exported teams (the Underdog tab's estimate); equal odds for the {h['ud_base_n']} settled teams")}


# ------------------------------------------------------------------ main
def main():
    E, d = load_exports()
    k26 = kmap_2026()
    print(f'{len(E)} Underdog entries in {sorted(E.season.unique())}: '
          f'{E.groupby(["season", "playoff"]).size().to_dict()} (season, playoff)')
    mine = {}
    for key in list(FIELD.values()) + list(PLAYOFF_FIELD.values()):
        f = os.path.join(PUB, f'{key}_mine.csv')
        if not os.path.exists(f):
            continue
        later = {}                                   # tournament entry -> points in each later round reached
        for rnd in (2, 3, 4):
            jf = os.path.join(PUB, key.replace('_rd1', f'_rd{rnd}') + '.json')
            if os.path.exists(jf):
                for t, pts in json.load(open(jf))['mine_advanced'].items():
                    later.setdefault(t, []).append(round(pts, 2))
        m = pd.read_csv(f)
        for e, g in m.groupby('draft_entry_id'):
            t = g.tournament_entry_id.iloc[0]
            mine[e] = {'pts': float(g.roster_points.iloc[0]), 'adv': int(t in later), 'later': later.get(t, [])}

    teams, checks, fields, missing_all = [], {}, {}, {}
    for season in SEASONS:
        Es = E[E.season == season]
        reg = Es[~Es.playoff]
        po = Es[Es.playoff]
        if len(reg):
            F = load_field(FIELD[season])
            fields[season] = {'contest': {2024: 'Best Ball Mania V', 2025: 'Best Ball Mania VI'}[season], 'pods': F['pods'],
                              'teams': F['teams'], 'adv_rate': round(F['adv_rate'], 4), 'k': F['k'],
                              'median': round(float(np.median(F['all'])), 1),
                              'cut2': round(float(np.median(F['S'][:, 1])), 1), 'next_round': F['next_round']}
            print(f'{season} field {F["key"]}: {F["pods"]:,} pods, advance rate {F["adv_rate"]:.4f} (k={F["k"]}), '
                  f'median {np.median(F["all"]):.1f}, median 2nd place {np.median(F["S"][:, 1]):.1f}')
            tabs = weekly_table(season, WEEKS)
            checks[season] = check_sample(FIELD[season], tabs['ud'], 'ud')
            print(f'  scoring check on {FIELD[season]} sample: {checks[season]}')
            for _, r in reg.iterrows():
                g = d[d['Draft Entry'] == r.entry].sort_values('Pick Number')
                wk, S, used, miss = score(list(zip(g.key, g.Position)), tabs[VARIANT(r.tournament)])
                for k in miss:
                    missing_all[k] = missing_all.get(k, 0) + 1
                k, ksrc = k_for(r.tournament, k26)
                x = float(wk.sum())
                # the field is 18-player Best Ball Mania teams; a 20-player team (The Little Board) is measured on
                # its first 18 picks, since its opponents had the same 2 extra players
                xc = x if len(g) <= 18 else float(score(list(zip(g.key, g.Position))[:18], tabs[VARIANT(r.tournament)])[0].sum())
                counted = (S * used).sum(axis=1)
                top = np.argsort(-counted)[:3]
                t = {'season': season, 'playoff': False, 'tournament': r.tournament, 'date': r['first'].strftime('%Y-%m-%d'),
                     'fee': float(r.fee), 'pod': int(r.pod), 'n_picks': len(g), 'k': int(k), 'k_src': ksrc, 'pts': round(x, 2),
                     'weeks': [round(float(v), 2) for v in wk], 'pctile': round(pctile(xc, F), 4),
                     'p': round(float(p_adv(xc, F, k)), 4), 'even': round(k / int(r.pod), 4),
                     'top': [{'name': g.name.iloc[i], 'pos': g.Position.iloc[i], 'pts': round(float(counted[i]), 1)} for i in top],
                     '_entry': r.entry}
                if r.entry in mine:
                    t['known'] = mine[r.entry]
                teams.append(t)
        if len(po) and season in PLAYOFF_FIELD:
            F = load_field(PLAYOFF_FIELD[season])
            fields[f'{season}_playoff'] = {'contest': 'Way Too Early Wild Card', 'pods': F['pods'], 'teams': F['teams'],
                                           'adv_rate': round(F['adv_rate'], 4), 'k': F['k'], 'n': F['n'],
                                           'median': round(float(np.median(F['all'])), 2), 'next_round': F['next_round']}
            print(f'{season} playoff field: {F["pods"]:,} pods of {F["n"]}, advance rate {F["adv_rate"]:.4f} (k={F["k"]})')
            tabs = weekly_table(season, [WILD_CARD_WEEK], post=True)
            checks[f'{season}_playoff'] = check_sample(PLAYOFF_FIELD[season], tabs['ud'], 'ud_po')
            print(f'  scoring check on {PLAYOFF_FIELD[season]} sample: {checks[f"{season}_playoff"]}')
            for _, r in po.iterrows():
                g = d[d['Draft Entry'] == r.entry].sort_values('Pick Number')
                wk, S, used, miss = score(list(zip(g.key, g.Position)), tabs[VARIANT(r.tournament)], 'ud_po')
                x = float(wk.sum())
                counted = (S * used).sum(axis=1)
                top = np.argsort(-counted)[:3]
                t = {'season': season, 'playoff': True, 'tournament': r.tournament, 'date': r['first'].strftime('%Y-%m-%d'),
                     'fee': float(r.fee), 'pod': int(r.pod), 'k': F['k'], 'k_src': f'{F["k"]} of {F["n"]} (Underdog\'s data)',
                     'pts': round(x, 2), 'weeks': [round(x, 2)], 'pctile': round(pctile(x, F), 4),
                     'p': round(float(p_adv(x, F, F['k'])), 4), 'even': round(F['k'] / F['n'], 4),
                     'top': [{'name': g.name.iloc[i], 'pos': g.Position.iloc[i], 'pts': round(float(counted[i]), 1)} for i in top],
                     '_entry': r.entry}
                if r.entry in mine:
                    t['known'] = mine[r.entry]
                teams.append(t)

    if missing_all:
        print('players with no nflverse rows (scored 0):', ', '.join(f'{k} ({n})' for k, n in sorted(missing_all.items(), key=lambda x: -x[1])))
    # our points vs Underdog's for the owner's teams in the public files
    own = [(t['pts'], t['known']['pts']) for t in teams if 'known' in t]
    if own:
        diff = [abs(a - b) for a, b in own]
        print(f'your teams in the public files: {len(own)}, our points vs Underdog\'s: max diff {max(diff):.2f}')
        checks['yours'] = {'teams': len(own), 'max_abs': round(max(diff), 2)}

    # codes, in draft order
    teams.sort(key=lambda t: (t['season'], t['playoff'], t['date']))
    n_by = {}
    for t in teams:
        tag = f"U{str(t['season'])[2:]}{'P' if t['playoff'] else ''}"
        n_by[tag] = n_by.get(tag, 0) + 1
        t['code'] = f'{tag}-{n_by[tag]:03d}'
        t.pop('_entry')

    seasons = []
    for season in SEASONS:
        T = [t for t in teams if t['season'] == season and not t['playoff']]
        if not T:
            continue
        kn = [t for t in T if 'known' in t]
        seasons.append({'season': season, 'teams': len(T), 'fees': round(sum(t['fee'] for t in T), 2),
                        'avg_pts': round(float(np.mean([t['pts'] for t in T])), 1),
                        'median_pctile': round(float(np.median([t['pctile'] for t in T])), 4),
                        'expected': round(sum(t['p'] for t in T), 2), 'even': round(sum(t['even'] for t in T), 2),
                        'assumed_k': sum(t['k_src'].startswith('assumed') for t in T),
                        'known': len(kn), 'known_adv': sum(t['known']['adv'] for t in kn),
                        'p_dist': np.histogram([t['p'] for t in T], bins=10, range=(0, 1))[0].tolist()})
    s26 = season_2026()
    if s26:
        seasons.append(s26)
    tours = []
    for (season, playoff, name), g in pd.DataFrame(teams).groupby(['season', 'playoff', 'tournament']):
        tours.append({'season': int(season), 'playoff': bool(playoff), 'tournament': name, 'teams': len(g),
                      'fee': float(g.fee.iloc[0]), 'fees': round(float(g.fee.sum()), 2), 'k': int(g.k.iloc[0]),
                      'k_src': g.k_src.iloc[0], 'avg_pts': round(float(g.pts.mean()), 1),
                      'expected': round(float(g.p.sum()), 2), 'even': round(float(g.even.sum()), 2),
                      'best_p': round(float(g.p.max()), 4), 'best': g.loc[g.p.idxmax(), 'code']})
    out = {'built': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'seasons': seasons, 'fields': fields,
           'checks': checks, 'tours': tours, 'teams': teams}
    txt = json.dumps(out, separators=(',', ':'), default=lambda o: o.item() if hasattr(o, 'item') else str(o))
    assert not UUID.search(txt), 'an id would be published'
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write(txt)
    for s in seasons:
        print(f"  {s['season']}: {s['teams']} teams, fees ${s['fees']:,.2f}, expected to reach week 15 {s['expected']}, "
              f"equal odds {s['even']}, known {s['known']} ({s['known_adv']} advanced)")
    print(f'wrote {OUT} ({len(teams)} teams)')


if __name__ == '__main__':
    main()
