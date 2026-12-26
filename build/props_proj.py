"""Projections for games still to play, from sportsbook player props.

Source: the owner's AI_Agent_Work checkout, nfl-props/oddsapi.json on origin/master (its GitHub
workflow pulls The Odds API every few hours and again before each kickoff). Read with `git show`,
so the checkout's working tree is never touched; `fetch=True` runs `git fetch` first.

Each book's quote is re-derived the way FF Starters' "week 15-17 lines" project does it
(props.py / project.py there, backtested on 2026):
  yards           the book's line shifted to even money (normal spread 65 passing, 25 rushing/receiving)
  receptions,     a half-point line becomes the Poisson mean that gives the over its fair price;
  passing TDs     a quote already posted as a mean is used as is
  TDs             anytime-TD yes price less a 6% hold -> P(TD) -> expected TDs -ln(1 - p)
The median across books is then scaled to a mean with that project's 2026 calibration, and
interceptions / fumbles take its league rates. A stat with no prop takes the player's 2026 average.
"""
import json
import math
import os
import statistics
import subprocess
from statistics import NormalDist

from common import ROOT, norm_name

AGENT = os.environ.get('AI_AGENT_WORK', os.path.join(os.path.dirname(ROOT), 'AI_Agent_Work'))
REF = os.environ.get('PROPS_REF', 'origin/master')    # a commit to pin the props to (a rebuild compared before/after)
HALF_HOLD, ANYTIME_VIG = 0.0225, 0.94
YARD_SD = {'pass_yds': 65.0, 'rush_yds': 25.0, 'rec_yds': 25.0}
# FF Starters "week 15-17 lines" outputs/project.txt, fit on 2026 weeks 1-14
SCALE = {'pass_yds': 0.989, 'rush_yds': 1.057, 'rec_yds': 1.122, 'pass_tds': 0.929, 'receptions': 0.947,
         'any_tds': 0.798}
SPREAD = {'pass_yds': (70.8, 0.015), 'rush_yds': (10.6, 0.353), 'rec_yds': (12.1, 0.454)}
INT_QB = 0.70
BONUS_YDS = {'pass_yds': 300, 'rush_yds': 100, 'rec_yds': 100}     # DraftKings: +3 at each in one game
FUM = {'QB': 0.151, 'RB': 0.049, 'TE': 0.026, 'WR': 0.018}
# nflverse team codes the props feed spells differently (its game codes are 'DALLAR', 'JACHOU')
ODDS_TEAM = {'LA': 'LAR', 'JAX': 'JAC'}


def matchup_code(away, home):
    """the props feed's game code for two nflverse team codes: ('DAL', 'LA') -> 'DALLAR'"""
    return ODDS_TEAM.get(away, away) + ODDS_TEAM.get(home, home)


ALIASES = {'nathan carter': 'nate carter', 'hollywood brown': 'marquise brown', 'joshua palmer': 'josh palmer',
           'drew ogletree': 'andrew ogletree', 'zonovan knight': 'bam knight'}


def _implied(o):
    try:
        o = float(o)
    except (TypeError, ValueError):
        return None
    if o == 0:
        return None
    return -o / (-o + 100.0) if o < 0 else 100.0 / (o + 100.0)


def _fair_over(o):
    p = _implied(o)
    return None if p is None else min(max(p - HALF_HOLD, 0.01), 0.99)


def _count_mean(line, o):
    p_over = _fair_over(o)
    if p_over is None or line is None or line < 0:
        return None
    if abs(line - (int(line) + 0.5)) > 1e-9:
        return float(line)          # already posted as an expected count
    k = int(line) + 1

    def at_least(lam):
        term, cdf = math.exp(-lam), 0.0
        for i in range(k):
            cdf += term
            term *= lam / (i + 1)
        return 1.0 - cdf

    lo, hi = 1e-4, 60.0
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if at_least(mid) < p_over else (lo, mid)
    return (lo + hi) / 2


def _derive(stat, quotes):
    vals = []
    for q in quotes or []:
        raw = q.get('posted', q.get('line'))
        raw = None if raw is None else float(raw)
        if stat in YARD_SD:
            pr = _fair_over(q.get('odds'))
            if raw is not None:
                vals.append(max(0.0, raw + (NormalDist().inv_cdf(pr) * YARD_SD[stat] if pr is not None else 0.0)))
        elif stat in ('pass_tds', 'receptions'):
            m = _count_mean(raw, q.get('odds'))
            if m is not None:
                vals.append(m)
        elif stat == 'any_tds':
            p = _implied(q.get('odds'))
            if p is not None:
                vals.append(-math.log(1 - min(p * ANYTIME_VIG, 0.95)))
    return statistics.median(vals) if vals else None


def load(fetch=False):
    """newest oddsapi.json from the AI_Agent_Work checkout, or None"""
    if not os.path.isdir(os.path.join(AGENT, '.git')):
        return None
    if fetch:
        subprocess.run(['git', '-C', AGENT, 'fetch', '-q', 'origin', 'master'], capture_output=True, timeout=120)
    r = subprocess.run(['git', '-C', AGENT, 'show', f'{REF}:nfl-props/oddsapi.json'], capture_output=True,
                       timeout=120)
    if r.returncode:
        return None
    return json.loads(r.stdout.decode('utf-8'))


def projections(d, matchups, season_avg, pos_of):
    """{key: dict(m_ud, m_dk, stats, ...)} for players in the given games, as the feed's away+home codes
    ('NEKC'; build them with matchup_code, which spells LA and JAX the feed's way). season_avg: key -> per-game actuals (pass_yds, ..., any_tds) to fill missing stats."""
    out = {}
    for p in d.get('players', []):
        mu = p.get('matchup') or ''
        if mu not in matchups:
            continue
        k = norm_name(p['name'])
        k = ALIASES.get(k, k)
        pos = pos_of.get(k)
        if pos not in FUM:
            continue
        st = {s: _derive(s, v.get('quotes')) for s, v in p['stats'].items()}
        need = ('pass_yds', 'pass_tds', 'rush_yds', 'any_tds') if pos == 'QB' else ('rush_yds', 'rec_yds', 'receptions', 'any_tds')
        filled = []
        for s in need:
            if st.get(s) is None:
                st[s] = (season_avg.get(k) or {}).get(s, 0.0)
                filled.append(s)
        e = {s: (st.get(s) or 0.0) * SCALE[s] for s in SCALE}
        ints = INT_QB if pos == 'QB' else 0.0
        fum = FUM[pos]
        rush_rec_yds = e['rush_yds'] + (e['rec_yds'] if pos != 'QB' else 0.0)
        rec = e['receptions'] if pos != 'QB' else 0.0
        core = e['pass_yds'] * 0.04 + e['pass_tds'] * 4 - ints + rush_rec_yds * 0.1 + e['any_tds'] * 6
        bonus, yd = 0.0, {}
        for s, thr in BONUS_YDS.items():
            line = st.get(s) or 0.0
            if line > 0 and (s != 'rec_yds' or pos != 'QB'):
                a, b = SPREAD[s]
                sd = max(a + b * line, 5)
                bonus += 3 * (1 - NormalDist(line, sd).cdf(thr))
                yd[s] = [round(line, 2), round(sd, 2)]
        # bonus: the expected DraftKings yardage bonuses inside m_dk; yd: each yardage line and its spread, so a game in
        # progress can re-price the bonus from the yards so far (sweat.py)
        out[k] = dict(m_ud=core + 0.5 * rec - 2 * fum, m_dk=core + rec - fum + bonus, bonus=bonus, yd=yd,
                      stats={s: round(v, 2) for s, v in st.items() if v is not None}, filled=filled,
                      matchup=mu, kickoff=p.get('kickoffTime'))
    return out
