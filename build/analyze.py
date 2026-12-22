"""Turn the scored pods, the simulation and the UD data into docs/data/site.json.

Nothing here leaves the user's machine except the published page data, which
holds no DraftKings / Underdog usernames, entry ids or contest keys.
"""
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from common import DOCS, POS_CODE, PROC, ROOT, best_ball, bye_weeks, load_weekly_2026  # noqa: E402

N_WEEKS = 15
MNF_TEAMS_PENDING = None  # filled from the schedule: teams whose week-15 game has no score yet


def r(x, n=1):
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return None
    return round(float(x), n)


def clean(o):
    """Recursively turn NaN / inf / numpy scalars into JSON-safe values."""
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (float, np.floating)):
        return float(o) if np.isfinite(o) else None
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def contest_family(c):
    c = str(c)
    for key, fam in (('Millionaire', 'Millionaire'), ('Training Camp', 'Training Camp'), ('Play-Action', 'Play-Action'),
                     ('Play Action', 'Play-Action'), ('Minicamp', 'Minicamp'), ('King of the Desert', 'King of the Desert qualifiers'),
                     ('Pocket Cup', 'Pocket Cup qualifiers'), ('Chain-Mover', 'Chain-Mover'), ('Tuddy', 'Tuddy')):
        if key in c:
            return fam
    if 'Weekly Contest' in c:
        return 'Unidentified (drafted after the Sep 3 export)'
    return 'Other single contests'


def build_label(rb6):
    return {0: 'Zero RB', 1: 'Hero RB'}.get(rb6, '2 RB' if rb6 == 2 else 'Robust RB (3+)')


def main():
    ros = pd.read_parquet(os.path.join(PROC, 'dk_layout.parquet'))
    teams = pd.read_parquet(os.path.join(PROC, 'dk_teams.parquet'))
    sim = pd.read_parquet(os.path.join(PROC, 'dk_sim_teams.parquet'))
    pods = pd.read_parquet(os.path.join(PROC, 'dk_pods_enriched.parquet'))
    row_w = np.load(os.path.join(PROC, 'dk_row_weeks.npy'))
    row_used = np.load(os.path.join(PROC, 'dk_row_used.npy'))
    row_exp = np.load(os.path.join(PROC, 'dk_row_exp_weeks.npy'))
    team_w = np.load(os.path.join(PROC, 'dk_team_weeks.npy'))
    my_adv_dist = np.load(os.path.join(PROC, 'dk_sim_my_adv_dist.npy'))
    T = len(teams)
    teams = teams.merge(sim.drop(columns=['pod_id', 'is_me']), on='team_id')
    teams = teams.merge(pods[['pod_id', 'contest', 'contest_short', 'entry_fee', 'draft_seat', 'draft_date', 'early_bird']],
                        on='pod_id', how='left')
    teams['family'] = teams.contest.map(contest_family)
    teams['over'] = teams.total - teams.exp_total
    teams['month'] = teams.draft_date.str[:7]
    teams['no_draft'] = teams.team_id.map(ros[ros.slot_order >= 0].groupby('team_id').size()).fillna(0).values < 20
    real = (ros.slot_order >= 0).values

    # ------------------------------------------------ builds & stacks (ADP order proxy for draft order)
    rr = ros[real].copy()
    rr['row'] = np.where(real)[0]
    first6 = rr[rr.adp_rank_in_team <= 6]
    rb6 = first6[first6.pos == 'RB'].groupby('team_id').size()
    qb_first = rr[rr.pos == 'QB'].groupby('team_id').adp.min()
    te_first = rr[rr.pos == 'TE'].groupby('team_id').adp_rank_in_team.min()
    cnt = rr.groupby(['team_id', 'pos']).size().unstack(fill_value=0)
    teams['rb6'] = teams.team_id.map(rb6).fillna(0).astype(int)
    teams['build'] = teams.rb6.map(build_label)
    teams.loc[teams.no_draft, 'build'] = None
    for p in ('QB', 'RB', 'WR', 'TE'):
        teams[f'n_{p}'] = teams.team_id.map(cnt[p]).fillna(0).astype(int)
    teams['early_qb'] = teams.team_id.map(qb_first).fillna(999) <= 60
    teams['early_te'] = teams.team_id.map(te_first).fillna(99) <= 4
    teams['shape'] = teams.n_QB.astype(str) + '-' + teams.n_RB.astype(str) + '-' + teams.n_WR.astype(str) + '-' + teams.n_TE.astype(str)
    # QB stacks: same-NFL-team WR/TE alongside any drafted QB
    qbs = rr[rr.pos == 'QB'][['team_id', 'team']]
    pcs = rr[rr.pos.isin(['WR', 'TE'])][['team_id', 'team']]
    st = qbs.merge(pcs, on=['team_id', 'team'])
    stack_n = st.groupby('team_id').size()
    teams['stack_pieces'] = teams.team_id.map(stack_n).fillna(0).astype(int)
    primary = rr[rr.pos == 'QB'].sort_values('adp').groupby('team_id').team.first()
    prim_pieces = st.groupby(['team_id', 'team']).size()
    teams['qb1_team'] = teams.team_id.map(primary)
    teams['qb1_stack'] = [int(prim_pieces.get((t, q), 0)) if isinstance(q, str) else 0
                          for t, q in zip(teams.team_id, teams.qb1_team)]

    # ------------------------------------------------ counterfactual: each player at his ADP expectation
    tix = {t: i for i, t in enumerate(teams.team_id)}
    rr['t'] = rr.team_id.map(tix)
    S = np.zeros((T, 20, 14), dtype=np.float32)
    E = np.zeros((T, 20, 14), dtype=np.float32)
    P = -np.ones((T, 20), dtype=np.int8)
    S[rr.t.values, rr.n.values] = row_w[rr.row.values, :14]
    E[rr.t.values, rr.n.values] = row_exp[rr.row.values, :14]
    P[rr.t.values, rr.n.values] = rr.pos.map(POS_CODE).fillna(-1).astype(int).values
    tot_cf = np.zeros((T, 20), dtype=np.float32)
    for j in range(20):
        Sj = S.copy()
        Sj[:, j, :] = E[:, j, :]
        tot_cf[:, j] = best_ball(np.moveaxis(Sj, 2, 1), P[:, None, :], 'dk').sum(axis=1)
    tot = teams.total.values
    pod_of = teams.pod_id.values
    thr = np.zeros(T)  # second-best total among the OTHER 11 teams of the pod
    for pid, idx in teams.groupby('pod_id').indices.items():
        tt = tot[idx]
        for k, i in enumerate(idx):
            others = np.delete(tt, k)
            thr[i] = np.sort(others)[-2]
    adv = teams.advanced.values
    pivotal = adv[:, None] & (tot_cf < thr[:, None])       # advanced only because he beat his ADP
    rescue = (~adv)[:, None] & (tot_cf >= thr[:, None])     # would have advanced had he hit his ADP
    swing = tot[:, None] - tot_cf                           # team points he added vs expectation
    rr['pivotal'] = pivotal[rr.t.values, rr.n.values]
    rr['rescue'] = rescue[rr.t.values, rr.n.values]
    rr['swing'] = swing[rr.t.values, rr.n.values]
    teams['n_pivotal'] = pivotal.sum(1)
    teams['n_rescue'] = rescue.sum(1)
    teams['thr'] = thr

    # ------------------------------------------------ per-row stats
    rr['pts14'] = row_w[rr.row.values, :14].sum(1)
    rr['exp14'] = row_exp[rr.row.values, :14].sum(1)
    rr['counted14'] = (row_w[rr.row.values, :14] * row_used[rr.row.values, :14]).sum(1)
    rr['w15'] = row_w[rr.row.values, 14]
    rr['w15_counted'] = row_w[rr.row.values, 14] * row_used[rr.row.values, 14]
    rr['advanced'] = rr.team_id.map(teams.set_index('team_id').advanced)
    rr['xadv'] = rr.team_id.map(teams.set_index('team_id').xadv)
    rr['value'] = rr.adp - rr.pick  # + = drafted later than ADP (value)

    # ------------------------------------------------ player table (DK)
    n_my = int(teams.is_me.sum())
    n_field = int((~teams.is_me).sum())
    my_rate = teams[teams.is_me].advanced.mean()
    g_all = rr.groupby('key')
    base = g_all.agg(player=('player', 'first'), pos=('pos', 'first'), team=('team', 'last'),
                     adp=('adp', 'mean'), pts14=('pts14', 'first'), exp14=('exp14', 'mean'),
                     w15=('w15', 'first'), all_n=('team_id', 'size'), all_adv=('advanced', 'sum'),
                     counted14_all=('counted14', 'mean'))
    me_r = rr[rr.is_me]
    fd_r = rr[~rr.is_me]
    gm = me_r.groupby('key').agg(my_n=('team_id', 'size'), my_adv=('advanced', 'sum'), my_xadv=('xadv', 'mean'),
                                 my_pick=('pick', 'mean'), my_value=('value', 'mean'),
                                 my_pivotal=('pivotal', 'sum'), my_rescue=('rescue', 'sum'),
                                 my_swing=('swing', 'mean'), my_counted=('counted14', 'mean'),
                                 my_w15_counted=('w15_counted', 'sum'))
    gf = fd_r.groupby('key').agg(field_n=('team_id', 'size'), field_adv=('advanced', 'sum'), field_xadv=('xadv', 'mean'),
                                 field_pivotal=('pivotal', 'sum'))
    pl = base.join(gm).join(gf).fillna({'my_n': 0, 'my_adv': 0, 'field_n': 0, 'field_adv': 0,
                                         'my_pivotal': 0, 'my_rescue': 0, 'field_pivotal': 0})
    pl['my_exp'] = pl.my_n / n_my
    pl['field_exp'] = pl.field_n / n_field
    pl['my_rate'] = pl.my_adv / pl.my_n.replace(0, np.nan)
    pl['field_rate'] = pl.field_adv / pl.field_n.replace(0, np.nan)
    pl['all_rate'] = pl.all_adv / pl.all_n
    pl['over14'] = pl.pts14 - pl.exp14
    # my advance rate WITHOUT the player (portfolio teams not holding him)
    pl['my_rate_without'] = (teams[teams.is_me].advanced.sum() - pl.my_adv) / (n_my - pl.my_n).replace(0, np.nan)
    pl = pl.sort_values(['my_n', 'all_n'], ascending=False)

    # ------------------------------------------------ bbmdb (UD field, week-15 round)
    bb_path = os.path.join(ROOT, 'data', 'external', 'bbmdb_players.json')
    bbmdb = json.load(open(bb_path, encoding='utf-8')) if os.path.exists(bb_path) else None
    from common import norm_name
    bbm7 = {}
    if bbmdb and 'rows' in bbmdb['tournaments'].get('Best Ball Mania VII', {}):
        for x in bbmdb['tournaments']['Best Ball Mania VII']['rows']:
            bbm7[norm_name(x['player'])] = x

    # ------------------------------------------------ weekly series
    me_mask = teams.is_me.values
    fld_mask = (~teams.is_me & ~teams.no_draft).values
    cum = team_w[:, :14].cumsum(1)
    weekly = []
    for k in range(N_WEEKS):
        row = dict(week=k + 1, my_avg=r(team_w[me_mask, k].mean()), field_avg=r(team_w[fld_mask, k].mean()),
                   my_adv_avg=r(team_w[me_mask & adv, k].mean()), my_out_avg=r(team_w[me_mask & ~adv, k].mean()))
        if k < 14:
            row['my_top2'] = r(100 * (teams[f'rank_w{k + 1}'][me_mask] <= 2).mean())
            row['my_avg_rank'] = r(teams[f'rank_w{k + 1}'][me_mask].mean(), 2)
        weekly.append(row)

    # ------------------------------------------------ group summaries
    def summarize(df, by, min_n=1):
        g = df.groupby(by, dropna=True)
        out = g.agg(n=('team_id', 'size'), adv=('advanced', 'sum'), xadv=('xadv', 'mean'),
                    pts=('total', 'mean'), exp=('exp_total', 'mean'),
                    fees=('entry_fee', lambda v: v.sum(min_count=1))).reset_index()
        out['rate'] = out.adv / out.n
        out = out[out.n >= min_n]
        key = lambda v: str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)
        return [dict(key=key(x[by]), n=int(x.n), adv=int(x.adv), rate=r(100 * x.rate), xadv=r(100 * x.xadv),
                     pts=r(x.pts), exp=r(x.exp), over=r(x.pts - x.exp), fees=r(x.fees, 0)) for _, x in out.iterrows()]

    mine = teams[teams.is_me]
    field = teams[~teams.is_me & ~teams.no_draft]
    by_build = {'mine': summarize(mine, 'build'), 'field': summarize(field, 'build')}
    by_shape = {'mine': summarize(mine, 'shape', 8), 'field': summarize(field, 'shape', 40)}
    by_qbs = {'mine': summarize(mine.assign(q=mine.n_QB.astype(str) + ' QB'), 'q'),
              'field': summarize(field.assign(q=field.n_QB.astype(str) + ' QB'), 'q')}
    by_tes = {'mine': summarize(mine.assign(q=mine.n_TE.astype(str) + ' TE'), 'q'),
              'field': summarize(field.assign(q=field.n_TE.astype(str) + ' TE'), 'q')}
    by_eqb = {'mine': summarize(mine.assign(q=np.where(mine.early_qb, 'QB by ADP 60', 'Later QB')), 'q'),
              'field': summarize(field.assign(q=np.where(field.early_qb, 'QB by ADP 60', 'Later QB')), 'q')}
    by_ete = {'mine': summarize(mine.assign(q=np.where(mine.early_te, 'TE in first 4 picks', 'Later TE')), 'q'),
              'field': summarize(field.assign(q=np.where(field.early_te, 'TE in first 4 picks', 'Later TE')), 'q')}
    stk = lambda d: d.assign(q=np.select([d.qb1_stack == 0, d.qb1_stack == 1], ['No stack', 'QB + 1'], 'QB + 2 or more'))
    by_stack = {'mine': summarize(stk(mine), 'q'), 'field': summarize(stk(field), 'q')}
    stack_team = {'mine': summarize(mine[mine.qb1_stack > 0], 'qb1_team'),
                  'field': summarize(field[field.qb1_stack > 0], 'qb1_team')}
    qb_team = {'mine': summarize(mine, 'qb1_team'), 'field': summarize(field, 'qb1_team')}
    by_month = {'mine': summarize(mine, 'month'), 'field': summarize(field, 'month')}
    by_family = summarize(mine, 'family')
    by_contest = summarize(mine, 'contest_short')
    by_seat = summarize(mine.dropna(subset=['draft_seat']).assign(seat=lambda d: d.draft_seat.astype(int)), 'seat')

    # calibration of xAdv across all real teams
    real_t = teams[~teams.no_draft]
    bins = [0, .05, .10, .15, .20, .25, .30, .40, 1.0]
    real_t = real_t.assign(b=pd.cut(real_t.xadv, bins, include_lowest=True))
    calib = [dict(bin=f'{int(100 * iv.left)}-{int(100 * iv.right)}%', n=int(len(g)), xadv=r(100 * g.xadv.mean()),
                  actual=r(100 * g.advanced.mean()), mine_n=int(g.is_me.sum()))
             for iv, g in real_t.groupby('b', observed=True)]
    brier = float(((real_t.xadv - real_t.advanced) ** 2).mean())
    brier_base = float(((1 / 6 - real_t.advanced) ** 2).mean())
    # Calibration: the draft-day model is directionally right but over-confident
    # in 2026. Fit one slope (logistic on logit xAdv) across every real team in
    # the user's pods and report the shrunk rate beside the raw one.
    from sklearn.linear_model import LogisticRegression
    lx = lambda p: np.log(np.clip(p, 1e-3, 1 - 1e-3) / (1 - np.clip(p, 1e-3, 1 - 1e-3)))
    lr = LogisticRegression(C=1e6).fit(lx(real_t.xadv.values)[:, None], real_t.advanced.values)
    teams['xadv_cal'] = lr.predict_proba(lx(teams.xadv.values)[:, None])[:, 1]
    teams.loc[teams.no_draft, 'xadv_cal'] = 0.0
    cal_slope = float(lr.coef_[0][0])
    from sklearn.metrics import roc_auc_score
    auc = float(roc_auc_score(real_t.advanced, real_t.xadv))

    # luck histogram (actual - expected), mine vs field
    edges = list(range(-500, 551, 50))
    hist_over = dict(edges=edges, mine=np.histogram(mine.over.clip(-499, 549), edges)[0].tolist(),
                     field=np.histogram(field.over.clip(-499, 549), edges)[0].tolist())
    adv_dist = np.bincount(my_adv_dist.astype(int), minlength=int(my_adv_dist.max()) + 1).tolist()

    # ------------------------------------------------ week 15 (Round 2) estimate
    g = pd.read_csv(os.path.join(ROOT, 'data', 'nflverse', 'games.csv'))
    w15g = g[(g.season == 2026) & (g.week == 15)]
    pending = sorted(set(w15g[w15g.home_score.isna()].home_team) | set(w15g[w15g.home_score.isna()].away_team))
    # each player's NFL team now (nflverse), not the draft-day team: Kenneth Walker III was drafted as SEA, plays for KC
    now_team = load_weekly_2026().sort_values('week').groupby('key').team.last()
    rr['team_now'] = rr.key.map(now_team).fillna(rr.team)
    # projected week 15: pending players at their ADP expectation for the week
    advi = np.where(adv)[0]
    S15 = np.zeros((len(advi), 20), dtype=np.float32)
    P15 = P[advi]
    loc = {t: i for i, t in enumerate(advi)}
    sub = rr[rr.t.isin(advi)]
    cur = row_w[sub.row.values, 14]
    proj = np.where(sub.team_now.isin(pending).values, np.maximum(cur, row_exp[sub.row.values, 14]), cur)
    S15[sub.t.map(loc).values, sub.n.values] = proj
    w15_proj = best_ball(S15, P15, 'dk')
    teams['w15_proj'] = np.nan
    teams.loc[advi, 'w15_proj'] = w15_proj
    pend_n = sub[sub.team_now.isin(pending)].groupby('t').size()
    teams['w15_pending_players'] = teams.index.map(pend_n).fillna(0).astype(int)
    advt = teams[teams.advanced]
    ref_cur = np.sort(advt.w15.values)
    ref_proj = np.sort(advt.w15_proj.values)
    def pwin(x, ref):
        F = (np.searchsorted(ref, x, side='left')) / (len(ref) - 1)
        F = min(max(F, 0), 1)
        return F ** 11, F ** 11 + 11 * (1 - F) * F ** 10, F
    w15_rows = []
    for _, t in teams[teams.is_me & teams.advanced].sort_values('w15_proj', ascending=False).iterrows():
        p1, p2, F = pwin(t.w15_proj, ref_proj)
        top = rr[(rr.team_id == t.team_id) & (rr.w15_counted > 0)].sort_values('w15', ascending=False)
        w15_rows.append(dict(team=t.team_id, pod=t.pod_id, contest=t.contest_short, w15=r(t.w15), w15_proj=r(t.w15_proj),
                             pending=int(t.w15_pending_players), pct=r(100 * F), p_win=r(100 * p1), p_top2=r(100 * p2),
                             top=[f"{x.player} {x.w15:.1f}" for x in top.head(4).itertuples()]))
    w15_hist_edges = list(range(60, 261, 10))
    w15_hist = dict(edges=w15_hist_edges,
                    mine=np.histogram(teams[teams.is_me & teams.advanced].w15_proj.clip(61, 259), w15_hist_edges)[0].tolist(),
                    field=np.histogram(teams[~teams.is_me & teams.advanced].w15_proj.clip(61, 259), w15_hist_edges)[0].tolist())
    w15_players = (rr[rr.is_me & rr.advanced].groupby('key')
                   .agg(player=('player', 'first'), pos=('pos', 'first'), team=('team_now', 'last'), n=('team_id', 'size'),
                        w15=('w15', 'first'), counted=('w15_counted', 'mean'))
                   .sort_values('n', ascending=False))
    w15_players['field_n'] = w15_players.index.map(rr[~rr.is_me & rr.advanced].groupby('key').size()).fillna(0)
    n_field_adv = int((~teams.is_me & teams.advanced).sum())
    n_my_adv = int((teams.is_me & teams.advanced).sum())

    # ------------------------------------------------ pods explorer payload
    players = pl.reset_index()
    pidx = {k: i for i, k in enumerate(players.key)}
    wk_by_key = pd.DataFrame(row_w[rr.row.values], index=rr.key.values).groupby(level=0).first()
    exp_by_key = pd.DataFrame(row_exp[rr.row.values], index=rr.key.values).groupby(level=0).mean()
    byes = bye_weeks()
    p_out = []
    for k, x in players.iterrows():
        key = x['key']
        bb = bbm7.get(key)
        p_out.append(dict(
            i=int(k), name=x.player, pos=x.pos, team=x.team if isinstance(x.team, str) else '', bye=byes.get(x.team),
            adp=r(x.adp), wk=[r(v) for v in wk_by_key.loc[key].values], xwk=[r(v) for v in exp_by_key.loc[key].values],
            pts=r(x.pts14), exp=r(x.exp14), over=r(x.over14), w15=r(x.w15),
            my_n=int(x.my_n), my_exp=r(100 * x.my_exp), field_exp=r(100 * x.field_exp), my_adv=int(x.my_adv),
            my_rate=r(100 * x.my_rate) if x.my_n else None, my_rate_wo=r(100 * x.my_rate_without),
            my_xadv=r(100 * x.my_xadv) if x.my_n else None,
            field_n=int(x.field_n), field_adv=int(x.field_adv), field_rate=r(100 * x.field_rate) if x.field_n else None,
            all_n=int(x.all_n), all_rate=r(100 * x.all_rate),
            my_pick=r(x.my_pick), my_value=r(x.my_value), counted=r(x.counted14_all), my_counted=r(x.my_counted),
            pivotal=int(x.my_pivotal), rescue=int(x.my_rescue), field_pivotal=int(x.field_pivotal),
            swing=r(x.my_swing),
            bbm7_rate=r(bb['advancing_pct']) if bb else None, bbm7_n=int(bb['rostered_teams']) if bb else None))
    pod_out = []
    for pid, pt in teams.groupby('pod_id', sort=True):
        prow = pods.set_index('pod_id').loc[pid]
        tl = []
        for _, t in pt.iterrows():
            sl = rr[rr.team_id == t.team_id].sort_values('n')
            tl.append(dict(id=t.team_id, me=bool(t.is_me), p=[pidx[k] for k in sl.key], pos=''.join(
                {'QB': 'Q', 'RB': 'R', 'WR': 'W', 'TE': 'T'}.get(z, '?') for z in sl.pos),
                tot=r(t.total), rank=int(t['rank']), adv=bool(t.advanced), xadv=r(100 * t.xadv), exp=r(t.exp_total),
                w=[r(v) for v in team_w[tix[t.team_id]]], build=t.build))
        pod_out.append(dict(id=pid, contest=prow.contest_short, family=contest_family(prow.contest), date=prow.draft_date[:10],
                            fee=r(prow.entry_fee, 0), seat=None if pd.isna(prow.draft_seat) else int(prow.draft_seat),
                            adp_snapshot=prow.adp_snapshot, teams=tl))

    mine = teams[teams.is_me]
    field = teams[~teams.is_me & ~teams.no_draft]

    # where the surplus came from: points over ADP expectation per team, by
    # position and by draft-capital band (picks ranked by ADP within the team)
    rr['band'] = pd.cut(rr.adp_rank_in_team, [0, 4, 8, 12, 16, 20], labels=['Picks 1-4', '5-8', '9-12', '13-16', '17-20'])
    rr['over14'] = rr.pts14 - rr.exp14
    real_ids = set(teams[~teams.no_draft].team_id)
    rr_real = rr[rr.team_id.isin(real_ids)]
    groups = {'My advancers': rr_real.is_me & rr_real.advanced, 'My other teams': rr_real.is_me & ~rr_real.advanced,
              'Field advancers': ~rr_real.is_me & rr_real.advanced, 'Field other teams': ~rr_real.is_me & ~rr_real.advanced}
    surplus = {'pos': [], 'band': []}
    for gname, m in groups.items():
        sub = rr_real[m]
        nt = sub.team_id.nunique()
        for dim in ('pos', 'band'):
            agg = sub.groupby(dim, observed=True).agg(over=('over14', 'sum'), counted=('counted14', 'sum'))
            for k, v in agg.iterrows():
                surplus[dim].append(dict(group=gname, key=str(k), over=r(v.over / nt), counted=r(v.counted / nt)))

    my_teams = []
    # per team: the players who carried it (advanced only because he beat his ADP) or cost it (would have advanced had he hit it)
    mr = rr[rr.is_me & rr.key.isin(pidx.keys())]
    carried_by = mr[mr.pivotal].groupby('team_id').key.apply(lambda s: [pidx[k] for k in s]).to_dict()
    cost_by = mr[mr.rescue].groupby('team_id').key.apply(lambda s: [pidx[k] for k in s]).to_dict()
    # DraftKings' own round-2 list (dk_history.py) adds wildcard spots: $100K Minicamp sent two 3rd-place teams on.
    # `adv` stays the top-2 rule (the field's wildcards are unknown, so the comparisons with the field use it); `wild` marks them
    r2p = os.path.join(PROC, 'dk_round2.parquet')
    wild = set(pd.read_parquet(r2p).query('wildcard').team_id) if os.path.exists(r2p) else set()
    for _, t in mine.sort_values(['advanced', 'margin'], ascending=[False, False]).iterrows():
        my_teams.append(dict(team=t.team_id, pod=t.pod_id, contest=t.contest_short, family=t.family, date=t.draft_date[:10],
                             wild=t.team_id in wild,
                             fee=r(t.entry_fee, 0), seat=None if pd.isna(t.draft_seat) else int(t.draft_seat),
                             tot=r(t.total), exp=r(t.exp_total), over=r(t.over), rank=int(t['rank']), adv=bool(t.advanced),
                             margin=r(t.margin), xadv=r(100 * t.xadv), xadv_cal=r(100 * t.xadv_cal), pctile=r(100 * t.actual_pctile),
                             build=t.build, shape=t.shape, stack=t.qb1_team if t.qb1_stack else None, stack_n=int(t.qb1_stack),
                             weeks_top2=int(t.weeks_in_top2), w15=r(t.w15), w15_proj=r(t.w15_proj) if t.advanced else None,
                             pivotal=int(t.n_pivotal), rescue=int(t.n_rescue),
                             carried=carried_by.get(t.team_id, []), cost=cost_by.get(t.team_id, []),
                             ranks=[int(t[f'rank_w{k}']) for k in range(1, 15)]))

    # ------------------------------------------------ UD
    ud_pods = pd.read_parquet(os.path.join(PROC, 'ud_pods.parquet'))
    ud_pt = pd.read_parquet(os.path.join(PROC, 'ud_pod_teams.parquet'))
    ud_pp = pd.read_parquet(os.path.join(PROC, 'ud_pod_picks.parquet'))
    ud_t = pd.read_parquet(os.path.join(PROC, 'ud_teams.parquet'))
    ud_p = pd.read_parquet(os.path.join(PROC, 'ud_picks.parquet'))
    real_path = os.path.join(PROC, 'ud_real.json')
    real = json.load(open(real_path, encoding='utf-8')) if os.path.exists(real_path) else None
    if real:
        tracked = set(real['contests'])
        adv_set = set(real['r1']['adv_entries'])
        ud_t['tracked'] = ud_t.tournament.isin(tracked)
        ud_t['adv_real'] = np.where(ud_t.tracked, ud_t.entry.isin(adv_set), np.nan)
        alive_idx = {t['entry']: i for i, t in enumerate(real['teams']) if t.get('entry')}
    else:
        ud_t['tracked'] = False
        ud_t['adv_real'] = np.nan
        alive_idx = {}
    # every Underdog pod (Milly Metrics book): a summary row each in site.json, the full boards in
    # docs/data/ud_pods.json (loaded when a pod is opened). Opponents are seats only.
    ud_alive_pod = {}
    if real:
        for i, t in enumerate(real['teams']):
            if t.get('milly_pod'):
                ud_alive_pod[t['milly_pod']] = i
    entry_alive = {e: i for e, i in alive_idx.items()}
    pod_alive = {p.pod_id: entry_alive.get(p.entry, ud_alive_pod.get(p.pod_id)) for p in ud_pods.itertuples()}
    adv_or_none = lambda v: None if v != v else bool(v)  # noqa: E731
    my_pt = ud_pt[ud_pt.is_me].set_index('pod_id')
    # pods with no known cut (no week-14 elimination in the field table): bbmdb's alive list decides
    bb_check = {c['pod']: c for c in (real or {}).get('pod_check', [])}
    ud_pods_out, ud_boards, names = [], {}, {}
    nid = lambda n: names.setdefault(n, len(names))  # noqa: E731
    pp_by_team = {k: g.sort_values('pick') for k, g in ud_pp.groupby('team_id')}
    for p in ud_pods.itertuples():
        me = my_pt.loc[p.pod_id]
        ud_pods_out.append(dict(id=p.pod_id, contest=p.contest, slate=p.slate, fmt=p.fmt, date=p.draft_date, seat=int(p.my_seat),
                                k=None if p.k != p.k else int(p.k), rank=int(me['rank']), tot=r(me.total), cut=r(p.cut),
                                margin=r(p.margin), w15=r(me.w15), check=bool(p.scoring_check),
                                adv=adv_or_none(p.advanced) if p.advanced == p.advanced else
                                (bb_check[p.pod_id]['bbmdb_adv'] if bb_check.get(p.pod_id, {}).get('tracked') else None),
                                src='pod' if p.advanced == p.advanced else ('bbmdb' if bb_check.get(p.pod_id, {}).get('tracked') else None),
                                alive=pod_alive.get(p.pod_id)))
        tl = []
        for t in ud_pt[ud_pt.pod_id == p.pod_id].sort_values('rank').itertuples():
            pk = pp_by_team[t.team_id]
            tl.append(dict(me=bool(t.is_me), seat=int(t.seat), rank=int(t.rank), tot=r(t.total), adv=adv_or_none(t.advanced),
                           w15=r(t.w15), wk=[r(getattr(t, f'w{k}')) for k in range(1, 15)],
                           p=[[nid(x.player), x.pos, int(x.pick), r(x.adp), r(x.pts_1_14), r(x.counted_1_14),
                               None if x.carried != x.carried else int(x.carried)]
                              # your own teams also carry each player's weekly points (weeks 1-15) and the weeks he counted (bit w-1)
                              + ([[r(v) for v in x.weeks], int(x.used_mask)] if t.is_me else []) for x in pk.itertuples()]))
        ud_boards[p.pod_id] = tl
    with open(os.path.join(DOCS, 'data', 'ud_pods.json'), 'w', encoding='utf-8') as f:
        json.dump(clean(dict(names=list(names), pods=ud_boards)), f, separators=(',', ':'), allow_nan=False)
    # every player on your Underdog teams vs the opponents in the same pods (round 1, real pods)
    opp_t = ud_pt[~ud_pt.is_me & ud_pt.advanced.notna()]
    opp_pp = ud_pp[ud_pp.team_id.isin(opp_t.team_id)].merge(opp_t[['team_id', 'advanced']], on='team_id')
    opp_stats = opp_pp.groupby('key').agg(opp_n=('team_id', 'size'), opp_adv=('advanced', 'sum'))
    n_opp_known = len(opp_t)
    carried = ud_pp[ud_pp.is_me].groupby('key').carried.sum()
    ud_exp = ud_p.merge(ud_t[['entry', 'p_adv_est', 'slate', 'adv_real']], on='entry')
    n_ud = len(ud_t)
    up = (ud_exp.groupby('key').agg(player=('player', 'first'), pos=('pos', 'first'), team=('team', 'last'),
                                     n=('entry', 'size'), pick=('pick', 'mean'), pts=('pts_1_14', 'first'),
                                     counted=('counted_1_14', 'mean'), est=('p_adv_est', 'mean'), w15=('w15', 'first'),
                                     n_known=('adv_real', 'count'), n_adv=('adv_real', 'sum'))
          .sort_values('n', ascending=False).reset_index())
    ud_known = int(ud_t.adv_real.notna().sum())
    ud_known_adv = int(np.nansum(ud_t.adv_real))
    ud_players = [dict(name=x.player, pos=x.pos, team=x.team, n=int(x.n), exp=r(100 * x.n / n_ud), pick=r(x.pick),
                       pts=r(x.pts), counted=r(x.counted), est=r(100 * x.est), w15=r(x.w15),
                       n_known=int(x.n_known), n_adv=int(x.n_adv) if x.n_known else None,
                       rate=r(100 * x.n_adv / x.n_known) if x.n_known else None,
                       lift=r(100 * (x.n_adv / x.n_known - (ud_known_adv - x.n_adv) / max(ud_known - x.n_known, 1)))
                       if x.n_known else None,
                       dk_exp=r(100 * pl.my_exp.get(x.key, 0)),
                       carried=int(carried.get(x.key, 0)),
                       opp_pct=r(100 * opp_stats.opp_n.get(x.key, 0) / max(n_opp_known, 1)),
                       opp_rate=r(100 * opp_stats.opp_adv[x.key] / opp_stats.opp_n[x.key]) if x.key in opp_stats.index else None,
                       bbm7_rate=r(bbm7[x.key]['advancing_pct']) if x.key in bbm7 else None)
                  for x in up.itertuples()]
    ud_by_t = (ud_t.groupby(['slate', 'tournament']).agg(n=('entry', 'size'), fee=('fee', 'first'), pts=('total', 'mean'),
                                                          est=('p_adv_est', 'sum'), known=('adv_real', 'count'),
                                                          adv=('adv_real', 'sum'), base=('field_alive_rate', 'first'),
                                                          k=('k_adv', 'first'))
               .reset_index().sort_values('n', ascending=False))
    ud_teams_out = [dict(tournament=x.tournament, slate=x.slate, date=x.draft_date, fee=r(x.fee, 0), seat=int(x.seat),
                         tot=r(x.total), pctile=r(100 * x.field_pctile), est=r(100 * x.p_adv_est), w15=r(x.w15),
                         adv=None if pd.isna(x.adv_real) else bool(x.adv_real), alive=alive_idx.get(x.entry),
                         pod=x.pod_id if isinstance(x.pod_id, str) else None, margin=r(x.margin))
                    for x in ud_t.sort_values('total', ascending=False).itertuples()]
    bb_tables = {}
    if bbmdb:
        show = set(ud_t.tournament.value_counts().head(8).index) | {'Best Ball Mania VII'}
        for tname, tv in bbmdb['tournaments'].items():
            if 'rows' not in tv or tname not in show:
                continue
            rows = sorted(tv['rows'], key=lambda x: -x['rostered_teams'])
            bb_tables[tname] = dict(stage=tv.get('stage'), rows=[dict(name=x['player'], pos=x['position'], team=x['team'],
                                                                     n=x['rostered_teams'], adv=x['advancing_teams'],
                                                                     rate=r(x['advancing_pct']), base=r(x['baseline_advancing_pct'], 2),
                                                                     adp=x['closing_adp'], pts=x['season_points'])
                                                                for x in rows])

    ud_real_out = None
    if real:
        alive = real['teams']
        ex = real.get('exposures') or {}
        ud_real_out = dict(
            fetched=real['fetched_at'], stage=real['stage'], contests=len(real['contests']),
            teams=[dict(t=x['t'], d=x['d'], pts=x['pts'], adv=x['adv'], exp=x['exp'], ev=x['ev'], behind=x['behind'],
                        now=x['now'], pod=x['pod'], rank=x['rank'], size=x['size'], slots=x['slots'],
                        in_export=bool(x.get('entry')), milly_pod=x.get('milly_pod')) for x in alive],
            pods=real['pods'],
            exposures=dict(total=ex.get('total_teams'), opp=ex.get('opponent_teams'),
                           rows=[dict(name=x['player'], pos=x['position'], team=x['team'], n=x['teams'], pct=r(x['teams_pct']),
                                      adv=x['advancing'], adv_pct=r(x['advancing_pct']), opp=x['opponent_teams'],
                                      opp_pct=r(x['opponent_pct']), pods=x['pods'], pods_pct=r(x['pods_pct']))
                                 for x in ex.get('rows', [])]),
            calib=real['r1']['calib'], pod_check=real['pod_check'],
            by_tournament=[dict(t=x['tournament_name'], n=x['teams'], now=x['advancing'], exp=r(x['expected_advancing']),
                                fees=x['total_entry_fees'], base=r(x['baseline']), best=x['best_score'], best_rank=x['best_rank'])
                           for x in real['by_tournament_bbmdb']],
        )

    ud_valid = ud_t[ud_t.adv_real.notna() & ud_t.field_alive_rate.between(0.03, 0.5)]
    # ------------------------------------------------ headline
    exp_adv = float(mine.xadv.sum())
    head = dict(
        n_my=n_my, n_field=n_field, n_pods=int(teams.pod_id.nunique()), n_empty=int(teams.no_draft.sum()),
        my_adv=int(mine.advanced.sum()), my_rate=r(100 * my_rate), field_rate=r(100 * field.advanced.mean()),
        field_rate_all=r(100 * teams[~teams.is_me].advanced.mean()),
        my_xadv=r(100 * mine.xadv.mean()), field_xadv=r(100 * field.xadv.mean()), exp_adv=r(exp_adv),
        my_xadv_cal=r(100 * mine.xadv_cal.mean()), field_xadv_cal=r(100 * field.xadv_cal.mean()),
        exp_adv_cal=r(mine.xadv_cal.sum()), cal_slope=r(cal_slope, 2), auc=r(auc, 3),
        adv_over_exp=r(mine.advanced.sum() - exp_adv), adv_pctile=r(100 * (my_adv_dist < mine.advanced.sum()).mean()),
        adv_p5=int(np.percentile(my_adv_dist, 5)), adv_p95=int(np.percentile(my_adv_dist, 95)),
        my_pts=r(mine.total.mean()), my_exp=r(mine.exp_total.mean()), field_pts=r(field.total.mean()),
        field_exp=r(field.exp_total.mean()), fees=r(mine.entry_fee.sum(), 0), fees_known=int(mine.entry_fee.notna().sum()),
        brier=r(brier, 4), brier_base=r(brier_base, 4),
        n_my_adv=n_my_adv, n_field_adv=n_field_adv, w15_pending=pending,
        exp_w15_wins=r(sum(x['p_win'] for x in w15_rows) / 100, 1),
        exp_w15_top2=r(sum(x['p_top2'] for x in w15_rows) / 100, 1),
        ud_teams=n_ud, ud_est_adv=r(ud_t.p_adv_est.sum()), ud_est_rate=r(100 * ud_t.p_adv_est.mean()),
        ud_pods=len(ud_pods), ud_pod_adv=int(np.nansum(ud_pods.advanced)), ud_pod_known=int(ud_pods.advanced.notna().sum()),
        ud_opp_rate=r(100 * opp_t.advanced.mean()), ud_close=int((ud_pods.margin.abs() < 10).sum()),
        ud_known=ud_known, ud_known_adv=ud_known_adv, ud_known_rate=r(100 * ud_known_adv / ud_known) if ud_known else None,
        ud_known_est=r(ud_t[ud_t.adv_real.notna()].p_adv_est.sum()),
        ud_base_n=int(ud_valid.shape[0]), ud_base_adv=int(ud_valid.adv_real.sum()),
        ud_base_exp=r(ud_valid.field_alive_rate.sum()),
        ud_base_rate=r(100 * ud_valid.field_alive_rate.mean()) if len(ud_valid) else None,
        ud_alive=len(real['teams']) if real else None,
        ud_alive_not_export=real['r1']['n_alive_not_in_export'] if real else None,
        ud_now=sum(1 for x in real['teams'] if x['now']) if real else None,
        ud_w15_exp=r(sum((x['adv'] or 0) for x in real['teams']) / 100) if real else None,
        ud_ev=r(sum((x['ev'] or 0) for x in real['teams']), 0) if real else None,
    )
    meta = dict(built=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'),
                stats_through='2026 week 15 (' + ('Monday night pending: ' + ', '.join(pending) if pending else 'complete') + ')',
                dk_export='bbc-extension export 2026-11-05 (483 DK lineups, every 12-team board)',
                week1_check=r(100 * teams.week1_check.mean()),
                n_sims=int(len(my_adv_dist) / 1), bbmdb_fetched=bbmdb['fetched_at'] if bbmdb else None,
                bbmdb_pf_fetched=real['fetched_at'] if real else None,
                ud_check=f"{int(ud_pods.scoring_check.sum())} of {len(ud_pods)}",
                ud_check_weeks=int(ud_pods.weeks_at_export.max()),
                ud_check_off=int(((ud_pods.my_pts_at_export - ud_pods.ud_points_at_export).abs().round(2) == 0.1).sum()))

    site = dict(meta=meta, head=head, weekly=weekly, players=p_out, pods=pod_out, my_teams=my_teams,
                by=dict(build=by_build, shape=by_shape, qbs=by_qbs, tes=by_tes, early_qb=by_eqb, early_te=by_ete,
                        stack=by_stack, stack_team=stack_team, qb_team=qb_team, month=by_month, family=by_family,
                        contest=by_contest, seat=by_seat),
                calib=calib, hist_over=hist_over, adv_dist=adv_dist, surplus=surplus,
                w15=dict(rows=w15_rows, hist=w15_hist, pending=pending, n_field_adv=n_field_adv,
                         players=[dict(name=x.player, pos=x.pos, team=x.team, n=int(x.n), field_n=int(x.field_n),
                                       w15=r(x.w15), counted=r(x.counted),
                                       my_pct=r(100 * x.n / max(n_my_adv, 1)), field_pct=r(100 * x.field_n / max(n_field_adv, 1)),
                                       bbm7_rate=r(bbm7[k]['advancing_pct']) if k in bbm7 else None,
                                       pending=x.team in pending)
                                  for k, x in w15_players.iterrows()]),
                ud=dict(pods=ud_pods_out, players=ud_players, teams=ud_teams_out,
                        by_tournament=[dict(slate=x.slate, tournament=x.tournament, n=int(x.n), fee=r(x.fee, 0),
                                            pts=r(x.pts), est=r(x.est), known=int(x.known),
                                            base=r(100 * x.base) if 0.03 <= (x.base if x.base == x.base else -1) <= 0.5 else None,
                                            k=int(x.k),
                                            adv=int(x.adv) if x.known else None) for x in ud_by_t.itertuples()],
                        real=ud_real_out,
                        ref_stats=dict(n=int(len(np.load(os.path.join(PROC, 'ud_ref_18.npy')))))),
                bbmdb=bb_tables)
    for k, f in (('dk_w15', 'dk_w15_pods.json'), ('sweat', 'sweat.json')):
        p = os.path.join(PROC, f)
        site[k] = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else None
    os.makedirs(os.path.join(DOCS, 'data'), exist_ok=True)
    out = os.path.join(DOCS, 'data', 'site.json')
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(clean(site), f, separators=(',', ':'), allow_nan=False, default=lambda o: None)
    print('wrote', out, round(os.path.getsize(out) / 1e6, 2), 'MB')
    print(json.dumps(head, indent=1))
    teams.to_parquet(os.path.join(PROC, 'dk_teams_full.parquet'), index=False)
    rr.drop(columns=[c for c in rr.columns if rr[c].dtype == object and c not in ('key', 'player', 'pos', 'team', 'team_id', 'pod_id')]).to_parquet(
        os.path.join(PROC, 'dk_rows_full.parquet'), index=False)


if __name__ == '__main__':
    main()
