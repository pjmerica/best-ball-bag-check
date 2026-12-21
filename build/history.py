"""Historical comparable seasons for the expected-value simulation.

For 2020-2025: closing best-ball ADP (FantasyPros best-ball consensus, last
snapshot on or before Sep 7, from FF Starters' adp_history) joined to that
season's weekly stats. Each player-season becomes a row of 15 "game slots"
(its first 15 scheduled weeks with the bye removed; a missed game is 0), scored
in DK and UD formats. Writes data/processed/hist_comps.parquet.
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from common import FF_STARTERS, NFLVERSE, PROC, SKILL, dk_points, norm_name, ud_points  # noqa: E402

SEASONS = range(2020, 2026)
N_SLOTS = 15
TEAM_FIX = {'LA': 'LA', 'LAR': 'LA', 'JAC': 'JAX', 'WSH': 'WAS', 'OAK': 'LV', 'SD': 'LAC', 'STL': 'LA'}


def byes_by_season():
    g = pd.read_csv(os.path.join(NFLVERSE, 'games.csv'))
    g = g[g.game_type == 'REG']
    out = {}
    for (season), gg in g.groupby('season'):
        teams = set(gg.home_team) | set(gg.away_team)
        for t in teams:
            played = set(gg[(gg.home_team == t) | (gg.away_team == t)].week)
            byes = [w for w in range(1, int(gg.week.max()) + 1) if w not in played]
            out[(season, t)] = byes[0] if byes else None
    return out


def main():
    a = pd.read_parquet(os.path.join(FF_STARTERS, 'adp', 'adp_history.parquet'))
    a['yr'] = a.scrape_date.dt.year
    a = a[a.scrape_date.dt.strftime('%m-%d') <= '09-07']
    last = a.groupby('yr').scrape_date.transform('max')
    adp = a[(a.scrape_date == last) & a.yr.isin(SEASONS) & a.position.isin(SKILL)].copy()
    adp['key'] = adp.player.map(norm_name)
    adp['team'] = adp.team.replace(TEAM_FIX)

    w = pd.read_parquet(os.path.join(FF_STARTERS, 'weekly_stats.parquet'))
    w = w[w.season.isin(SEASONS) & (w.season_type == 'REG')].copy()
    w['key'] = w.player_display_name.map(norm_name)
    w['dk'] = dk_points(w)
    w['ud'] = ud_points(w)
    byes = byes_by_season()
    g = pd.read_csv(os.path.join(NFLVERSE, 'games.csv'))
    n_weeks = g[g.game_type == 'REG'].groupby('season').week.max().to_dict()

    rows, miss = [], []
    for r in adp.itertuples():
        ws = w[(w.season == r.yr) & (w.key == r.key)]
        if len(ws) and ws.position.isin(SKILL).any():
            ws = ws[ws.position.isin(SKILL)]
        if ws.player_id.nunique() > 1:  # same name, two players: keep the matching position
            ws = ws[ws.position == r.position] if (ws.position == r.position).any() else ws
        team = r.team
        if (r.yr, team) not in byes and len(ws):
            team = ws.sort_values('week').team.iloc[0]
        bye = byes.get((r.yr, team))
        if not len(ws):
            miss.append((r.yr, r.player, r.position, r.adp))
        weeks = [k for k in range(1, n_weeks[r.yr] + 1) if k != bye][:N_SLOTS]
        dk = ws.groupby('week').dk.sum().reindex(weeks).fillna(0).values
        ud = ws.groupby('week').ud.sum().reindex(weeks).fillna(0).values
        rows.append(dict(season=r.yr, player=r.player, key=r.key, pos=r.position, adp=r.adp,
                         team=team, games=int((ws.groupby('week').size().reindex(weeks).fillna(0) > 0).sum()),
                         **{f'dk{i + 1}': dk[i] for i in range(N_SLOTS)},
                         **{f'ud{i + 1}': ud[i] for i in range(N_SLOTS)}))
    out = pd.DataFrame(rows)
    out['dk_tot14'] = out[[f'dk{i}' for i in range(1, 14)]].sum(axis=1)
    out.to_parquet(os.path.join(PROC, 'hist_comps.parquet'), index=False)
    print(len(out), 'player-seasons;', 'no stats for', len(miss))
    m = pd.DataFrame(miss, columns=['yr', 'player', 'pos', 'adp']).sort_values('adp')
    print('no-stat players with ADP <= 150 (check names):')
    print(m[m.adp <= 150].to_string())
    print(out.groupby('pos').size().to_dict())


if __name__ == '__main__':
    main()
