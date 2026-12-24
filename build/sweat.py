"""Who to sweat in the games still to play this week (week 15, 16 or 17: the round bbmdb serves).

Every finished game's points are fixed (nflverse week stats). Players in the games still to
play get a simulated line: their 2026 points per game, spread by their own week-to-week swings,
correlated within each NFL team (passing game more than running game). Each simulation re-scores
every team's best-ball lineup and re-settles:
  * Underdog: the real week-15 pods read from bbmdb (data/processed/ud_real.json), with each
    pod's advancing slots; your team advances if it finishes inside them.
  * DraftKings: your advanced teams against the other teams that advanced from your round-1 pods
    (the stand-in for the week-15 groups DraftKings does not let us see): P(win the group) = F^11.
    From week 16: your lineups still alive (common.dk_alive: week 16 the week-15 group winners, week 17 the
    round-3 ticket holders from the entry history), each in its real group where the owner has given it
    (data/processed/dk_groups_w{week}.json, dk_groups.py), else against the same stand-in field: a group of 12
    in week 16; in the week-17 final, the final's size from the entry history when it has the row.
A player in a game the books cover but with no props of his own is treated as inactive, unless he is
"questionable": bbmdb has not ruled him out, he played last week (or the week before, if bbmdb lists him), and he
averages Q_MIN_DK DraftKings points or more, and (a quarterback) no other quarterback of his team has props: books
pull a player's props while his status is open (Carnell Tate's ankle in week 16). He keeps his 2026 line and plays in Q_PLAY of the simulations; his effect is him playing
against him sitting.
A player's "sweat" is how much one standard deviation more from him moves your expected advances
(Underdog) and expected group wins (DraftKings), counting every team he is on, yours and the
opponents'. In the week-17 final, one team wins a contest of up to a thousand, so the effect is on the share of
the contest's other teams you finish ahead of instead.
Writes data/processed/sweat.json for week 15 and sweat_w{week}.json after it (the Week 15 tab keeps its own); a
run before the week's first game is also kept as sweat_w{week}_pre.json (what was expected, for the results).
Once every game is final the last sweat file is left as it is.
"""
import glob
import re
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from common import NFLVERSE, POS_CODE, PROC, ROOT, best_ball, dk_alive, dk_round, load_weekly_2026, norm_name  # noqa: E402
import props_proj  # noqa: E402

N_SIM = 6000
RHO_PASS, RHO_RUN = 0.5, 0.3
Q_PLAY = 0.5        # a questionable player (see below) plays in this share of the simulations
Q_MIN_DK = 8.0      # ... if he averages this many DraftKings points (the books post no props for minor players)
GROUP = 12          # a DraftKings round-3 group when the real one isn't on file (past seasons: 12, a few 10)
# the owner's own news, ahead of the books (week,player,status,note; status out or questionable): private, data/ is not published
STATUS = os.path.join(ROOT, 'data', 'external', 'player_status.csv')


def current_week():
    """the round bbmdb serves: the newest ud_real_s{N}.json, else ud_real.json's stage (15)"""
    staged = [int(re.search(r'_s(\d+)\.json$', f).group(1)) for f in glob.glob(os.path.join(PROC, 'ud_real_s*.json'))]
    if staged:
        return max(staged)
    return int(json.load(open(os.path.join(PROC, 'ud_real.json'), encoding='utf-8')).get('stage') or 15)


WEEK = int(next((a.split('=')[1] for a in sys.argv if a.startswith('--week=')), 0)) or current_week()
OUT = os.path.join(PROC, 'sweat.json' if WEEK == 15 else f'sweat_w{WEEK}.json')
PRE = os.path.join(PROC, f'sweat_w{WEEK}_pre.json')
FINAL = WEEK == 17
CHUNK = 40          # Underdog cards scored at a time (a final can hold hundreds)
rng = np.random.default_rng(WEEK)


def ud_source():
    f = os.path.join(PROC, f'ud_real_s{WEEK}.json')
    return f if os.path.exists(f) else os.path.join(PROC, 'ud_real.json')


def dk_groups():
    f = os.path.join(PROC, f'dk_groups_w{WEEK}.json')
    return json.load(open(f, encoding='utf-8'))['groups'] if os.path.exists(f) else {}


def main():
    w = load_weekly_2026()
    g = pd.read_csv(os.path.join(NFLVERSE, 'games.csv'))
    g = g[(g.season == 2026) & (g.week == WEEK) & (g.game_type == 'REG')]
    todo = g[g.home_score.isna()]
    live_teams = set(todo.home_team) | set(todo.away_team)
    games = [f'{a} at {h}' for a, h in zip(todo.away_team, todo.home_team)]
    print('still to play:', games)
    if todo.empty:
        if os.path.exists(OUT) and json.load(open(OUT, encoding='utf-8')).get('players'):
            print(f'every week-{WEEK} game is final: {os.path.basename(OUT)} keeps the last sweat')
            return
        json.dump(dict(games=[], week=WEEK, note='every game of the week is final'),
                  open(OUT, 'w', encoding='utf-8'))
        print('nothing left to sweat this week')
        return
    before_kickoff = len(todo) == len(g)

    last_team = w.sort_values('week').groupby('key').team.last()
    done = w[w.week == WEEK].groupby('key')[['dk', 'ud']].sum()
    hist = w[w.week < WEEK]

    # bbmdb's pods: who is ruled out, and every pending player's position
    R = json.load(open(ud_source(), encoding='utf-8'))
    if int(R.get('stage') or 15) != WEEK:
        assert WEEK > 15, f"bbmdb's pods are week {R.get('stage')}, not {WEEK}"
        print(f'bbmdb has not served week {WEEK} yet: Underdog left out of this run')
        R = dict(pods=[], stage=WEEK, fetched_at=None)
    out_keys, bb_pos = set(), {}
    for pod in R['pods']:
        for c in pod['cards']:
            for nm, pos, pts, used, out, st in c['p']:
                if st == 'pending':
                    bb_pos[norm_name(nm)] = pos
                    if out:
                        out_keys.add(norm_name(nm))

    # pending players: latest team still to play and no line yet this week
    pend = sorted(k for k, t in last_team.items() if t in live_teams and k not in done.index)
    G = dk_groups()
    pos_of = hist.groupby('key').position.agg(lambda s: s.mode().iat[0])
    rows = []
    for k in pend:
        h = hist[hist.key == k]
        pos = bb_pos.get(k) or pos_of.get(k)
        if pos not in POS_CODE:
            continue
        team = last_team.get(k)
        r = dict(key=k, name=h.player_display_name.iloc[-1] if len(h) else k, pos=pos, team=team, games=len(h),
                 out=k in out_keys)
        for site in ('ud', 'dk'):
            x = h[site].values
            recent = x[-6:]
            m = 0.5 * x.mean() + 0.5 * recent.mean() if len(x) else 0.0
            s = max(x.std() if len(x) > 2 else 0.0, 0.45 * m, 2.0 if m > 0 else 0.0)
            r[f'm_{site}'], r[f's_{site}'] = (0.0, 0.0) if r['out'] else (m, s)
        r['src'] = 'out' if r['out'] else 'season'
        rows.append(r)
    P = pd.DataFrame(rows).set_index('key')

    # sportsbook props for the games still to play (FF Starters' method), when the owner's
    # AI_Agent_Work checkout has them; a player with no prop in a game the books cover is inactive
    odds = props_proj.load(fetch='--no-fetch' not in sys.argv)
    if odds:
        avg = hist.assign(any_tds=hist.rushing_tds.fillna(0) + hist.receiving_tds.fillna(0)).groupby('key').agg(
            pass_yds=('passing_yards', 'mean'), pass_tds=('passing_tds', 'mean'), rush_yds=('rushing_yards', 'mean'),
            rec_yds=('receiving_yards', 'mean'), receptions=('receptions', 'mean'), any_tds=('any_tds', 'mean'))
        # the feed spells LA / JAX as LAR / JAC: match games by its codes, and teams to their game exactly
        game_of = {}
        for a_, h_ in zip(todo.away_team, todo.home_team):
            game_of[a_] = game_of[h_] = props_proj.matchup_code(a_, h_)
        matchups = set(game_of.values())
        pp = props_proj.projections(odds, matchups, avg.to_dict('index'), P.pos.to_dict())
        covered = {v['matchup'] for v in pp.values()}
        print(f"props: {odds.get('lastUpdated')}, {len(pp)} players in {sorted(covered)}")
        for k in P.index:
            game = game_of.get(P.team[k]) if game_of.get(P.team[k]) in covered else None
            if k in pp:
                h = hist[hist.key == k]
                for site in ('ud', 'dk'):
                    x = h[site].values
                    cv = min(max(x.std() / x.mean(), 0.45), 1.0) if len(x) > 2 and x.mean() > 0 else 0.8
                    m = pp[k][f'm_{site}']
                    P.loc[k, [f'm_{site}', f's_{site}']] = (0.0, 0.0) if P.out[k] else (m, max(cv * m, 1.5))
                P.loc[k, 'src'] = 'out' if P.out[k] else 'props'
            elif game:
                played = set(hist.week[hist.key == k])
                starter_qb = P.pos[k] == 'QB' and any(P.team.get(j) == P.team[k] and P.pos.get(j) == 'QB' for j in pp)
                if (not P.out[k] and not starter_qb and P.m_dk[k] >= Q_MIN_DK
                        and (WEEK - 1 in played or (WEEK - 2 in played and k in bb_pos))):
                    P.loc[k, 'src'] = 'questionable'      # keeps his 2026 line; plays in Q_PLAY of the simulations
                else:
                    P.loc[k, ['m_ud', 's_ud', 'm_dk', 's_dk']] = 0.0
                    P.loc[k, 'src'] = 'no props (inactive)'
        props_info = dict(updated=odds.get('lastUpdated'), games=sorted(covered),
                          players={P.name[k]: v['stats'] for k, v in pp.items() if k in P.index})
    else:
        props_info = None
    # the owner's news for this week overrides the books and bbmdb: out = 0 in every simulation; questionable = plays in Q_PLAY of them
    if os.path.exists(STATUS):
        st = pd.read_csv(STATUS)
        for nm, s_, note in zip(st.player[st.week == WEEK], st.status[st.week == WEEK].str.strip().str.lower(), st.note[st.week == WEEK]):
            k = norm_name(nm)
            if s_ not in ('out', 'questionable'):
                raise SystemExit(f'{os.path.basename(STATUS)}: status for {nm} must be out or questionable, not {s_!r}')
            if k not in P.index:
                print(f'{os.path.basename(STATUS)}: {nm} has no game left this week (ignored)')
                continue
            if s_ == 'out':
                P.loc[k, ['m_ud', 's_ud', 'm_dk', 's_dk']] = 0.0
                P.loc[k, ['out', 'src']] = (True, 'out (your note)')
            else:
                P.loc[k, 'src'] = 'questionable'
            print(f'{os.path.basename(STATUS)}: {nm} {s_} ({note})')
    nP = len(P)
    # correlated draws: one factor per NFL team
    teams = sorted(set(P.team.dropna()))
    Zt = rng.standard_normal((N_SIM, len(teams)))
    ti = np.array([teams.index(t) if t in teams else -1 for t in P.team])
    a = np.where(P.pos.isin(['QB', 'WR', 'TE']), RHO_PASS, RHO_RUN) ** 0.5
    Z = rng.standard_normal((N_SIM, nP))
    Z = np.where(ti >= 0, a * Zt[:, np.maximum(ti, 0)] + np.sqrt(1 - a ** 2) * Z, Z)
    D = {s: np.maximum(0, P[f'm_{s}'].values + P[f's_{s}'].values * Z) for s in ('ud', 'dk')}
    qidx = np.flatnonzero((P.src == 'questionable').values)
    plays = (rng.random((N_SIM, len(qidx))) < Q_PLAY).astype(float)
    for s_ in D:
        D[s_][:, qidx] *= plays
    if len(qidx):
        print('questionable (plays in', f'{Q_PLAY:.0%}', 'of the simulations):', P.name.iloc[qidx].tolist())
    pidx = {k: i for i, k in enumerate(P.index)}
    X = np.column_stack([np.ones(N_SIM), Z, plays])
    XtX_inv_Xt = np.linalg.solve(X.T @ X, X.T)

    def lever(y):
        """change in y per +1 SD of each player's own line, teammates held fixed (multiple regression); for a
        questionable player, him playing against him sitting"""
        c = XtX_inv_Xt @ y
        e = c[1:1 + nP].copy()
        e[qidx] = c[1 + nP:]
        return e

    # ---------------------------------------------------------------- Underdog pods
    ud_lev = np.zeros(nP)
    ud_exp = np.zeros(N_SIM)       # advances (week 16) or wins (the final)
    pod_rows = []
    for pi_, pod in enumerate(R['pods']):
        cards = pod['cards']
        n = max(len(c['p']) for c in cards)
        base = np.zeros((len(cards), n))
        pos = -np.ones((len(cards), n), dtype=int)
        cols = []           # (card, slot, player index)
        for ci, c in enumerate(cards):
            for j, (nm, ps, pts, used, out, st) in enumerate(c['p']):
                pos[ci, j] = POS_CODE.get(ps, -1)
                if st == 'pending' and norm_name(nm) in pidx:
                    cols.append((ci, j, pidx[norm_name(nm)]))
                else:
                    base[ci, j] = pts
        # Standard or Superflex: the one that reproduces bbmdb's current totals
        now = np.array([c['pts'] for c in cards])
        fmt = min(('ud', 'ud_sf'), key=lambda f: np.abs(best_ball(base, pos, f) - now).sum())
        fin = np.zeros((N_SIM, len(cards)))
        for a0 in range(0, len(cards), CHUNK):
            S = np.repeat(base[None, a0:a0 + CHUNK], N_SIM, 0)
            for ci, j, pi in cols:
                if a0 <= ci < a0 + CHUNK:
                    S[:, ci - a0, j] = D['ud'][:, pi]
            fin[:, a0:a0 + CHUNK] = best_ball(S, pos[a0:a0 + CHUNK], fmt)
        fin += rng.uniform(0, 1e-6, (N_SIM, len(cards)))
        k = max(int(round(sum(c['adv'] or 0 for c in cards) / 100)), 1)
        sel = [i for i, c in enumerate(cards) if c.get('sel')][0]
        above = (fin > fin[:, [sel]]).sum(1)
        adv = (above < k).astype(float)
        share = 1 - above / max(len(cards) - 1, 1)
        lv = lever(share if FINAL else adv)
        ud_lev += lv
        ud_exp += adv
        mine = {P.index[pi] for ci, j, pi in cols if ci == sel}
        top = np.argsort(-np.abs(lv))[:3]
        pod_rows.append(dict(pod=pi_, t=pod['t'], k=k, p_adv=round(adv.mean(), 4), bbmdb_adv=round((cards[sel]['adv'] or 0) / 100, 4),
                             size=len(cards), exp_place=round(float(above.mean()) + 1, 1), share=round(float(share.mean()), 3),
                             pts=cards[sel]['pts'], line=float(np.sort(now)[::-1][k - 1]) if k <= len(now) else None,
                             my_pending=sorted(P.name[m] for m in mine),
                             sweat=[(P.name.iloc[i], round(float(lv[i]), 3)) for i in top if abs(lv[i]) > 0.005]))

    # ---------------------------------------------------------------- DraftKings advanced teams
    lay = pd.read_parquet(os.path.join(PROC, 'dk_layout.parquet'))
    dkt = pd.read_parquet(os.path.join(PROC, 'dk_teams.parquet'))
    adv_ids = set(dkt.team_id[dkt.advanced])
    me_ids = set(dkt.team_id[dkt.advanced & dkt.is_me])
    L = lay[lay.team_id.isin(adv_ids) & (lay.slot_order >= 0) & lay.pos.isin(list(POS_CODE))]

    def dk_sim(keys, pos_list):
        """DraftKings best ball this week for one roster, per simulation"""
        pos = np.array([POS_CODE.get(p, -1) for p in pos_list])
        base = np.array([done.dk.get(k, 0.0) for k in keys])
        pc = [(j, pidx[k]) for j, k in enumerate(keys) if k in pidx]
        if not pc:
            return np.full(N_SIM, best_ball(base, pos, 'dk'))
        S = np.repeat(base[None], N_SIM, 0)
        for j, pi in pc:
            S[:, j] = D['dk'][:, pi]
        return best_ball(S, pos, 'dk')

    dk_rows = []
    if WEEK == 15:
        fins, ids = [], []
        dk_my_pending = {}
        for tid, t in L.groupby('team_id'):
            keys = t.key.tolist()
            pos = t.pos.map(POS_CODE).values
            base = np.array([done.dk.get(k, 0.0) for k in keys])
            pc = [(j, pidx[k]) for j, k in enumerate(keys) if k in pidx]
            if pc:
                S = np.repeat(base[None], N_SIM, 0)
                for j, pi in pc:
                    S[:, j] = D['dk'][:, pi]
                fins.append(best_ball(S, pos, 'dk'))
            else:
                fins.append(np.full(N_SIM, best_ball(base, pos, 'dk')))
            ids.append(tid)
            if tid in me_ids:
                dk_my_pending[tid] = [P.name[k] for k in keys if k in pidx]
        F = np.array(fins).T + rng.uniform(0, 1e-6, (N_SIM, len(ids)))
        mine = np.array([i in me_ids for i in ids])
        field = np.sort(F[:, ~mine], axis=1)
        my = F[:, mine]
        cdf = np.array([np.searchsorted(field[s], my[s]) for s in range(N_SIM)]) / field.shape[1]
        win = cdf ** 11
        dk_exp = win.sum(1)
        dk_lev = lever(dk_exp)
        my_keys_dk = L[L.team_id.isin(me_ids)].key.value_counts()
        fld_keys_dk = L[~L.team_id.isin(me_ids)].key.value_counts()
        n_dk_mine = int(mine.sum())
    else:
        alive = dk_alive(WEEK) or []
        r4 = dk_round(4) if FINAL else None
        final_size = dict(zip(r4.team_id, r4.group_size)) if r4 is not None else {}
        # the stand-in field: every other team that reached week 15 from your round-1 pods
        fld_ids = sorted(adv_ids - me_ids)
        field = np.sort(np.array([dk_sim(t.key.tolist(), t.pos.tolist()) for _, t in L[L.team_id.isin(fld_ids)].groupby('team_id')]).T, axis=1)
        dk_exp = np.zeros(N_SIM)       # group wins (week 16) or final wins
        dk_y = np.zeros(N_SIM)         # what the effects are measured on: group wins, or in the final the share beaten
        my_cnt, fld_cnt = {}, {}
        for a in alive:
            t = lay[(lay.team_id == a['code']) & (lay.slot_order >= 0) & lay.pos.isin(list(POS_CODE))]
            mine_f = dk_sim(t.key.tolist(), t.pos.tolist())
            for k in t.key:
                my_cnt[k] = my_cnt.get(k, 0) + 1
            g = G.get(a['code'])
            exp_place, card_rows = None, None
            if g:
                opp = [dk_sim([norm_name(n) for n, _ in c['p']], [p for _, p in c['p']]) for c in g['cards'] if not c['me']]
                O = np.array(opp).T + rng.uniform(0, 1e-6, (N_SIM, len(opp)))
                above = (O > mine_f[:, None]).sum(1)
                if len(g['cards']) <= 30:      # each card's projection and chance to finish first, in the file's order
                    allc, oi = [], 0
                    for c in g['cards']:
                        allc.append(mine_f if c['me'] else O[:, oi])
                        oi += 0 if c['me'] else 1
                    A = np.array(allc).T
                    first = np.bincount(A.argmax(1), minlength=A.shape[1]) / N_SIM
                    card_rows = [dict(proj=round(float(A[:, j].mean()), 1), p_first=round(float(first[j]), 4)) for j in range(A.shape[1])]
                win = (above < g.get('k', 1)).astype(float)
                share = 1 - above / max(len(opp), 1)
                exp_place = round(float(above.mean()) + 1, 1)
                for c in g['cards']:
                    if not c['me']:
                        for n, _ in c['p']:
                            fld_cnt[norm_name(n)] = fld_cnt.get(norm_name(n), 0) + 1
                src, size, k_ = ('the final' if FINAL else 'your group'), len(g['cards']), g.get('k', 1)
            else:
                cdf = np.array([np.searchsorted(field[s_], mine_f[s_]) for s_ in range(N_SIM)]) / field.shape[1]
                share = cdf
                size = final_size.get(a['code']) if FINAL else GROUP
                win = cdf ** (size - 1) if size else np.zeros(N_SIM)
                if size:
                    exp_place = round(float(1 + (size - 1) * (1 - cdf.mean())), 1)
                src, k_ = 'stand-in', 1
            y = share if FINAL else win
            dk_exp += win
            dk_y += y
            lv = lever(y)
            top = np.argsort(-np.abs(lv))[:3]
            dk_rows.append(dict(code=a['code'], contest=a['contest'], prev_place=a['prev_place'], prev_size=a['prev_size'],
                                src=src, size=size, k=k_, p_win=round(float(win.mean()), 4) if size else None,
                                share=round(float(share.mean()), 3), exp_place=exp_place, cards=card_rows,
                                proj=round(float(mine_f.mean()), 1),
                                my_pending=sorted(P.name[k] for k in t.key if k in pidx),
                                sweat=[(P.name.iloc[i], round(float(lv[i]), 3)) for i in top if abs(lv[i]) > 0.005]))
        if not G:   # stand-in counts: the field's rosters
            for k, n in L[L.team_id.isin(fld_ids)].key.value_counts().items():
                fld_cnt[k] = int(n)
        dk_lev = lever(dk_y)
        my_keys_dk, fld_keys_dk = pd.Series(my_cnt, dtype=int), pd.Series(fld_cnt, dtype=int)
        n_dk_mine = len(alive)

    # ---------------------------------------------------------------- report
    n_ud_mine = {k: 0 for k in P.index}
    n_ud_opp = dict(n_ud_mine)
    for pod in R['pods']:
        for c in pod['cards']:
            for nm, *_ , st in c['p']:
                kk = norm_name(nm)
                if st == 'pending' and kk in n_ud_mine:
                    if c.get('sel'):
                        n_ud_mine[kk] += 1
                    else:
                        n_ud_opp[kk] += 1
    out = P[['name', 'pos', 'team', 'out', 'src', 'm_ud', 's_ud', 'm_dk', 's_dk']].copy()
    out['ud_lev'] = ud_lev
    out['dk_lev'] = dk_lev
    out['ud_mine'] = [n_ud_mine[k] for k in P.index]
    out['ud_opp'] = [n_ud_opp[k] for k in P.index]
    out['dk_mine'] = [int(my_keys_dk.get(k, 0)) for k in P.index]
    out['dk_field'] = [int(fld_keys_dk.get(k, 0)) for k in P.index]
    out['total'] = out.ud_lev + out.dk_lev
    out = out[(out.ud_mine + out.ud_opp + out.dk_mine + out.dk_field) > 0].sort_values('total', key=abs, ascending=False)
    print(f'\nUnderdog: {len(R["pods"])} alive teams, expected to advance {ud_exp.mean():.1f} '
          f'(10-90%: {np.percentile(ud_exp, 10):.0f}-{np.percentile(ud_exp, 90):.0f}); '
          f'bbmdb says {sum(c["adv"] or 0 for p in R["pods"] for c in p["cards"] if c.get("sel")) / 100:.1f}')
    print(f'DraftKings: {n_dk_mine} teams, expected group wins {dk_exp.mean():.2f} '
          f'(10-90%: {np.percentile(dk_exp, 10):.1f}-{np.percentile(dk_exp, 90):.1f})')
    pd.set_option('display.width', 200)
    print(out.head(25).round(3).to_string())
    pr = pd.DataFrame(pod_rows, columns=None if pod_rows else ['pod', 'p_adv'])
    pr['swing'] = pr.p_adv * (1 - pr.p_adv)
    print(pr.sort_values('swing', ascending=False).head(20).drop(columns='swing').to_string())
    res = dict(games=games, week=WEEK, final_round=FINAL, n_sim=N_SIM, props=props_info,
                   built=pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%dT%H:%M:%SZ'), bbmdb_fetched=R.get('fetched_at'), ud_expected=round(float(ud_exp.mean()), 2),
                   ud_p10=float(np.percentile(ud_exp, 10)), ud_p90=float(np.percentile(ud_exp, 90)),
                   dk_expected=round(float(dk_exp.mean()), 3), dk_p10=float(np.percentile(dk_exp, 10)),
                   dk_p90=float(np.percentile(dk_exp, 90)),
                   players=out.reset_index(drop=True).round(4).to_dict('records'),
                   ud_pods=pr.drop(columns='swing').to_dict('records'), dk_teams=dk_rows, dk_groups_on_file=len(G))
    for f in [OUT] + ([PRE] if before_kickoff else []):
        json.dump(res, open(f, 'w', encoding='utf-8'), indent=1, default=str)
    if before_kickoff:
        print(f'no week-{WEEK} game has started: also kept as {os.path.basename(PRE)} (what was expected, for the results)')
    if dk_rows:
        print(pd.DataFrame(dk_rows).drop(columns=['sweat', 'my_pending']).to_string())


if __name__ == '__main__':
    main()
