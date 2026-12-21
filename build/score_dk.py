"""Score every DK team with real 2026 stats (weeks 1-15) and settle Round 1.

Round 1 = weeks 1-14, top 2 of each 12-team pod advance (DraftKings regular
season rules; ties broken by points, then randomly - none occur here).
Writes:
  dk_team_weeks.npy      [teams, 15] actual best-ball points by week
  dk_row_weeks.npy       [rows, 15]  each roster row's actual points by week
  dk_row_used.npy        [rows, 15]  did the row count in its team's lineup
  dk_teams.parquet       one row per team: totals, rank, advanced, margin, ...
  dk_layout.parquet      roster rows in team/slot order (index into the arrays)
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from common import POS_CODE, PROC, best_ball, load_weekly_2026  # noqa: E402

N_WEEKS = 15
ADVANCE_N = 2


def layout():
    ros = pd.read_parquet(os.path.join(PROC, 'dk_rosters_enriched.parquet'))
    ros = ros.sort_values(['team_id', 'slot_order']).reset_index(drop=True)
    tids = sorted(ros.team_id.unique())
    tix = {t: i for i, t in enumerate(tids)}
    ros['t'] = ros.team_id.map(tix)
    ros['n'] = ros.groupby('team_id').cumcount()
    return ros, tids


def week_rank(tot, pod_of_team):
    """Rank (1 = best) of each team within its pod for a [teams] score vector."""
    df = pd.DataFrame({'pod': pod_of_team, 's': tot})
    return df.groupby('pod').s.rank(ascending=False, method='min').values


def main():
    ros, tids = layout()
    T = len(tids)
    w = load_weekly_2026()
    pts = w.pivot_table(index='key', columns='week', values='dk', aggfunc='sum').reindex(columns=range(1, N_WEEKS + 1)).fillna(0)
    played = w.pivot_table(index='key', columns='week', values='dk', aggfunc='size').reindex(columns=range(1, N_WEEKS + 1)).fillna(0) > 0
    real = ros.slot_order >= 0
    row_pts = np.zeros((len(ros), N_WEEKS))
    have = real & ros.key.isin(pts.index)
    row_pts[have.values] = pts.loc[ros.key[have]].values
    row_played = np.zeros((len(ros), N_WEEKS), dtype=bool)
    row_played[have.values] = played.loc[ros.key[have]].values

    S = np.zeros((T, 20, N_WEEKS))
    P = -np.ones((T, 20), dtype=int)
    rr = ros[real]
    S[rr.t.values, rr.n.values] = row_pts[real.values]
    P[rr.t.values, rr.n.values] = rr.pos.map(POS_CODE).fillna(-1).astype(int).values
    team_weeks = np.zeros((T, N_WEEKS))
    used = np.zeros((T, 20, N_WEEKS), dtype=bool)
    for k in range(N_WEEKS):
        team_weeks[:, k], used[:, :, k] = best_ball(S[:, :, k], P, 'dk', return_used=True)
    row_used = np.zeros((len(ros), N_WEEKS), dtype=bool)
    row_used[real.values] = used[rr.t.values, rr.n.values]

    meta = ros.groupby('t').agg(team_id=('team_id', 'first'), pod_id=('pod_id', 'first'),
                                is_me=('is_me', 'first'), week1_board=('board_points', 'first')).sort_index()
    teams = meta.reset_index(drop=True)
    pod = teams.pod_id.values
    cum = team_weeks[:, :14].cumsum(axis=1)
    for k in range(14):
        teams[f'rank_w{k + 1}'] = week_rank(cum[:, k], pod)
    teams['total'] = cum[:, 13]
    teams['rank'] = teams['rank_w14'].astype(int)
    teams['advanced'] = teams['rank'] <= ADVANCE_N
    # margin to the cut line: advancers vs 3rd place, others vs 2nd place
    g = teams.groupby('pod_id').total
    second = g.transform(lambda s: s.nlargest(ADVANCE_N).iloc[-1])
    third = g.transform(lambda s: s.nlargest(ADVANCE_N + 1).iloc[-1])
    teams['cut_line'] = np.where(teams.advanced, third, second)
    teams['margin'] = teams.total - teams.cut_line
    teams['pod_best'] = g.transform('max')
    teams['w15'] = team_weeks[:, 14]
    # weeks spent inside the top 2 during the season
    teams['weeks_in_top2'] = sum((teams[f'rank_w{k + 1}'] <= 2).astype(int) for k in range(14))
    teams['week1_check'] = np.abs(team_weeks[:, 0] - teams.week1_board.fillna(-1)) < 0.01
    print('week 1 matches DK to the cent for', teams.week1_check.mean().round(4), 'of teams')
    me = teams[teams.is_me]
    print('my teams', len(me), 'advanced', int(me.advanced.sum()), f'({me.advanced.mean():.1%})',
          '| field', f'{teams[~teams.is_me].advanced.mean():.1%}')

    np.save(os.path.join(PROC, 'dk_team_weeks.npy'), team_weeks)
    np.save(os.path.join(PROC, 'dk_row_weeks.npy'), row_pts)
    np.save(os.path.join(PROC, 'dk_row_used.npy'), row_used)
    np.save(os.path.join(PROC, 'dk_row_played.npy'), row_played)
    teams.to_parquet(os.path.join(PROC, 'dk_teams.parquet'), index=False)
    ros.to_parquet(os.path.join(PROC, 'dk_layout.parquet'), index=False)


if __name__ == '__main__':
    main()
