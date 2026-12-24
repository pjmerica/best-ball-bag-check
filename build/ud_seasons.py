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
- Underdog's payments (the owner's transactions file, build/ud_money.py reads the same file): each prize names its
  tournament and round. Underdog's prizes are cumulative: each round pays every team that gets out of it the next
  round's minimum cash less what it has had, and the final pays the rest. Some rounds pay $0 (the minimum has not
  risen yet), so a count is taken only from the first round a tournament paid in that season on: from there each
  round pays every team that gets out of it (2025's counts equal the tracker's in every tournament but one; 2026's
  week-15 prizes equal the teams alive in week 16). A week-16 prize of more than twice the entry fee is a final
  seat; a smaller one is a bonus some contests pay week-16 losers (the 2024 Poodle paid $66 and $6; the 2025
  Schnauzer 2 team the tracker has out in week 16 got $3, its fee). For 2024, with no tracker, each team's chance is
  then taken given its tournament's count (paid), and the finals found this way go on the Hall of fame with every
  team that could be the one.
- 2025 results from the owner's tracker sheet: the "Adv. to W15 / W16 / W17" marks (build/sheet_2025.py,
  rosters.csv), matched to the exports by draft id. The same marks agree with DraftKings' entry history on all 377
  DraftKings teams. A blank counts as no (the owner marked the teams that advanced). The owner's corrections to the
  marks are in mark_fixes.csv next to rosters.csv (private: draft ids). For the teams that advanced, the points in
  weeks 15-17 are scored the same way (the pod's place is not known).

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
from ud_money import SRC as TX_SRC, classify as tx_classify, prize_name  # noqa: E402

PAST = os.path.join(RAW, 'ud_exposure_all')
PUB = os.path.join(ROOT, 'data', 'external', 'ud_public')
MARKS = os.path.join(ROOT, 'data', 'external', 'ud_sheet_2025', 'rosters.csv')     # the owner's Adv. to W15/16/17
FIXES = os.path.join(ROOT, 'data', 'external', 'ud_sheet_2025', 'mark_fixes.csv')  # the owner's corrections to them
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
        tournament=('Tournament Title', 'first'), draft=('Draft', 'first'), fee=('Tournament Entry Fee', 'first'), t_size=('Tournament Size', 'first'),
        prizes=('Tournament Total Prizes', 'first'), pod=('Draft Size', 'first'), first=('when', 'min'),
        n_picks=('Pick Number', 'size')).reset_index().rename(columns={'Draft Entry': 'entry'})
    E['playoff'] = (E.pod < 12) | (E.n_picks <= 12)
    yr, mo = E['first'].dt.year, E['first'].dt.month
    E['season'] = np.where(E.playoff, np.where(mo >= 9, yr, yr - 1), yr)
    E = E[E.season.isin(SEASONS)].reset_index(drop=True)
    return E, d[d['Draft Entry'].isin(E.entry)]


def read_marks(platform):
    """The tracker sheet's rows for one platform (build/sheet_2025.py), with the owner's corrections to its marks
    applied: mark_fixes.csv next to it (platform, draft, adv_w15, adv_w16, adv_w17, note; private, since it holds
    draft ids). Returns the rows and the drafts corrected."""
    m = pd.read_csv(MARKS, dtype={'draft': str})
    m = m[m.platform == platform].copy()
    fixed = set()
    if os.path.exists(FIXES):
        f = pd.read_csv(FIXES, dtype={'draft': str})
        for _, x in f[f.platform == platform].iterrows():
            hit = m.draft == x.draft
            if hit.any():
                m.loc[hit, ['adv_w15', 'adv_w16', 'adv_w17']] = [int(x.adv_w15), int(x.adv_w16), int(x.adv_w17)]
                fixed.add(x.draft)
    return m, fixed


def load_marks():
    """The owner's tracker marks for Underdog, per draft id: (week 15, week 16, week 17), 1 = Yes; the roster's
    players (normalized names), to check the match; and the drafts whose marks the owner corrected."""
    if not os.path.exists(MARKS):
        return {}, {}, set()
    m, fixed = read_marks('Underdog')
    one = m.drop_duplicates('draft')
    marks = {d: (int(a), int(b), int(c)) for d, a, b, c in zip(one.draft, one.adv_w15, one.adv_w16, one.adv_w17)}
    names = {d: set(g.player.map(nkey)) for d, g in m.groupby('draft')}
    return marks, names, fixed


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


def kmap_2025():
    """Advancing spots of the 2025 tournaments, from the owner's 2025 tracker sheet (build/sheet_2025.py)."""
    p = os.path.join(ROOT, 'data', 'external', 'ud_sheet_2025', 'structures.csv')
    if not os.path.exists(p):
        return {}
    s = pd.read_csv(p)
    s = s[(s.platform == 'Underdog') & s.adv_w15.notna()]
    return {str(t).strip(): int(k) for t, k in zip(s.tournament, s.adv_w15)}


def family(t):
    return re.sub(r'\s+\d+$', '', t)


def k_for(t, season, k26, k25):
    """Advancing spots per 12-team pod: Best Ball Mania 2; else the 2025 tracker's (for 2024 the nearest known
    season), by name, then by family (The Puppy 4 -> The Puppy) when the family agrees; else 2026's; else 2."""
    if t.startswith('Best Ball Mania'):
        return 2, "Best Ball Mania: 2 of 12 (Underdog's data)"
    tag = 'your 2025 tracker' if season == 2025 else 'as in 2025 (your tracker)'
    for src, label in ((k25, tag), (k26, 'as in 2026')):
        if t in src:
            return src[t], f'{src[t]} of 12, {label}'
        ks = {v for name, v in src.items() if family(name) == family(t)}
        if len(ks) == 1:
            k = ks.pop()
            return k, f'{k} of 12, {label} ({family(t)})'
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


def calib(kn):
    """Chance to reach week 15 against what happened, by band of the chance (teams with a known result)."""
    out = []
    for lo, hi in ((0, .1), (.1, .2), (.2, .3), (.3, .5), (.5, 1.01)):
        g = [t for t in kn if lo <= t['p'] < hi]
        if g:
            out.append({'band': f'{int(lo * 100)}-{min(int(hi * 100), 100)}%', 'n': len(g), 'exp': round(sum(t['p'] for t in g), 2),
                        'adv': sum(t['known']['adv'] for t in g)})
    return out


# ------------------------------------------------------------------ Underdog's payments
TX_ROUNDS = (('Qual', 15), ('QF', 16), ('SF', 17))      # the round paid -> the week its teams went on to
SEAT_X = 2                                               # a week-16 prize over 2x the entry fee = a final seat


def payments():
    """Season-long best ball prizes from the newest transactions file: {(season, tournament): {round: [amounts]}}."""
    files = sorted(glob.glob(os.path.join(TX_SRC, 'transactions_*.csv')), key=os.path.getmtime)
    if not files:
        return {}
    t = pd.read_csv(files[-1])
    t = t[t['item'].isin(['TournamentRoundDraftEntry', 'TournamentPayout'])].copy()
    t['ts'] = pd.to_datetime(t.timestamp.str[:19])
    out = {}
    for _, r in t.iterrows():
        kind, season = tx_classify(r)
        if kind != 'season':
            continue
        name, rd = prize_name(r['description'])
        out.setdefault((int(season), name), {}).setdefault(rd, []).append(float(r['amount']))
    return out


def cond_chance(ps, lo, hi):
    """Each team's chance to have advanced given that between lo and hi of them did (independent chances ps)."""
    ps = [min(max(float(p), 1e-6), 1 - 1e-6) for p in ps]

    def dist(qs):                      # Poisson-binomial: P(N = j)
        d = np.zeros(len(qs) + 1)
        d[0] = 1.0
        for q in qs:
            d[1:] = d[1:] * (1 - q) + d[:-1] * q
            d[0] *= 1 - q
        return d
    tot = dist(ps)[lo:hi + 1].sum()
    out = []
    for i, p in enumerate(ps):
        rest = dist(ps[:i] + ps[i + 1:])
        out.append(float(p * rest[max(lo - 1, 0):hi].sum() / tot) if tot > 0 else None)
    return out


def paid_results(teams, P):
    """What the payments say, per season and tournament (regular season). For a season with no tracker (2024) each
    team gets paid = its chance to reach weeks 15, 16 and 17 given the counts. Returns the per-season summary, the
    per-tournament counts and, for the Hall of fame, each final found with the teams that could have been in it."""
    seasons, tours, finals = {}, {}, []
    names = {(t['season'], t['tournament']) for t in teams if not t['playoff']} | set(P)
    for season, name in sorted(names):
        T = [t for t in teams if t['season'] == season and not t['playoff'] and t['tournament'] == name]
        R = P.get((season, name), {})
        if not any(rd in R for rd, _ in TX_ROUNDS + (('Final', 18),)):
            continue                    # paid nothing (or another format): no count
        fee = T[0]['fee'] if T else None
        first = min(i for i, (rd, _) in enumerate(TX_ROUNDS + (('Final', 18),)) if rd in R)
        n = {}
        for i, (rd, wk) in enumerate(TX_ROUNDS):
            if i < first:
                n[wk] = None            # before the first round it paid in: a $0 round, or nobody got out
            elif rd == 'SF' and fee:
                n[wk] = sum(a > SEAT_X * fee for a in R.get('SF', []))
            else:
                n[wk] = len(R.get(rd, []))
        fin = R.get('Final', [])
        rec = {'w15': n[15], 'w16': n[16], 'w17': n[17], 'sf': R.get('SF', []), 'final': fin, 'teams': len(T)}
        tours[(season, name)] = rec
        S = seasons.setdefault(season, {'w15': 0, 'w15_min': 0, 'w16': 0, 'w17': 0, 'final_won': 0.0, 'counted': 0,
                                        'counted_exp': 0.0, 'not_exported': []})
        if not T:
            S['not_exported'].append({'tournament': name, 'reached': max([w for w, v in n.items() if v] or [15])})
        if n[15] is not None:
            S['w15'] += n[15]
            S['counted'] += len(T)
            S['counted_exp'] += sum(t['p'] for t in T)
        elif n[16]:
            S['w15_min'] += n[16]        # paid nothing for weeks 1-14 there, but n went on from week 15
        S['w16'] += n[16] or 0
        S['w17'] += n[17] or 0
        S['final_won'] += sum(fin)
        # each team's chance given the counts (a season with no tracker only)
        free = [t for t in T if 'known' not in t]
        if not free or len(free) < len(T):
            continue
        ps = [t['p'] for t in free]
        if n[15] is not None:
            q = cond_chance(ps, min(n[15], len(free)), min(n[15], len(free)))
        elif n[16]:
            q = cond_chance(ps, n[16], len(free))
        else:
            continue
        sq = sum(q)
        for t, qi in zip(free, q):
            p16 = qi * n[16] / sq if n[16] is not None and sq else None
            p17 = p16 * n[17] / n[16] if p16 is not None and n[17] is not None and n[16] else (0.0 if n[17] == 0 else None)
            t['paid'] = {'p15': round(qi, 4), 'p16': None if p16 is None else round(min(p16, 1.0), 4),
                         'p17': None if p17 is None else round(min(p17, 1.0), 4)}
        if n[17]:
            cand = sorted([t for t in free if (t['paid']['p17'] or 0) >= 0.05], key=lambda t: -t['paid']['p17'])
            finals.append({'season': season, 'tournament': name, 'fee': fee, 'seats': n[17], 'final_won': round(sum(fin), 2),
                           'sf': R.get('SF', []), 'qual': R.get('Qual', []), 'qf': R.get('QF', []), 'teams': len(T),
                           'paid_w15': n[15], 'paid_w16': n[16], 'candidates': [t['code'] for t in cand]})
    for season, S in seasons.items():
        S['uncounted'] = sum(t['season'] == season and not t['playoff'] for t in teams) - S['counted']
        S['counted_exp'] = round(S['counted_exp'], 2)
        S['final_won'] = round(S['final_won'], 2)
    return seasons, tours, finals


# ------------------------------------------------------------------ why: your players and builds against the field's
WHY_FIELD = {(2024, False): 'bbm5_rd1', (2025, False): 'bbm6_rd1', (2024, True): 'wtewc_rd1'}
EARLY = 5                    # the same "early" as fetch_ud_public.py: the team's first 5 picks
BUILD_DIMS = ('rb_early', 'wr_early', 'qb', 'te', 'qb_first', 'te_first')


def nkey(name):
    return norm_name(name).replace(' ', '')


def bucket_round(r):         # as in fetch_ud_public.py
    return 'none' if r is None else ('1-3' if r <= 3 else '4-6' if r <= 6 else '7-9' if r <= 9 else '10-12' if r <= 12 else '13+')


def build_of(pos):
    """The team's build from its positions in pick order, in the buckets the field file uses."""
    rnd = range(1, len(pos) + 1)
    first = lambda q: next((r for p, r in zip(pos, rnd) if p == q), None)  # noqa: E731
    early = lambda q: sum(1 for p, r in zip(pos, rnd) if p == q and r <= EARLY)  # noqa: E731
    return {'rb_early': str(min(early('RB'), 4)), 'wr_early': str(min(early('WR'), 4)), 'qb': str(min(pos.count('QB'), 4)),
            'te': str(min(pos.count('TE'), 4)), 'qb_first': bucket_round(first('QB')), 'te_first': bucket_round(first('TE'))}


def load_field_players(key):
    f, b = os.path.join(PUB, f'{key}_players.csv'), os.path.join(PUB, f'{key}_builds.json')
    if not (os.path.exists(f) and os.path.exists(b)):
        return None, None
    p = pd.read_csv(f)
    p['k'] = p.player_name.map(nkey)
    p['pos'] = p.position.replace({'FB': 'RB'})
    p['adp_s'], p['pts_s'] = p.adp * p.teams, p.counted_pts * p.teams
    g = p.groupby(['k', 'pos']).agg(name=('player_name', 'first'), teams=('teams', 'sum'), adp_s=('adp_s', 'sum'),
                                    pts_s=('pts_s', 'sum'), adv=('advanced', 'sum'))
    g['adp'], g['pts'], g['rate'] = g.adp_s / g.teams, g.pts_s / g.teams, g.adv / g.teams
    return g, json.load(open(b))


def round_band(r, n_picks):
    lo = 3 * ((r - 1) // 3) + 1
    return f'{lo}-{min(lo + 2, n_picks)}' if lo < n_picks else str(lo)


def build_why(d, teams, fields):
    """Per season: the players you drafted against the whole field's (exposure, ADP, how often teams holding them
    advanced), how your picks in each band of rounds did, and your builds against the field's builds."""
    out = {}
    for (season, playoff), key in WHY_FIELD.items():
        T = [t for t in teams if t['season'] == season and t['playoff'] == playoff]
        G, B = load_field_players(key)
        if not T or G is None:
            continue
        pod = 6 if playoff else 12
        N, base = B['teams'], B['advanced'] / B['teams']
        p_of = {t['_entry']: t['p'] for t in T}
        adv_of = {t['_entry']: t['known']['adv'] for t in T if 'known' in t}      # real results, where known
        x = d[d['Draft Entry'].isin(p_of)].sort_values(['Draft Entry', 'Pick Number']).copy()
        x['k'] = x.name.map(nkey)
        x['pos'] = x.Position.replace({'FB': 'RB'})
        x['rnd'] = x.groupby('Draft Entry').cumcount() + 1
        x['p'] = x['Draft Entry'].map(p_of)
        x['adv'] = x['Draft Entry'].map(adv_of)
        x = x.join(G[['rate']], on=['k', 'pos'])
        # a player listed under another position in the field file: take the name alone (his most-drafted row)
        Gk = G.reset_index().sort_values('teams').drop_duplicates('k', keep='last').set_index('k')
        miss = x.rate.isna()
        x.loc[miss, 'rate'] = x.loc[miss, 'k'].map(Gk.rate)
        n_my = len(T)
        # players: everyone you drafted, plus the field's regulars (in 25%+ of drafts) you never took
        mine = x.groupby(['k', 'pos']).agg(name=('name', 'first'), n=('Draft Entry', 'nunique'), my_pick=('Pick Number', 'mean'),
                                           my_p=('p', 'mean'), my_known=('adv', 'count'), my_adv=('adv', 'sum'))
        rows = []
        mine_k = {k for k, _ in mine.index}
        keys = set(mine.index) | {k for k in G.index[G.teams >= 0.25 * N / pod] if k[0] not in mine_k}
        for k in keys:
            m = mine.loc[k] if k in mine.index else None
            f = G.loc[k] if k in G.index else (Gk.loc[k[0]] if k[0] in Gk.index else None)
            rows.append({'name': (m['name'] if m is not None else f['name']), 'pos': k[1],
                         'n': int(m['n']) if m is not None else 0,
                         'my_pct': round(100 * m['n'] / n_my, 1) if m is not None else 0.0,
                         'my_pick': round(float(m['my_pick']), 1) if m is not None else None,
                         'my_p': round(float(m['my_p']), 4) if m is not None else None,
                         'my_known': int(m['my_known']) if m is not None else 0,
                         'my_adv': int(m['my_adv']) if m is not None else 0,
                         'my_rate': round(float(m['my_adv'] / m['my_known']), 4) if m is not None and m['my_known'] else None,
                         'field_pct': round(100 * f['teams'] / N, 2) if f is not None else None,
                         'adp': round(float(f['adp']), 1) if f is not None else None,
                         'rate': round(float(f['rate']), 4) if f is not None else None,
                         'pts': round(float(f['pts']), 1) if f is not None else None})
        rows.sort(key=lambda r: (-r['n'], r['adp'] if r['adp'] is not None else 999))
        # picks by band of rounds: the field's advance rate for the players you took there (every band's field
        # average is the base rate: each field team has one pick in every round)
        n_picks = 10 if playoff else 18
        xb = x[x.rnd <= n_picks].copy()
        xb['band'] = [round_band(r, n_picks) for r in xb.rnd]
        bands = [{'band': b, 'picks': int(len(g)), 'matched': int(g.rate.notna().sum()), 'rate': round(float(g.rate.mean()), 4)}
                 for b, g in xb.groupby('band', sort=False)]
        bands.sort(key=lambda r: int(r['band'].split('-')[0]))
        # builds: yours against the field's
        tb = {e: build_of(g.pos.tolist()[:n_picks]) for e, g in x.groupby('Draft Entry')}
        builds = {}
        for dim in BUILD_DIMS:
            vals = []
            for v, fb in B['builds'][dim].items():
                es = [e for e, b in tb.items() if b[dim] == v]
                my = [p_of[e] for e in es]
                vals.append({'v': v, 'field_n': fb['teams'], 'field_pct': round(100 * fb['teams'] / N, 2),
                             'rate': round(fb['advanced'] / fb['teams'], 4), 'field_pts': fb['avg_pts'],
                             'n': len(my), 'my_pct': round(100 * len(my) / n_my, 1),
                             'my_p': round(float(np.mean(my)), 4) if my else None,
                             'my_known': sum(e in adv_of for e in es), 'my_adv': sum(adv_of.get(e, 0) for e in es)})
                vals[-1]['my_rate'] = round(vals[-1]['my_adv'] / vals[-1]['my_known'], 4) if vals[-1]['my_known'] else None
            builds[dim] = vals
        out[f'{season}{"p" if playoff else ""}'] = {
            'field': fields[f'{season}_playoff' if playoff else season]['contest'], 'field_teams': N, 'base': round(base, 4),
            'pod': pod, 'teams': n_my, 'early_rounds': EARLY, 'picks': int(len(x)), 'matched': int(x.rate.notna().sum()),
            'pick_rate': round(float(x.rate.mean()), 4), 'bands': bands, 'players': rows, 'builds': builds,
            'my_known': len(adv_of), 'my_adv': int(sum(adv_of.values())),
            'my_base': round(sum(adv_of.values()) / len(adv_of), 4) if adv_of else None,
            'my_exp': round(sum(p_of[e] for e in adv_of) / len(adv_of), 4) if adv_of else None}
        print(f'why {season}{" playoffs" if playoff else ""}: {len(x)} picks ({int(x.rate.notna().sum())} found in {key}); '
              f'field advance rate of your players {x.rate.mean():.4f} vs base {base:.4f}; {len(rows)} player rows')
    return out


# ------------------------------------------------------------------ main
def main():
    E, d = load_exports()
    k26, k25 = kmap_2026(), kmap_2025()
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
            mine[e] = {'pts': float(g.roster_points.iloc[0]), 'adv': int(t in later), 'later': later.get(t, []), 'src': 'underdog'}
    marks, mark_names, mark_fixed = load_marks()
    mark_check = {'rosters': len(marks), 'found': 0, 'same_players': 0, 'fixed': []}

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
            tabs_late = weekly_table(season, [15, 16, 17])
            checks[season] = check_sample(FIELD[season], tabs['ud'], 'ud')
            print(f'  scoring check on {FIELD[season]} sample: {checks[season]}')
            for _, r in reg.iterrows():
                g = d[d['Draft Entry'] == r.entry].sort_values('Pick Number')
                wk, S, used, miss = score(list(zip(g.key, g.Position)), tabs[VARIANT(r.tournament)])
                for k in miss:
                    missing_all[k] = missing_all.get(k, 0) + 1
                k, ksrc = k_for(r.tournament, season, k26, k25)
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
                late, SL, UL, _ = score(list(zip(g.key, g.Position)), tabs_late[VARIANT(r.tournament)])
                # the whole roster with weeks 15-17, kept for a finalist (the Hall of fame)
                t['_roster'] = [{'name': nm, 'pos': ps, 'season_pts': round(float(S[i].sum()), 1), 'r1_used': int(used[i].sum()),
                                 **{f'w{w}': round(float(SL[i, j]), 2) for j, w in enumerate((15, 16, 17))},
                                 **{f'c{w}': bool(UL[i, j]) for j, w in enumerate((15, 16, 17))}}
                                for i, (nm, ps) in enumerate(zip(g.name, g.Position))]
                t['_late'] = [round(float(v), 2) for v in late]
                if r.entry in mine:
                    t['known'] = mine[r.entry]
                elif r.draft in marks:
                    a15, a16, a17 = marks[r.draft]
                    mark_check['found'] += 1
                    mark_check['same_players'] += mark_names[r.draft] == set(g.name.map(nkey))
                    reached = 17 if a17 else 16 if a16 else 15 if a15 else 14
                    t['known'] = {'adv': int(reached > 14), 'reached': reached, 'src': 'tracker',
                                  'later': t['_late'][:reached - 14]}
                    if r.draft in mark_fixed:
                        t['known']['fixed'] = True     # the owner corrected the sheet's mark
                    if reached == 17:       # a finalist: the whole roster, for the Hall of fame
                        t['roster'] = t['_roster']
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
    own = [(t['pts'], t['known']['pts']) for t in teams if 'known' in t and 'pts' in t['known']]
    if own:
        diff = [abs(a - b) for a, b in own]
        print(f'your teams in the public files: {len(own)}, our points vs Underdog\'s: max diff {max(diff):.2f}')
        checks['yours'] = {'teams': len(own), 'max_abs': round(max(diff), 2)}

    if marks:
        print(f"tracker marks: {mark_check['rosters']} Underdog rosters, {mark_check['found']} found in the exports by draft id, "
              f"{mark_check['same_players']} with the same players, {len(mark_fixed)} corrected by the owner")
        checks['marks'] = mark_check
    why = build_why(d, teams, fields)

    # codes, in draft order
    teams.sort(key=lambda t: (t['season'], t['playoff'], t['date']))
    n_by = {}
    for t in teams:
        tag = f"U{str(t['season'])[2:]}{'P' if t['playoff'] else ''}"
        n_by[tag] = n_by.get(tag, 0) + 1
        t['code'] = f'{tag}-{n_by[tag]:03d}'
        if t.get('known', {}).get('fixed'):
            mark_check['fixed'].append(t['code'])
        t.pop('_entry')

    # what Underdog's payments say (2024: each team's chance given its tournament's count; finals for the Hall of fame)
    P = payments()
    paid_s, paid_t, paid_finals = paid_results(teams, P) if P else ({}, {}, [])
    by_code = {t['code']: t for t in teams}
    for f in paid_finals:
        for c in f['candidates']:
            by_code[c]['later'] = by_code[c]['_late']
            by_code[c]['roster'] = by_code[c]['_roster']
        who = ', '.join('%s %.0f%%' % (c, 100 * by_code[c]['paid']['p17']) for c in f['candidates'])
        print(f"  {f['season']} {f['tournament']}: {f['seats']} final seat(s) by the payments (week 16 paid {f['sf']}, "
              f"final paid {f['final_won']}); could be {who}")
    paid_check = []          # a season with a tracker: its counts against the payments, tournament by tournament
    for (season, name), rec in sorted(paid_t.items()):
        T = [t for t in teams if t['season'] == season and not t['playoff'] and t['tournament'] == name]
        if not T or not all(t.get('known', {}).get('src') == 'tracker' for t in T):
            continue
        for w in (15, 16, 17):
            paid_n = rec[f'w{w}']
            mk = sum(t['known'].get('reached', 0) >= w for t in T)
            if paid_n is not None and paid_n != mk:
                paid_check.append({'season': season, 'tournament': name, 'week': w, 'tracker': mk, 'paid': paid_n,
                                   'teams': [t['code'] for t in T if t['known'].get('reached', 0) >= w]})
    for x in paid_check:
        print(f"  payments vs tracker: {x['season']} {x['tournament']} reached week {x['week']}: tracker {x['tracker']} "
              f"({', '.join(x['teams'])}), paid {x['paid']}")
    for t in teams:
        t.pop('_late', None)
        t.pop('_roster', None)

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
                        'known_src': sorted({t['known']['src'] for t in kn}),
                        'known_exp': round(sum(t['p'] for t in kn), 2), 'known_even': round(sum(t['even'] for t in kn), 2),
                        'known_w16': sum(t['known'].get('reached', 0) >= 16 for t in kn),
                        'known_w17': sum(t['known'].get('reached', 0) >= 17 for t in kn),
                        'calib': calib(kn), 'paid': paid_s.get(season),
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
                      'best_p': round(float(g.p.max()), 4), 'best': g.loc[g.p.idxmax(), 'code'],
                      'known': int(g.known.notna().sum()) if 'known' in g else 0,
                      'adv': int(sum(k['adv'] for k in g.known if isinstance(k, dict))) if 'known' in g else 0,
                      **({'paid': {k: v for k, v in paid_t[(season, name)].items() if k in ('w15', 'w16', 'w17', 'final')}}
                         if not playoff and (season, name) in paid_t else {})})
    out = {'built': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'seasons': seasons, 'fields': fields,
           'checks': checks, 'tours': tours, 'teams': teams, 'why': why, 'paid_finals': paid_finals, 'paid_check': paid_check}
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
