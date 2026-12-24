"""Shared helpers: paths, name matching, DK / UD scoring, best-ball lineups."""
import json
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
# the FF Starters project beside this repo (FF_STARTERS overrides it, e.g. from a git worktree)
FF_STARTERS = os.environ.get('FF_STARTERS') or os.path.join(os.path.dirname(ROOT), 'FF Starters', 'data')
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


def json_safe(o):
    """Recursively turn NaN / inf / numpy scalars into JSON-safe values (NaN and inf become null)."""
    if isinstance(o, dict):
        return {k: json_safe(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [json_safe(v) for v in o]
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, (float, np.floating)):
        return float(o) if np.isfinite(o) else None
    if isinstance(o, np.bool_):
        return bool(o)
    return o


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


# this season's games with only what the bye weeks need: rewritten only when the schedule changes (run_all.py), so
# a step that needs only the byes (sim.py) isn't re-run for every score, betting line or weather report in games.csv
SCHEDULE = os.path.join(NFLVERSE, f'schedule_{SEASON}.csv')
SCHEDULE_COLS = ['season', 'game_type', 'week', 'away_team', 'home_team']


def write_schedule():
    """data/nflverse/schedule_{SEASON}.csv from games.csv; True if it changed"""
    g = pd.read_csv(os.path.join(NFLVERSE, 'games.csv'), usecols=SCHEDULE_COLS)
    txt = g[g.season == SEASON][SCHEDULE_COLS].to_csv(index=False, lineterminator='\n')
    if os.path.exists(SCHEDULE) and open(SCHEDULE, encoding='utf-8').read() == txt:
        return False
    with open(SCHEDULE, 'w', encoding='utf-8', newline='') as f:
        f.write(txt)
    return True


def bye_weeks():
    g = pd.read_csv(SCHEDULE if os.path.exists(SCHEDULE) else os.path.join(NFLVERSE, 'games.csv'))
    g = g[(g.season == SEASON) & (g.game_type == 'REG')]
    teams = sorted(set(g.home_team) | set(g.away_team))
    out = {}
    for t in teams:
        played = set(g[(g.home_team == t) | (g.away_team == t)].week)
        byes = [w for w in range(1, 19) if w not in played]
        out[t] = byes[0] if byes else None
    return out


ROUND_WEEK = {2: 15, 3: 16, 4: 17}     # DraftKings' playoff rounds: round 2 = week 15, round 3 = week 16, the final = week 17


def week_complete(week, season=SEASON):
    """every game of the week has a final score (games.csv) and its player stats (the season's nflverse stats file)"""
    g = pd.read_csv(os.path.join(NFLVERSE, 'games.csv'), usecols=['season', 'week', 'game_type', 'game_id', 'home_score'])
    g = g[(g.season == season) & (g.week == week) & (g.game_type == 'REG')]
    if g.empty or g.home_score.isna().any():
        return False
    f = os.path.join(NFLVERSE, f'stats_player_week_{season}.csv')
    if not os.path.exists(f):
        return False
    w = pd.read_csv(f, usecols=['week', 'game_id'], low_memory=False)
    return set(g.game_id) <= set(w.game_id[w.week == week])


def dk_week_points(team_ids, week, w=None):
    """{team_id: DraftKings best-ball points in that week} for lineups in dk_layout, from the week's nflverse stats
    (whatever games have stats so far: check week_complete before treating them as final)"""
    w = load_weekly_2026() if w is None else w
    pts = w[w.week == week].groupby('key').dk.sum()
    lay = pd.read_parquet(os.path.join(PROC, 'dk_layout.parquet'))
    L = lay[lay.team_id.isin(set(team_ids)) & (lay.slot_order >= 0)]
    out = {}
    for tid, t in L.groupby('team_id'):
        s = np.array([pts.get(k, 0.0) for k in t.key])
        p = np.array([POS_CODE.get(x, -1) for x in t.pos])
        out[tid] = float(best_ball(s, p, 'dk'))
    return out


def dk_round(rnd):
    """the entry history's rows of a DraftKings playoff round with their lineups (dk_history.py), or None if the
    history on file has none yet (private: entry and contest keys)"""
    f = os.path.join(PROC, f'dk_round{rnd}.parquet')
    return pd.read_parquet(f) if os.path.exists(f) else None


def dk_alive(week):
    """The owner's DraftKings lineups playing `week`: [{code, contest, prev_place, prev_size, prev_pts}].
    Week 16: the week-15 group winners (week15.json). Week 17: the round-3 rows that won a ticket (dk_round3.parquet).
    None while it is not known yet (no settled round-3 rows in the history on file)."""
    W = json.load(open(os.path.join(DOCS, 'data', 'week15.json'), encoding='utf-8'))
    name = {t['team']: t['contest'] for t in W['dk']['teams']}
    if week == 16:
        return [dict(code=t['team'], contest=t['contest'], prev_place=t['place'], prev_size=t['size'], prev_pts=t['pts'])
                for t in W['dk']['teams'] if t.get('adv')]
    if week == 17:
        r3 = dk_round(3)
        if r3 is None or not r3.settled.all():
            return None
        if (r3.advanced & r3.team_id.isna()).any():
            print('  a round-3 ticket is on a row not linked to a lineup yet (see dk_history.py): left out of week 17')
        won = r3[r3.advanced & r3.team_id.notna()]
        return [dict(code=x.team_id, contest=name.get(x.team_id, x.tournament), prev_place=int(x.place),
                     prev_size=int(x.group_size), prev_pts=round(float(x.points), 2)) for x in won.itertuples()]
    return []


def week_over_at(week, season=SEASON):
    """when the week's last game ended (UTC: last kickoff + 4.5 hours), or None while a game has no final score"""
    g = pd.read_csv(os.path.join(NFLVERSE, 'games.csv'), usecols=['season', 'week', 'game_type', 'gameday', 'gametime', 'away_score'])
    g = g[(g.season == season) & (g.week == week) & (g.game_type == 'REG')]
    if g.empty or g.away_score.isna().any():
        return None
    kick = pd.to_datetime(g.gameday + ' ' + g.gametime).max().tz_localize('America/New_York')
    return (kick + pd.Timedelta(hours=4.5)).tz_convert('UTC')
