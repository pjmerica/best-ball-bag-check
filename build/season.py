"""Season story: the 2026 round-1 season told week by week, for docs/data/season.json.

DraftKings: every team in the user's 12-team pods, scored week by week (dk_layout + the dk_row_* arrays
from score_dk / enrich_dk, the same numbers the rest of the site uses).
Underdog: the exposure-export teams (ud_teams / ud_picks, real round-1 result from ud_real.json) and, once
there are 50+ of them, the full Underdog pods (ud_pod_teams / ud_pod_picks).

Sections: weekly edge and the weeks that decided the season, who carried the portfolio week by week,
points over ADP by draft slot, close calls (the player-week that flipped each), lineup efficiency and the
cost of zero-point weeks, QB stacks and week-17 bring-backs, exposure by draft month, Underdog.

Published data holds no usernames, entry ids, draft ids or contest keys: teams appear by the site's own
pod / team ids (P001-06) and players by name.
"""
import json
import os
import sys
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from common import DOCS, NFLVERSE, POS_CODE, PROC, best_ball  # noqa: E402

WEEKS = 14
CORE = 10           # a team's first 10 players by ADP: the ones it was built around


def r(x, n=1):
    if x is None:
        return None
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return round(x, n) if np.isfinite(x) else None


def clean(o):
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, (float, np.floating)):
        return float(o) if np.isfinite(o) else None
    if isinstance(o, np.bool_):
        return bool(o)
    return o


_T0 = [time.time()]


def lap(label):
    now = time.time()
    print(f'  season: {label} {now - _T0[0]:.1f}s')
    _T0[0] = now


def week_scores(S, P):
    """S [T, 20, W], P [T, 20] -> best-ball score per team per week [T, W]"""
    return best_ball(np.moveaxis(S, 2, 1), P[:, None, :], 'dk')


def main():
    ros = pd.read_parquet(os.path.join(PROC, 'dk_layout.parquet'))
    teams = pd.read_parquet(os.path.join(PROC, 'dk_teams.parquet'))
    sim = pd.read_parquet(os.path.join(PROC, 'dk_sim_teams.parquet'))[['team_id', 'xadv', 'exp_total']]
    pods = pd.read_parquet(os.path.join(PROC, 'dk_pods_enriched.parquet'))[['pod_id', 'contest_short', 'draft_date']]
    teams = teams.merge(sim, on='team_id', how='left').merge(pods, on='pod_id', how='left')
    row_w = np.load(os.path.join(PROC, 'dk_row_weeks.npy'))[:, :WEEKS]
    row_u = np.load(os.path.join(PROC, 'dk_row_used.npy'))[:, :WEEKS]
    row_e = np.load(os.path.join(PROC, 'dk_row_exp_weeks.npy'))[:, :WEEKS]
    T = len(teams)
    tix = {t: i for i, t in enumerate(teams.team_id)}
    ti = ros.team_id.map(tix).values
    ni = ros.n.values.astype(int)
    S = np.zeros((T, 20, WEEKS))
    E = np.zeros((T, 20, WEEKS))
    U = np.zeros((T, 20, WEEKS), dtype=bool)
    P = -np.ones((T, 20), dtype=int)
    KEY = np.full((T, 20), -1)
    RANK = np.full((T, 20), 99)
    S[ti, ni] = row_w
    E[ti, ni] = row_e
    U[ti, ni] = row_u
    P[ti, ni] = ros.pos.map(POS_CODE).fillna(-1).astype(int).values
    keys = sorted(ros.key.unique())
    kix = {k: i for i, k in enumerate(keys)}
    KEY[ti, ni] = ros.key.map(kix).values
    RANK[ti, ni] = ros.adp_rank_in_team.fillna(99).astype(int).values
    kinfo = ros.groupby('key').agg(name=('player', 'first'), pos=('pos', 'first'), team=('team', 'last'))
    kname = [kinfo.name[k] for k in keys]
    kpos = [kinfo.pos[k] for k in keys]

    wk = week_scores(S, P)
    total = teams.total.values
    assert np.abs(wk.sum(1) - total).max() < 0.05, 'week scores do not add up to the pipeline totals'
    mine = teams.is_me.values
    no_draft = np.bincount(ti, minlength=T) < 20
    field = ~mine & ~no_draft
    adv = teams.advanced.values
    n_my, n_field = int(mine.sum()), int(field.sum())
    my_adv = int(adv[mine].sum())

    # pods as a [483, 12] matrix of team indices
    M = np.array([idx for _, idx in sorted(teams.groupby('pod_id').indices.items())])
    pod_pos = np.zeros(T, dtype=int)
    pod_row = np.zeros(T, dtype=int)
    for p, idx in enumerate(M):
        pod_row[idx] = p
        pod_pos[idx] = np.arange(len(idx))

    def advanced_from(tot):
        X = tot[M]
        a = (X[:, None, :] > X[:, :, None]).sum(2) < 2        # fewer than 2 teams strictly ahead
        out = np.zeros(T, dtype=bool)
        out[M.ravel()] = a.ravel()
        return out

    assert (advanced_from(total) == adv).all(), 'pod settlement does not reproduce the advancers'

    def second_best_other(tot):
        X = tot[M]
        out = np.zeros(T)
        for c in range(M.shape[1]):
            others = np.delete(X, c, axis=1)
            out[M[:, c]] = np.sort(others, axis=1)[:, -2]
        return out

    thr = second_best_other(total)
    lap('load')
    margin = total - thr                        # + = points above the first team out; - = points short of 2nd

    # ------------------------------------------------------------------ 1. week by week
    my_avg, fld_avg = wk[mine].mean(0), wk[field].mean(0)
    pod_best = wk[M].max(1)                                     # [483, 14]
    top_week = np.zeros((T, WEEKS), dtype=bool)
    for k in range(WEEKS):
        top_week[:, k] = wk[:, k] >= pod_best[pod_row, k] - 1e-9
    in2 = np.column_stack([teams[f'rank_w{k}'].values <= 2 for k in range(1, WEEKS + 1)])
    weekly = []
    for k in range(WEEKS):
        tot_wo = total - wk[:, k]
        a_wo = advanced_from(tot_wo)
        prev = in2[mine, k - 1] if k else np.zeros(n_my, dtype=bool)
        cur = in2[mine, k]
        weekly.append(dict(
            week=k + 1, my=r(my_avg[k]), field=r(fld_avg[k]), edge=r(my_avg[k] - fld_avg[k]),
            my_adv=r(wk[mine & adv, k].mean()), my_out=r(wk[mine & ~adv, k].mean()),
            top2=r(100 * cur.mean()), entered=int((~prev & cur).sum()), left=int((prev & ~cur).sum()),
            adv_in2=int((in2[mine, k] & adv[mine]).sum()),
            pod_wins=int(top_week[mine, k].sum()), pod_win_rate=r(100 * top_week[mine, k].mean()),
            decided=int(my_adv - a_wo[mine].sum())))
    comebacks = {f'after_w{k}': int((adv & ~in2[:, k - 1] & mine).sum()) for k in (4, 7, 10, 12)}
    collapses = {f'after_w{k}': int((~adv & in2[:, k - 1] & mine).sum()) for k in (4, 7, 10, 12)}

    lap('weekly')
    # ------------------------------------------------------------------ 2a. who carried you, week by week
    C = S * U
    cnt_my = np.zeros((len(keys), WEEKS))
    n_cnt = np.zeros((len(keys), WEEKS), dtype=int)
    raw = np.zeros((len(keys), WEEKS))
    hold = np.zeros(len(keys), dtype=int)
    hold_adv = np.zeros(len(keys), dtype=int)
    for t in np.where(mine)[0]:
        for j in range(20):
            k = KEY[t, j]
            if k < 0:
                continue
            cnt_my[k] += C[t, j]
            n_cnt[k] += U[t, j]
            raw[k] = S[t, j]
            hold[k] += 1
            hold_adv[k] += adv[t]
    # field holders, for the comparison row
    hold_f = np.zeros(len(keys), dtype=int)
    for t in np.where(field)[0]:
        for j in range(20):
            if KEY[t, j] >= 0:
                hold_f[KEY[t, j]] += 1
    order = np.argsort(-cnt_my.sum(1))[:25]
    contrib = [dict(name=kname[k], pos=kpos[k], team=kinfo.team[keys[k]] if isinstance(kinfo.team[keys[k]], str) else '',
                    n=int(hold[k]), exp=r(100 * hold[k] / n_my), field_exp=r(100 * hold_f[k] / max(n_field, 1)),
                    adv=int(hold_adv[k]), rate=r(100 * hold_adv[k] / max(hold[k], 1)),
                    total=r(cnt_my[k].sum() / n_my, 2), share=r(100 * cnt_my[k].sum() / (wk[mine].sum()), 2),
                    cells=[r(v / n_my, 2) for v in cnt_my[k]], raw=[r(v) for v in raw[k]], counted=n_cnt[k].tolist())
               for k in order]
    my_week_tot = wk[mine].sum(0)
    contrib_share_top25 = r(100 * cnt_my[order].sum() / my_week_tot.sum())

    # ------------------------------------------------------------------ 2b. points over ADP by draft slot
    over_row = S.sum(2) - E.sum(2)
    cnt_row = C.sum(2)
    slots = []
    for s in range(1, 21):
        m_ = (RANK == s)
        a, b = m_ & mine[:, None], m_ & field[:, None]
        slots.append(dict(slot=s, my_over=r(over_row[a].mean()), field_over=r(over_row[b].mean()),
                          my_counted=r(cnt_row[a].mean()), field_counted=r(cnt_row[b].mean()),
                          my_n=int(a.sum()), field_n=int(b.sum())))

    lap('contributors, slots')
    # ------------------------------------------------------------------ 3. close calls
    near_adv = sorted(np.where(mine & adv)[0], key=lambda t: margin[t])[:15]
    near_miss = sorted(np.where(mine & ~adv)[0], key=lambda t: -margin[t])[:15]
    # each single player-week's effect, scored only for the pods of those 30 teams
    sub = np.unique(M[pod_row[np.r_[near_adv, near_miss].astype(int)]].ravel())
    drop = np.zeros((T, 20, WEEKS))
    gain = np.zeros((T, 20, WEEKS))
    for j in range(20):
        Sj = S[sub].copy()
        Sj[:, j, :] = 0
        drop[sub, j, :] = wk[sub] - week_scores(Sj, P[sub])
        Sj[:, j, :] = np.maximum(S[sub, j, :], E[sub, j, :])
        gain[sub, j, :] = week_scores(Sj, P[sub]) - wk[sub]

    def cell(t, j, k, v):
        return dict(player=kname[KEY[t, j]], pos=kpos[KEY[t, j]], week=int(k + 1), pts=r(S[t, j, k]),
                    exp=r(E[t, j, k]), effect=r(v))

    def team_head(t):
        x = teams.iloc[t]
        return dict(team=x.team_id, pod=x.pod_id, contest=x.contest_short, rank=int(x['rank']),
                    total=r(total[t]), margin=r(margin[t]), xadv=r(100 * x.xadv))

    close_adv = []
    for t in near_adv:
        d = drop[t]
        j, k = np.unravel_index(d.argmax(), d.shape)
        close_adv.append(dict(team_head(t), best=cell(t, j, k, d[j, k]), flips=int((d > margin[t]).sum())))
    close_miss = []
    for t in near_miss:
        need = -margin[t]
        g_ = gain[t]
        j, k = np.unravel_index(g_.argmax(), g_.shape)
        own = cell(t, j, k, g_[j, k])
        # the opponents ahead: would one of their player-weeks, gone, have let you in?
        idx = M[pod_row[t]]
        opp = None
        for o in idx[np.argsort(-total[idx])][:2]:
            if o == t:
                continue
            tt = total.copy()
            d = drop[o]
            oj, ok_ = np.unravel_index(d.argmax(), d.shape)
            tt[o] -= d[oj, ok_]
            flips = bool(advanced_from(tt)[t])
            if opp is None or flips:
                opp = dict(cell(o, oj, ok_, d[oj, ok_]), flips=flips, place=int(teams['rank'].iloc[o]))
                if flips:
                    break
        close_miss.append(dict(team_head(t), own=own, own_flips=bool(own['effect'] > need),
                               own_n=int((g_ > need).sum()), opp=opp))
    edges = list(range(-150, 151, 10))
    mm = margin[mine]
    inr = (mm >= -150) & (mm < 150)
    hist = dict(edges=edges, adv=np.histogram(mm[adv[mine] & inr], edges)[0].tolist(),
                miss=np.histogram(mm[~adv[mine] & inr], edges)[0].tolist(),
                adv_beyond=int((adv[mine] & ~inr).sum()), miss_beyond=int((~adv[mine] & ~inr).sum()))
    by = lambda lo, hi, a: int(((mm >= lo) & (mm < hi) & (adv[mine] == a)).sum())
    close_counts = dict(adv10=by(0, 10, True), adv25=by(0, 25, True), adv50=by(0, 50, True),
                        miss10=by(-10, 0, False), miss25=by(-25, 0, False), miss50=by(-50, 0, False),
                        field_adv10=int(((margin >= 0) & (margin < 10) & adv & field).sum()),
                        field_miss10=int(((margin < 0) & (margin >= -10) & ~adv & field).sum()))

    lap('close calls')
    # ------------------------------------------------------------------ 4. lineup efficiency and zero weeks
    eff_pos = []
    for p, c in POS_CODE.items():
        mp = (P == c)
        a, b = mp & mine[:, None], mp & field[:, None]
        eff_pos.append(dict(pos=p, my_share=r(100 * C[a].sum() / S[a].sum()), field_share=r(100 * C[b].sum() / S[b].sum()),
                            my_counted=r(C[a].sum() / n_my / WEEKS), field_counted=r(C[b].sum() / n_field / WEEKS),
                            my_bench=r((S[a].sum() - C[a].sum()) / n_my / WEEKS),
                            field_bench=r((S[b].sum() - C[b].sum()) / n_field / WEEKS)))
    Z = (S == 0) & (E > 0) & (P[:, :, None] >= 0)
    core = RANK <= CORE
    zc = (Z & core[:, :, None]).sum((1, 2))
    Sf = np.where(Z, E, S)
    tot_f = week_scores(Sf, P).sum(1)
    lost = tot_f - total
    adv_f = advanced_from(tot_f)
    zero = dict(core_zero_my=r(zc[mine].mean()), core_zero_field=r(zc[field].mean()),
                lost_my=r(lost[mine].mean()), lost_field=r(lost[field].mean()),
                adv_if_healthy=int(adv_f[mine].sum()), adv_actual=my_adv,
                gained=int((adv_f & ~adv & mine).sum()), lost_adv=int((~adv_f & adv & mine).sum()))
    # per player on your teams: fill only his zero weeks with his ADP expectation
    p_lost = np.zeros(len(keys))
    p_rescue = np.zeros(len(keys), dtype=int)
    p_hit = np.zeros(len(keys), dtype=int)
    p_zw = np.zeros(len(keys), dtype=int)
    myi = np.where(mine)[0]
    for j in range(20):
        Sj = S[myi].copy()
        Sj[:, j, :] = np.where(Z[myi, j, :], E[myi, j, :], S[myi, j, :])
        tj = week_scores(Sj, P[myi]).sum(1)
        for n_, t in enumerate(myi):
            k = KEY[t, j]
            if k < 0:
                continue
            p_lost[k] += tj[n_] - total[t]
            p_zw[k] = Z[t, j].sum()
            if tj[n_] - total[t] > 0.05:
                p_hit[k] += 1
            if not adv[t] and tj[n_] >= thr[t]:
                p_rescue[k] += 1
    zp = [k for k in range(len(keys)) if hold[k] and p_zw[k] and p_lost[k] > 0]
    zp.sort(key=lambda k: (-p_rescue[k], -p_lost[k]))
    zero_players = [dict(name=kname[k], pos=kpos[k], n=int(hold[k]), zero_weeks=int(p_zw[k]),
                         weeks=[int(w + 1) for w in np.where(Z[myi][KEY[myi] == k][0])[0]] if (KEY[myi] == k).any() else [],
                         hurt=int(p_hit[k]), lost_team=r(p_lost[k] / hold[k]), lost_total=r(p_lost[k], 0),
                         cost=int(p_rescue[k]))
                    for k in zp[:30]]

    lap('efficiency, zero weeks')
    # ------------------------------------------------------------------ 5. QB stacks and week-17 bring-backs
    g = pd.read_csv(os.path.join(NFLVERSE, 'games.csv'))
    g = g[g.season == 2026]
    opp = {}
    for wkno in (15, 16, 17):
        gw = g[g.week == wkno]
        for h, a in zip(gw.home_team, gw.away_team):
            opp.setdefault(h, {})[wkno] = a
            opp.setdefault(a, {})[wkno] = h
    tm = ros.assign(t=ti)
    # per slot: draft-day NFL team (FA / unknown = -1) and ADP, as arrays
    nfl = sorted(t for t in ros.team.dropna().unique() if t != 'FA')
    nix = {t: i for i, t in enumerate(nfl)}
    TM = np.full((T, 20), -1)
    TM[ti, ni] = ros.team.map(nix).fillna(-1).astype(int).values
    ADP = np.full((T, 20), 1e4)
    ADP[ti, ni] = ros.adp.fillna(1e4).values
    is_qb = (P == 0) & (TM >= 0)
    is_pc = (P == 2) | (P == 3)
    same = (TM[:, :, None] == TM[:, None, :]) & (TM[:, :, None] >= 0)
    npc = (same & is_pc[:, None, :]).sum(2)                    # pass catchers sharing each slot's NFL team
    score = np.where(is_qb & (npc > 0), npc * 1e5 - ADP, -1)    # most pieces, then the earlier QB by ADP
    bq = score.argmax(1)
    has = score.max(1) > 0
    n_pieces = np.where(has, npc[np.arange(T), bq], 0)
    qb_team = np.where(has, TM[np.arange(T), bq], -1)
    o17 = np.array([nix.get(opp.get(nfl[q], {}).get(17), -2) if q >= 0 else -2 for q in qb_team])
    bring = has & (TM == o17[:, None]).any(1)
    st = pd.DataFrame(dict(n_pieces=n_pieces, bring=bring,
                           qb=[kname[KEY[t, bq[t]]] if has[t] else None for t in range(T)],
                           qb_team=[nfl[q] if q >= 0 else None for q in qb_team]))
    st['pieces'] = [', '.join(kname[KEY[t, j]] for j in np.where(is_pc[t] & (TM[t] == qb_team[t]))[0]) if has[t] else ''
                    for t in range(T)]
    grp = np.select([st.n_pieces.values == 0, st.n_pieces.values == 1], ['No QB stack', 'QB + 1 pass catcher'], 'QB + 2 or more')
    xadv = teams.xadv.values

    def gsum(mask_group, who):
        m_ = mask_group & who
        return dict(n=int(m_.sum()), adv=int(adv[m_].sum()), rate=r(100 * adv[m_].mean()) if m_.any() else None,
                    xadv=r(100 * xadv[m_].mean()) if m_.any() else None, pts=r(total[m_].mean()) if m_.any() else None)

    groups = []
    for gname in ['No QB stack', 'QB + 1 pass catcher', 'QB + 2 or more']:
        groups.append(dict(key=gname, mine=gsum(grp == gname, mine), field=gsum(grp == gname, field)))
    stacked = st.n_pieces.values > 0
    groups.append(dict(key='Stack + week-17 bring-back', mine=gsum(stacked & st.bring.values, mine),
                       field=gsum(stacked & st.bring.values, field)))
    groups.append(dict(key='Stack, no bring-back', mine=gsum(stacked & ~st.bring.values, mine),
                       field=gsum(stacked & ~st.bring.values, field)))
    sq = st[mine & stacked].assign(adv=adv[mine & stacked], total=total[mine & stacked])
    sf = st[field & stacked].assign(adv=adv[field & stacked])
    fq = sf.groupby('qb').adv.agg(['size', 'mean'])
    by_qb = []
    for qb, gq in sq.groupby('qb'):
        pieces = pd.Series(', '.join(gq.pieces).split(', ')).value_counts()
        by_qb.append(dict(qb=qb, team=gq.qb_team.iloc[0], n=int(len(gq)), adv=int(gq.adv.sum()), rate=r(100 * gq.adv.mean()),
                          pieces=', '.join(f'{p} ({c})' for p, c in pieces.head(3).items()),
                          avg_pieces=r(gq.n_pieces.mean()), bring=int(gq.bring.sum()),
                          o15=opp.get(gq.qb_team.iloc[0], {}).get(15), o16=opp.get(gq.qb_team.iloc[0], {}).get(16),
                          o17=opp.get(gq.qb_team.iloc[0], {}).get(17), alive=int(gq.adv.sum()),
                          field_n=int(fq['size'].get(qb, 0)), field_rate=r(100 * fq['mean'].get(qb)) if qb in fq.index else None))
    by_qb.sort(key=lambda x: -x['n'])

    lap('stacks')
    # ------------------------------------------------------------------ 6. exposure by draft month
    teams['month'] = teams.draft_date.astype(str).str[:7]
    months = sorted(teams.month[mine].dropna().unique())
    months = [m for m in months if m != 'nan']
    mon_n = {m: int((mine & (teams.month.values == m)).sum()) for m in months}
    mon_fn = {m: int((field & (teams.month.values == m)).sum()) for m in months}
    tm = tm.assign(month=teams.month.values[ti], is_f=field[ti], is_m=mine[ti])
    top20 = np.argsort(-hold)[:20]
    exp_month = []
    for k in top20:
        rows_k = tm[tm.key == keys[k]]
        cells, fcells, adps = [], [], []
        for m in months:
            a = rows_k[rows_k.is_m & (rows_k.month == m)]
            b = rows_k[rows_k.is_f & (rows_k.month == m)]
            cells.append(r(100 * len(a) / mon_n[m]) if mon_n[m] else None)
            fcells.append(r(100 * len(b) / mon_fn[m]) if mon_fn[m] else None)
            mm_ = rows_k[rows_k.month == m]
            adps.append(r(mm_.adp.mean()) if len(mm_) else None)
        t_rows = (KEY == k)
        over = (S[t_rows].sum(1) - E[t_rows].sum(1)).mean() if t_rows.any() else None
        exp_month.append(dict(name=kname[k], pos=kpos[k], n=int(hold[k]), exp=r(100 * hold[k] / n_my),
                              rate=r(100 * hold_adv[k] / hold[k]), over=r(over), cells=cells, field=fcells, adp=adps))

    lap('months')
    # ------------------------------------------------------------------ 7. Underdog
    ud = None
    try:
        ud = underdog()
    except (OSError, KeyError, ValueError) as e:
        print('Underdog section skipped:', type(e).__name__, e)

    lap('underdog')
    # ------------------------------------------------------------------ summary facts
    best_w = max(weekly, key=lambda w: w['edge'])
    worst_w = min(weekly, key=lambda w: w['edge'])
    dec = sorted(weekly, key=lambda w: -w['decided'])
    rnd = [s for s in slots if s['my_over'] is not None]
    best_slot = max(rnd, key=lambda s: s['my_over'] - s['field_over'])
    worst_slot = min(rnd, key=lambda s: s['my_over'] - s['field_over'])
    top3 = contrib[:3]
    zp_top = zero_players[:3]
    summary = [
        f"Your teams outscored the field in {sum(w['edge'] > 0 for w in weekly)} of 14 weeks, by {r(np.mean([w['edge'] for w in weekly]))} points a week on average. "
        f"Best week {best_w['week']} ({best_w['edge']:+.1f}), worst week {worst_w['week']} ({worst_w['edge']:+.1f}).",
        f"Week {dec[0]['week']} decided the most: without it you'd have had {dec[0]['decided']} fewer advances ({my_adv - dec[0]['decided']}, not {my_adv}). "
        f"Week {dec[-1]['week']} hurt the most: without it you'd have had {-dec[-1]['decided']} more.",
        f"{comebacks['after_w10']} of your {my_adv} advancers were outside the top 2 after week 10; "
        f"{collapses['after_w10']} teams in the top 2 after week 10 missed.",
        f"Top contributors to your average team: " + ', '.join(f"{c['name']} {c['total']:.1f} pts ({c['share']:.1f}%)" for c in top3) + '.',
        f"{close_counts['adv10']} advances came by under 10 points and {close_counts['miss10']} misses by under 10; "
        f"{close_counts['adv25']} and {close_counts['miss25']} within 25.",
        f"Best draft slot vs the field: your {best_slot['slot']}{'st' if best_slot['slot'] == 1 else 'nd' if best_slot['slot'] == 2 else 'rd' if best_slot['slot'] == 3 else 'th'} player by ADP "
        f"({best_slot['my_over']:+.0f} pts vs ADP, field {best_slot['field_over']:+.0f}); weakest the {worst_slot['slot']}th "
        f"({worst_slot['my_over']:+.0f} vs {worst_slot['field_over']:+.0f}).",
        f"Zero-point weeks cost your average team {zero['lost_my']:.0f} pts (field {zero['lost_field']:.0f}); "
        f"with every team's zero weeks filled at ADP expectation you'd have advanced {zero['adv_if_healthy']} instead of {my_adv}."
        + (f" Costliest: " + ', '.join(f"{z['name']} ({z['cost']} adv.)" for z in zp_top if z['cost']) + '.' if any(z['cost'] for z in zp_top) else ''),
    ]
    sg = {x['key']: x for x in groups}
    if sg['QB + 2 or more']['mine']['n'] and sg['No QB stack']['mine']['n']:
        summary.append(f"QB stacks: {sg['QB + 2 or more']['mine']['rate']}% advanced with 2+ pass catchers ({sg['QB + 2 or more']['mine']['n']} teams), "
                       f"{sg['QB + 1 pass catcher']['mine']['rate']}% with one, {sg['No QB stack']['mine']['rate']}% unstacked "
                       f"(field: {sg['QB + 2 or more']['field']['rate']}%, {sg['QB + 1 pass catcher']['field']['rate']}%, {sg['No QB stack']['field']['rate']}%).")

    stats_through = None
    try:
        w = pd.read_csv(os.path.join(NFLVERSE, 'stats_player_week_2026.csv'), usecols=['week', 'season_type'])
        stats_through = int(w[w.season_type == 'REG'].week.max())
    except (OSError, ValueError):
        pass
    out = dict(
        meta=dict(built=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'), n_my=n_my, n_field=n_field,
                  my_adv=my_adv, field_adv=int(adv[field].sum()), stats_through=stats_through, core=CORE),
        summary=summary,
        weekly=dict(rows=weekly, comebacks=comebacks, collapses=collapses),
        contrib=dict(players=contrib, top25_share=contrib_share_top25),
        slots=slots,
        close=dict(adv=close_adv, miss=close_miss, hist=hist, counts=close_counts),
        eff=dict(pos=eff_pos, zero=zero, players=zero_players),
        stacks=dict(groups=groups, by_qb=by_qb[:40]),
        months=dict(months=months, n=[mon_n[m] for m in months], field_n=[mon_fn[m] for m in months], players=exp_month),
        ud=ud,
    )
    path = os.path.join(DOCS, 'data', 'season.json')
    s = json.dumps(clean(out), separators=(',', ':'))
    for bad in ('entry_id', 'draft_id', 'contest_key', 'userKey', 'user_name', 'username'):
        assert bad not in s, f'{bad} would be published'
    open(path, 'w', encoding='utf-8').write(s)
    print(f'season.json {len(s) / 1e6:.2f} MB')
    for line in summary:
        print(' -', line)


def underdog():
    """Underdog: real round-1 result for the exported teams, weekly scoring, contributors, lineup efficiency.
    Pods vs opponents once the full pods (50+) are in ud_pod_teams."""
    ut = pd.read_parquet(os.path.join(PROC, 'ud_teams.parquet'))
    up = pd.read_parquet(os.path.join(PROC, 'ud_picks.parquet'))
    real_path = os.path.join(PROC, 'ud_real.json')
    adv_set = None
    if os.path.exists(real_path):
        R = json.load(open(real_path, encoding='utf-8'))
        adv_set = set((R.get('r1') or {}).get('adv_entries') or [])
    ut['adv'] = ut.entry.isin(adv_set) if adv_set is not None else np.nan
    n = len(ut)
    wcols = [f'w{k}' for k in range(1, WEEKS + 1)]
    weekly = [dict(week=k, my=r(ut[f'w{k}'].mean()), adv=r(ut.loc[ut.adv == True, f'w{k}'].mean()) if adv_set else None,  # noqa: E712
                   out=r(ut.loc[ut.adv == False, f'w{k}'].mean()) if adv_set else None) for k in range(1, WEEKS + 1)]  # noqa: E712
    up = up.merge(ut[['entry', 'adv']], on='entry', how='left')
    g = up.groupby('key').agg(name=('player', 'first'), pos=('pos', 'first'), team=('team', 'last'), n=('entry', 'size'),
                              adv=('adv', 'sum'), counted=('counted_1_14', 'sum'), pts=('pts_1_14', 'first'))
    g['per_team'] = g.counted / n
    g = g.sort_values('per_team', ascending=False)
    players = [dict(name=x.name, pos=x.pos, team=x.team if isinstance(x.team, str) else '', n=int(x.n), exp=r(100 * x.n / n),
                    adv=int(x.adv) if adv_set else None, rate=r(100 * x.adv / x.n) if adv_set else None,
                    per_team=r(x.per_team, 2), share=r(100 * x.counted / ut[wcols].values.sum(), 2), pts=r(x.pts))
               for x in g.head(25).itertuples()]
    eff = []
    for p in ('QB', 'RB', 'WR', 'TE'):
        a = up[up.pos == p]
        eff.append(dict(pos=p, share=r(100 * a.counted_1_14.sum() / max(a.pts_1_14.sum(), 1e-9)),
                        counted=r(a.counted_1_14.sum() / n / WEEKS), bench=r((a.pts_1_14.sum() - a.counted_1_14.sum()) / n / WEEKS)))
    out = dict(n=n, adv=int(ut.adv.sum()) if adv_set else None, weekly=weekly, players=players, eff=eff, pods=None)
    pt_path = os.path.join(PROC, 'ud_pod_teams.parquet')
    if os.path.exists(pt_path):
        pt = pd.read_parquet(pt_path)
        if pt.pod_id.nunique() >= 50:
            me, opp = pt[pt.is_me], pt[~pt.is_me]
            out['pods'] = dict(n=int(pt.pod_id.nunique()),
                               weekly=[dict(week=k, my=r(me[f'w{k}'].mean()), opp=r(opp[f'w{k}'].mean()),
                                            edge=r(me[f'w{k}'].mean() - opp[f'w{k}'].mean()),
                                            lead=r(100 * (me[f'rank_w{k}'] <= 2).mean()) if f'rank_w{k}' in pt else None)
                                       for k in range(1, WEEKS + 1)])
    return out


if __name__ == '__main__':
    main()
