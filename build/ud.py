"""Underdog: score the UD pods from the bbc-extension export and every UD team
in the exposure exports.

Scoring (validated to the cent through week 10 against UD's own totals):
half PPR, no bonuses, -2 per fumble lost. Lineups: standard QB/2RB/3WR/TE/FLEX;
Superflex QB/2RB/2WR/TE/FLEX/SUPERFLEX.

UD exposure teams have no pod data. Their advance chance is ESTIMATED against
stand-in opponents: the DK field teams from the user's own DK pods, re-scored
with UD rules using each team's first 18 (or 20) picks by ADP.
Writes data/processed/ud_*.parquet.
"""
import glob
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from common import POS_CODE, PROC, RAW, SKILL, best_ball, load_weekly_2026, norm_name  # noqa: E402

N_WEEKS = 15


def score_team(keys, pos, pts, fmt):
    n = len(keys)
    S = np.zeros((n, N_WEEKS))
    P = np.array([POS_CODE.get(p, -1) for p in pos])
    for i, k in enumerate(keys):
        if k in pts.index:
            S[i] = pts.loc[k].values
    wk = np.zeros(N_WEEKS)
    used = np.zeros((n, N_WEEKS), dtype=bool)
    for j in range(N_WEEKS):
        wk[j], used[:, j] = best_ball(S[:, j], P, fmt, return_used=True)
    return wk, S, used


def main():
    w = load_weekly_2026()
    pts = w.pivot_table(index='key', columns='week', values='ud', aggfunc='sum').reindex(columns=range(1, N_WEEKS + 1)).fillna(0)
    pos_nfl = w[w.position.isin(SKILL)].groupby('key').position.agg(lambda s: s.mode().iat[0])

    # ------------------------------------------------ UD pods (full boards)
    drafts = {}
    for p in sorted(glob.glob(os.path.join(RAW, 'milly_portfolio*.json'))):
        d = json.load(open(p, encoding='utf-8'))
        for dr in d.get('drafts', []):
            if dr.get('platform') == 'underdog':
                drafts[dr['draft_id']] = (d['exported_at'], dr)
    pod_rows, team_rows, pick_rows = [], [], []
    for i, (did, (exp_at, dr)) in enumerate(sorted(drafts.items(), key=lambda kv: kv[1][1]['draft_date'])):
        u = dr['ud']
        sf = 'Superflex' in (u.get('slate_title') or '')
        fmt = 'ud_sf' if sf else 'ud'
        pod_id = f'U{i + 1:02d}'
        tot = {}
        for b in dr['board']:
            keys = [norm_name(x['name']) for x in b['picks']]
            pos = [x['pos'] for x in b['picks']]
            wk, S, used = score_team(keys, pos, pts, fmt)
            tid = f"{pod_id}-{b['pick_position']:02d}"
            tot[tid] = wk
            team_rows.append(dict(pod_id=pod_id, team_id=tid, is_me=b['is_you'], seat=b['pick_position'],
                                  n_picks=len(keys), **{f'w{k + 1}': wk[k] for k in range(N_WEEKS)}))
            for j, x in enumerate(b['picks']):
                pick_rows.append(dict(pod_id=pod_id, team_id=tid, is_me=b['is_you'], player=x['name'], key=keys[j],
                                      pos=x['pos'], pick=x['pick'], adp=x.get('adp'),
                                      pts_1_14=S[j, :14].sum(), counted_1_14=(S[j, :14] * used[j, :14]).sum(),
                                      w15=S[j, 14]))
        me = [b for b in dr['board'] if b['is_you']][0]
        my_wk = tot[f"{pod_id}-{me['pick_position']:02d}"]
        pod_rows.append(dict(pod_id=pod_id, contest=dr['contest'], slate=u.get('slate_title'), draft_date=dr['draft_date'][:10],
                             fmt='Superflex' if sf else 'Standard', my_seat=dr['pick_position'], my_n_picks=dr['n_picks'],
                             ud_points_at_export=float(u['points']), ud_place_at_export=u['place'], export_date=exp_at[:10],
                             my_pts_thru_w10=round(my_wk[:10].sum(), 2),
                             scoring_check=abs(my_wk[:10].sum() - float(u['points'])) < 0.05))
    pods = pd.DataFrame(pod_rows)
    teams = pd.DataFrame(team_rows)
    teams['total'] = teams[[f'w{k}' for k in range(1, 15)]].sum(axis=1)
    teams['rank'] = teams.groupby('pod_id').total.rank(ascending=False, method='min').astype(int)
    teams['advanced'] = teams['rank'] <= 2
    for k in range(1, 15):
        teams[f'rank_w{k}'] = teams.groupby('pod_id')[[f'w{j}' for j in range(1, k + 1)]].transform('sum').sum(axis=1)
    for k in range(1, 15):
        teams[f'rank_w{k}'] = teams.groupby('pod_id')[f'rank_w{k}'].rank(ascending=False, method='min').astype(int)
    print(pods[['contest', 'fmt', 'ud_points_at_export', 'my_pts_thru_w10', 'scoring_check']].to_string())
    pods.to_parquet(os.path.join(PROC, 'ud_pods.parquet'), index=False)
    teams.to_parquet(os.path.join(PROC, 'ud_pod_teams.parquet'), index=False)
    pd.DataFrame(pick_rows).to_parquet(os.path.join(PROC, 'ud_pod_picks.parquet'), index=False)

    # ------------------------------------------------ UD exposure teams
    frames = []
    for p in sorted(glob.glob(os.path.join(RAW, 'ud_exposure', '*.csv'))):
        e = pd.read_csv(p)
        e['slate'] = 'Pre-NFL-draft slate' if 'predraft' in p else '2026 Season slate'
        frames.append(e)
    e = pd.concat(frames).drop_duplicates(['Draft Entry', 'Pick Number'])
    e['player'] = e['First Name'].fillna('') + ' ' + e['Last Name'].fillna('')
    e['key'] = e.player.map(norm_name)
    e = e.sort_values(['Draft Entry', 'Pick Number'])
    rows, prow = [], []
    for entry, g in e.groupby('Draft Entry', sort=False):
        keys = g.key.tolist()
        pos = g.Position.tolist()
        wk, S, used = score_team(keys, pos, pts, 'ud')
        rows.append(dict(entry=entry, tournament=g['Tournament Title'].iloc[0], fee=g['Tournament Entry Fee'].iloc[0],
                         slate=g.slate.iloc[0], draft_date=str(g['Picked At'].min())[:10], n_picks=len(g),
                         seat=int(g['Pick Number'].min()), **{f'w{k + 1}': wk[k] for k in range(N_WEEKS)}))
        for j, r in enumerate(g.itertuples()):
            prow.append(dict(entry=entry, player=r.player, key=r.key, pos=r.Position, team=r.Team, pick=r._2,
                             pts_1_14=S[j, :14].sum(), counted_1_14=(S[j, :14] * used[j, :14]).sum(), w15=S[j, 14]))
    ut = pd.DataFrame(rows)
    ut['total'] = ut[[f'w{k}' for k in range(1, 15)]].sum(axis=1)

    # stand-in opponents: DK field teams re-scored with UD rules
    ros = pd.read_parquet(os.path.join(PROC, 'dk_layout.parquet'))
    dkt = pd.read_parquet(os.path.join(PROC, 'dk_teams.parquet'))
    field = ros[(~ros.is_me) & (ros.slot_order >= 0) & ros.pos.isin(list(POS_CODE))].copy()
    ref = {}
    for n_picks in sorted(ut.n_picks.unique()):
        f = field[field.adp_rank_in_team <= n_picks]
        T = f.team_id.nunique()
        tix = {t: i for i, t in enumerate(sorted(f.team_id.unique()))}
        f = f.assign(t=f.team_id.map(tix), n=f.groupby('team_id').cumcount())
        S = np.zeros((T, n_picks, N_WEEKS))
        P = -np.ones((T, n_picks), dtype=int)
        have = f.key.isin(pts.index)
        S[f.t[have].values, f.n[have].values] = pts.loc[f.key[have]].values
        P[f.t.values, f.n.values] = f.pos.map(POS_CODE).values
        tot = sum(best_ball(S[:, :, k], P, 'ud') for k in range(14))
        ref[n_picks] = np.sort(tot)
    # check the stand-in against the real UD standard pods' opponents
    real_opp = teams[(~teams.is_me) & teams.pod_id.isin(pods[pods.fmt == 'Standard'].pod_id)]
    print('stand-in opponents (18 picks) mean/sd', ref[18].mean().round(1), ref[18].std().round(1),
          '| real UD standard-pod opponents', real_opp.total.mean().round(1), real_opp.total.std().round(1), len(real_opp))

    def p_adv(x, n_picks):
        r = ref[n_picks]
        F = np.searchsorted(r, x, side='left') / len(r)
        return F ** 11 + 11 * (1 - F) * F ** 10, F

    pa, F = zip(*[p_adv(x, n) for x, n in zip(ut.total, ut.n_picks)])
    ut['p_adv_est'] = pa
    ut['field_pctile'] = F
    ut.to_parquet(os.path.join(PROC, 'ud_teams.parquet'), index=False)
    pd.DataFrame(prow).to_parquet(os.path.join(PROC, 'ud_picks.parquet'), index=False)
    np.save(os.path.join(PROC, 'ud_ref_18.npy'), ref.get(18, np.array([])))
    print(len(ut), 'UD teams;', 'estimated advances', ut.p_adv_est.sum().round(1), f'({ut.p_adv_est.mean():.1%})')
    print(ut.groupby('slate').agg(n=('entry', 'size'), est=('p_adv_est', 'mean'), pts=('total', 'mean')))


if __name__ == '__main__':
    main()
