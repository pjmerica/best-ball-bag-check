"""Expected advance rate (xAdv) and expected points for every DK team.

Each drafted player's season is drawn from real past seasons (2020-2025) of
players at the same position with the nearest draft-day ADP (K comps, ADP on a
log scale). The draw keeps the comp's week-by-week scoring - injuries, missed
games and spike weeks included - shifted around the 2026 player's real bye.
All 12 teams in a pod are re-scored with the real DK best-ball lineup and
ranked; top 2 advance. Repeated N_SIMS times.

A player's percentile is shared across every pod in a simulated season (the same
real player booms or busts everywhere), and teammates are mildly correlated
(Gaussian copula, RHO_TEAM), so portfolio-wide totals have realistic spread.

xAdv therefore prices only what the market knew on draft day: ADP value,
positional build, byes. It knows nothing about the 2026 season.
"""
import os
import sys
import time

import numpy as np
import pandas as pd
from scipy.special import ndtr

sys.path.insert(0, os.path.dirname(__file__))
from common import POS_CODE, PROC, best_ball, bye_weeks  # noqa: E402

N_SIMS = int(os.environ.get('N_SIMS', 2000))
BATCH = 10
K = 40
RHO_TEAM = 0.15
N_WEEKS = 15
SEED = 2026


def comp_tables(hist, fmt='dk'):
    """comp_week[c, b, k]: comp c's points in 2026 week k+1 when the 2026 bye is week b (0 = none)."""
    slots = hist[[f'{fmt}{i}' for i in range(1, 16)]].values  # 15 game slots
    C = len(hist)
    cw = np.zeros((C, N_WEEKS + 1, N_WEEKS), dtype=np.float32)
    for b in range(N_WEEKS + 1):
        for k in range(1, N_WEEKS + 1):
            if b and k == b:
                continue
            s = k - 1 if (not b or k < b) else k - 2
            cw[:, b, k - 1] = slots[:, s]
    return cw


def nearest_comps(rows, hist, fmt='dk'):
    """[rows, K] comp indices (nearest log-ADP, same position), sorted by comp season total."""
    tot = hist[[f'{fmt}{i}' for i in range(1, 14)]].sum(axis=1).values
    out = np.zeros((len(rows), K), dtype=np.int32)
    la = np.log(rows.adp.clip(lower=1).values)
    for pos in ('QB', 'RB', 'WR', 'TE'):
        ci = np.where(hist.pos.values == pos)[0]
        cl = np.log(hist.adp.values[ci])
        ri = np.where(rows.pos.values == pos)[0]
        if not len(ri):
            continue
        uniq, inv = np.unique(la[ri], return_inverse=True)
        d = np.abs(uniq[:, None] - cl[None, :])
        near = np.argsort(d, axis=1)[:, :K]
        comps = ci[near]
        order = np.argsort(tot[comps], axis=1)
        comps = np.take_along_axis(comps, order, axis=1)
        out[ri] = comps[inv]
    return out


def main():
    t0 = time.time()
    ros = pd.read_parquet(os.path.join(PROC, 'dk_layout.parquet'))
    teams = pd.read_parquet(os.path.join(PROC, 'dk_teams.parquet'))
    hist = pd.read_parquet(os.path.join(PROC, 'hist_comps.parquet')).reset_index(drop=True)
    T = len(teams)
    real = (ros.slot_order >= 0) & ros.pos.isin(list(POS_CODE))
    rr = ros[real].reset_index()
    byes = bye_weeks()
    rr['bye'] = rr.team.map(byes).fillna(0).astype(int)
    rr.loc[rr.bye > N_WEEKS, 'bye'] = 0

    cw = comp_tables(hist, 'dk')
    comps = nearest_comps(rr, hist, 'dk')
    # expected weekly points per roster row (mean over its comps)
    exp_week = cw[comps, rr.bye.values[:, None], :].mean(axis=1)  # [rows, 15]
    exp_full = np.zeros((len(ros), N_WEEKS), dtype=np.float32)
    exp_full[rr['index'].values] = exp_week
    np.save(os.path.join(PROC, 'dk_row_exp_weeks.npy'), exp_full)

    keys = np.asarray(rr.key, dtype=object)
    ukeys, kinv = np.unique(keys, return_inverse=True)
    key_team = pd.Series(rr.team.values, index=keys).groupby(level=0).first().reindex(ukeys).fillna('FA').values
    uteams, tinv = np.unique(key_team, return_inverse=True)

    P = -np.ones((T, 20), dtype=np.int8)
    P[rr.t.values, rr.n.values] = rr.pos.map(POS_CODE).values
    pod_codes, pod_idx = np.unique(np.asarray(teams.pod_id, dtype=object), return_inverse=True)
    n_pods = len(pod_codes)
    # teams are sorted by team_id, so pods are contiguous blocks of 12
    assert (np.asarray(teams.pod_id, dtype=object).reshape(n_pods, 12) == pod_codes[:, None]).all()

    rng = np.random.default_rng(SEED)
    adv = np.zeros(T)
    s1 = np.zeros(T)
    s2 = np.zeros(T)
    below = np.zeros(T)
    w15 = np.zeros(T)
    actual = teams.total.values
    my = teams.is_me.values
    my_adv_dist = []
    rank_hist = np.zeros((T, 12))
    for b0 in range(0, N_SIMS, BATCH):
        B = min(BATCH, N_SIMS - b0)
        z = (np.sqrt(RHO_TEAM) * rng.standard_normal((B, len(uteams)))[:, tinv]
             + np.sqrt(1 - RHO_TEAM) * rng.standard_normal((B, len(ukeys))))
        u = ndtr(z)  # [B, players]
        ki = np.minimum((u[:, kinv] * K).astype(np.int32), K - 1)  # [B, rows]
        c = comps[np.arange(len(rr))[None, :], ki]  # [B, rows]
        wk = cw[c, rr.bye.values[None, :], :]  # [B, rows, 15]
        S = np.zeros((B, T, 20, N_WEEKS), dtype=np.float32)
        S[:, rr.t.values, rr.n.values, :] = wk
        S = np.moveaxis(S, 3, 2)  # [B, T, 15, 20]
        tw = best_ball(S, P[None, :, None, :], 'dk')  # [B, T, 15]
        tot = tw[:, :, :14].sum(axis=2)
        # rank within pods
        tp = tot.reshape(B, n_pods, 12)
        order = np.argsort(-tp, axis=2)
        rank = np.empty_like(order)
        np.put_along_axis(rank, order, np.arange(12)[None, None, :], axis=2)
        rank = rank.reshape(B, T)
        a = rank < 2
        adv += a.sum(0)
        s1 += tot.sum(0)
        s2 += (tot ** 2).sum(0)
        below += (tot < actual[None, :]).sum(0)
        w15 += tw[:, :, 14].sum(0)
        for r in range(12):
            rank_hist[:, r] += (rank == r).sum(0)
        my_adv_dist.extend(a[:, my].sum(1).tolist())
        if b0 % 200 == 0:
            print(f'  sims {b0 + B}/{N_SIMS}  {time.time() - t0:.0f}s')
    teams_out = teams[['team_id', 'pod_id', 'is_me']].copy()
    teams_out['xadv'] = adv / N_SIMS
    teams_out['exp_total'] = s1 / N_SIMS
    teams_out['sd_total'] = np.sqrt(np.maximum(s2 / N_SIMS - (s1 / N_SIMS) ** 2, 0))
    teams_out['actual_pctile'] = below / N_SIMS
    teams_out['exp_w15'] = w15 / N_SIMS
    for r in range(12):
        teams_out[f'p_rank{r + 1}'] = rank_hist[:, r] / N_SIMS
    teams_out.to_parquet(os.path.join(PROC, 'dk_sim_teams.parquet'), index=False)
    np.save(os.path.join(PROC, 'dk_sim_my_adv_dist.npy'), np.array(my_adv_dist))
    me = teams_out[teams_out.is_me]
    print(f'done {N_SIMS} sims in {time.time() - t0:.0f}s')
    print(f'xAdv mine {me.xadv.mean():.3%}  field {teams_out[~teams_out.is_me].xadv.mean():.3%}  all {teams_out.xadv.mean():.3%}')
    d = np.array(my_adv_dist)
    print('my advances per sim: mean', d.mean(), 'p5', np.percentile(d, 5), 'p95', np.percentile(d, 95),
          '| actual', int(teams[teams.is_me].advanced.sum()), 'pctile', (d < teams[teams.is_me].advanced.sum()).mean())


if __name__ == '__main__':
    main()
