"""Shared helpers: paths, name matching, DK / UD scoring, best-ball lineups."""
import os
import re
import unicodedata

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, 'data', 'raw')
NFLVERSE = os.path.join(ROOT, 'data', 'nflverse')
PROC = os.path.join(ROOT, 'data', 'processed')
DOCS = os.path.join(ROOT, 'docs')
FF_STARTERS = os.path.join(os.path.dirname(ROOT), 'FF Starters', 'data')
DOWNLOADS = os.path.join(os.path.expanduser('~'), 'Downloads')

SEASON = 2026
REG_WEEKS = list(range(1, 15))      # Round 1: weeks 1-14
PLAYOFF_WEEK = 15
SKILL = ('QB', 'RB', 'WR', 'TE')

_SUFFIX = re.compile(r'\b(jr|sr|ii|iii|iv|v)\b')

# Names that differ between DraftKings / Underdog / ADP sources and nflverse.
ALIASES = {
    'marquise brown': 'hollywood brown',
    'chigoziem okonkwo': 'chig okonkwo',
    'gabriel davis': 'gabe davis',
    'joshua palmer': 'josh palmer',
    'cameron ward': 'cam ward',
    'nathaniel dell': 'tank dell',
    'kenneth gainwell': 'kenny gainwell',
    'demario douglas': 'pop douglas',
    'joseph fortson': 'jo fortson',
    'mitchell trubisky': 'mitch trubisky',
    'william fuller': 'will fuller',
    'scott miller': 'scotty miller',
    'bam knight': 'zonovan knight',
    'nick singleton': 'nicholas singleton',
    'ken walker': 'kenneth walker',
    'robby anderson': 'robbie chosen',
    'robbie anderson': 'robbie chosen',
}


def norm_name(name):
    if name is None or (isinstance(name, float) and np.isnan(name)):
        return ''
    s = unicodedata.normalize('NFKD', str(name)).encode('ascii', 'ignore').decode()
    s = s.lower().replace('.', '').replace("'", '').replace('`', '')
    s = s.replace('-', ' ')
    s = _SUFFIX.sub('', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return ALIASES.get(s, s)


# ---------------------------------------------------------------- scoring
def _col(df, c):
    return df[c].fillna(0) if c in df.columns else 0


def fumbles_lost(df):
    """Every fumble lost. nflverse splits rushing / receiving / sack fumbles; a fumble lost on a return
    or a lateral is only in fumbles_lost_total (Rachaad White week 9, Jalen Coker week 8 of 2026), and
    both sites charge it (Underdog's own totals differ by exactly -2 there)."""
    parts = _col(df, 'rushing_fumbles_lost') + _col(df, 'receiving_fumbles_lost') + _col(df, 'sack_fumbles_lost')
    tot = _col(df, 'fumbles_lost_total')
    return np.maximum(parts, tot) if isinstance(tot, pd.Series) else parts


def dk_points(df):
    """DraftKings NFL Best Ball (DFS classic offense): full PPR with 300/100/100 bonuses."""
    py = _col(df, 'passing_yards'); ry = _col(df, 'rushing_yards'); rcy = _col(df, 'receiving_yards')
    pts = (py * 0.04 + _col(df, 'passing_tds') * 4 - _col(df, 'passing_interceptions')
           + (py >= 300) * 3
           + ry * 0.1 + _col(df, 'rushing_tds') * 6 + (ry >= 100) * 3
           + _col(df, 'receptions') * 1 + rcy * 0.1 + _col(df, 'receiving_tds') * 6 + (rcy >= 100) * 3
           + (_col(df, 'passing_2pt_conversions') + _col(df, 'rushing_2pt_conversions')
              + _col(df, 'receiving_2pt_conversions')) * 2
           - fumbles_lost(df) * 1
           + (_col(df, 'special_teams_tds') + _col(df, 'fumble_recovery_tds')) * 6)
    return pts.astype(float)


def ud_points(df):
    """Underdog best ball: half PPR, no bonuses, -2 per fumble lost."""
    pts = (_col(df, 'passing_yards') * 0.04 + _col(df, 'passing_tds') * 4 - _col(df, 'passing_interceptions')
           + _col(df, 'rushing_yards') * 0.1 + _col(df, 'rushing_tds') * 6
           + _col(df, 'receptions') * 0.5 + _col(df, 'receiving_yards') * 0.1 + _col(df, 'receiving_tds') * 6
           + (_col(df, 'passing_2pt_conversions') + _col(df, 'rushing_2pt_conversions')
              + _col(df, 'receiving_2pt_conversions')) * 2
           - fumbles_lost(df) * 2
           + (_col(df, 'special_teams_tds') + _col(df, 'fumble_recovery_tds')) * 6)
    return pts.astype(float)


# ------------------------------------------------------------- lineups
# slot counts: dedicated slots, then FLEX (RB/WR/TE), then SUPERFLEX (any)
LINEUPS = {
    'dk': {'QB': 1, 'RB': 2, 'WR': 3, 'TE': 1, 'FLEX': 1, 'SFLEX': 0},
    'ud': {'QB': 1, 'RB': 2, 'WR': 3, 'TE': 1, 'FLEX': 1, 'SFLEX': 0},
    'ud_sf': {'QB': 1, 'RB': 2, 'WR': 2, 'TE': 1, 'FLEX': 1, 'SFLEX': 1},
}
POS_CODE = {'QB': 0, 'RB': 1, 'WR': 2, 'TE': 3}


def best_ball(scores, pos, fmt='dk', return_used=False):
    """Best-ball score for many teams at once.

    scores: float array [..., n_slots] (players' points; NaN/absent = 0)
    pos:    int array [n_slots] or [..., n_slots] of POS_CODE (-1 = empty slot)
    Returns the team score [...] and, optionally, a bool mask [..., n_slots] of
    players who counted.
    """
    L = LINEUPS[fmt]
    s = np.nan_to_num(np.asarray(scores, dtype=float), nan=0.0)
    pos = np.broadcast_to(pos, s.shape)
    total = np.zeros(s.shape[:-1])
    used = np.zeros(s.shape, dtype=bool)
    NEG = -1e9
    for p, code in POS_CODE.items():
        k = L[p]
        if k == 0:
            continue
        cand = np.where((pos == code) & ~used, s, NEG)
        for _ in range(k):
            idx = cand.argmax(axis=-1)
            val = np.take_along_axis(cand, idx[..., None], -1)[..., 0]
            ok = val > NEG / 2
            total += np.where(ok, val, 0)
            np.put_along_axis(used, idx[..., None], (np.take_along_axis(used, idx[..., None], -1) | ok[..., None]), -1)
            cand = np.where(used, NEG, cand)
    for slot, allowed in (('FLEX', (1, 2, 3)), ('SFLEX', (0, 1, 2, 3))):
        for _ in range(L[slot]):
            cand = np.where(np.isin(pos, allowed) & ~used, s, NEG)
            idx = cand.argmax(axis=-1)
            val = np.take_along_axis(cand, idx[..., None], -1)[..., 0]
            ok = val > NEG / 2
            total += np.where(ok, val, 0)
            np.put_along_axis(used, idx[..., None], (np.take_along_axis(used, idx[..., None], -1) | ok[..., None]), -1)
    return (total, used) if return_used else total


def ud_variant(*titles):
    """Underdog scoring column for a tournament: full PPR, TE premium or the usual half PPR."""
    t = ' '.join(x or '' for x in titles)
    return 'ud_tep' if 'TEP' in t else ('ud_ppr' if 'PPR' in t else 'ud')


def load_weekly_2026():
    return load_weekly(SEASON)


def load_weekly(season):
    """One season's nflverse weekly stats (regular season), keyed by normalized name, with each site's points."""
    w = pd.read_csv(os.path.join(NFLVERSE, f'stats_player_week_{season}.csv'), low_memory=False)
    w = w[w.season_type == 'REG'].copy()
    w['key'] = w.player_display_name.map(norm_name)
    # Keep every position (Travis Hunter is listed at CB), but when a name is
    # shared by an offensive and a defensive player keep only the offensive one.
    off = w.position.isin(SKILL + ('FB',))
    off_keys = set(w.loc[off, 'key'])
    w = w[off | ~w.key.isin(off_keys)].copy()
    w['dk'] = dk_points(w)
    w['ud'] = ud_points(w)
    w['ud_ppr'] = w['ud'] + 0.5 * w['receptions'].fillna(0)     # Underdog's PPR tournaments (The PPR Frenchie)
    w['ud_tep'] = w['ud'] + 0.5 * w['receptions'].fillna(0) * (w.position == 'TE')   # TE premium (The TEP Frenchie)
    return w


def bye_weeks():
    g = pd.read_csv(os.path.join(NFLVERSE, 'games.csv'))
    g = g[(g.season == SEASON) & (g.game_type == 'REG')]
    teams = sorted(set(g.home_team) | set(g.away_team))
    out = {}
    for t in teams:
        played = set(g[(g.home_team == t) | (g.away_team == t)].week)
        byes = [w for w in range(1, 19) if w not in played]
        out[t] = byes[0] if byes else None
    return out
