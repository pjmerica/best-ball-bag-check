"""What a seat in each week-17 final is worth to each of the owner's teams still alive in week 16, from the final's payout
table and how strong the team is for week 17. Writes data/processed/finals_value_w17.json; build/late_weeks.py reads it
for the Week 16 tab's seat values. Run by hand (a few minutes): `py build/finals_value.py`. Re-run after a status
change, a new payout table or a week-16 game ending; without the file the site uses each final's average seat.

Value = the final's average seat x (this team's expected prize / an average finalist's expected prize), both from the
same model, so the model's own bias cancels. Expected prize: each simulation's share q of the likely final field above
the team (a normal on the field's weighted scores), places from Binomial(seats - 1, q), times the payout table.

Field: real rosters from the owner's own draft rooms (other teams that reached week 15), weighted by
  1. the chance their week-15 score got them out of a week-15 pod (tournament's pod size / advancers),
  2. per Underdog tournament, raked so player ownership matches bbmdb's week-16 field for that tournament,
  3. the chance they win week 16 (simulated: the live sweat's week-16 lines, games already final at their ESPN points).
DraftKings uses one pooled field (its finals are not on bbmdb). Week 17: season lines (sweat's formula), a mild matchup
factor (team scoring vs opponent's points allowed), correlation by NFL team and game. Out: anyone without a game since
week 13; missed week 15 only plays in half the simulations; ruled out for week 16 in the owner's status file: plays in
half (no week-17 news yet).
Payout tables: Underdog data/external/ud_payouts/ud_payouts.csv (Final rows with place bands, cumulative totals);
DraftKings data/external/dk_payouts/dk_ladders.csv.

`py build/finals_value.py --sweat [--no-fetch]`: the week-17 sweat, after week 16. Only the finalists in
docs/data/week17.json's preview; week-17 lines from the sportsbook props where the books have one (props_proj.py, the
spread as sweat.py sets it), else the season line above; a player the owner marked hurt in week 16 with no prop yet
plays in half the simulations; the owner's week-17 'out' rows play in none. Keeps every simulation's prize and writes
data/processed/finals_sweat_w17.json (each final's chances, the total's spread, every player's effect on the total
in dollars per +1 SD of his week-17 score); finals_value_w17.json is left as it is (the week-16 seat values).
build/week17_preview.py puts it on the Week 17 tab.

`--sweat --live` (build/live.py's Week 17 pass, through week17_preview.py): the same, during the games. The live read
is {dir}/w17_preview_live.json (ESPN's scoreboard and box scores: each game's state and share left, each player's points
so far). A game final: his points, no spread. A game on: points so far + the pre-kickoff line x share left, spread x
its square root, never below the points so far; he plays if he has a line yet, else as before kickoff. Each player's
line is frozen at his game's kickoff in {dir}/w17_preview_frozen.json (the books take a game's props down once it
starts). `--dir=DIR`: read week17.json and the live files from DIR and write the sweat there (a rehearsal); default
docs/data, data/live and data/processed.
"""
import json
import os
import sys

import numpy as np
import pandas as pd
from scipy.stats import binom, norm

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import NFLVERSE, PROC, POS_CODE, ROOT as REPO, best_ball, load_weekly_2026, norm_name  # noqa: E402
import ladder as lm  # noqa: E402  (expected prize from a payout table, by band)

rng = np.random.default_rng(17)
NS17, NS16 = 20000, 1500
RHO_PASS, RHO_RUN, GAME_SHARE = 0.5, 0.3, 0.3
st_ = pd.read_csv(os.path.join(REPO, 'data', 'external', 'player_status.csv'))
OUT16 = {norm_name(p) for p, s in zip(st_.player, st_.status) if s.strip().lower() == 'out' and True}
_wk = pd.to_numeric(st_.week, errors='coerce')
_st = st_.status.astype(str).str.strip().str.lower()
OWNER_OUT = {norm_name(p) for p in st_.player[(_wk == 17) & (_st == 'out')]}          # the owner's week-17 news
HURT16 = {norm_name(p) for p in st_.player[(_wk == 16) & (_st == 'done') & st_.note.fillna('').str.contains('hurt', case=False)]}
SWEAT = '--sweat' in sys.argv
LIVE = SWEAT and '--live' in sys.argv
DIR = next((a.split('=', 1)[1] for a in sys.argv if a.startswith('--dir=')), None)
PAGE17 = os.path.join(DIR or os.path.join(REPO, 'docs', 'data'), 'week17.json')
LIVE_DIR = DIR or os.path.join(REPO, 'data', 'live')
SWEAT_OUT = os.path.join(DIR or PROC, 'finals_sweat_w17.json')
W16J = json.load(open(os.path.join(REPO, 'docs', 'data', 'week16.json'), encoding='utf-8'))
FINAL16 = {t for g_ in W16J['live']['games'] if g_['state'] == 'final' for t in (g_['away'], g_['home'])}
import glob as _glob
import live as _live  # noqa: E402
_rows = pd.concat([pd.DataFrame(json.load(open(f, encoding='utf-8'))['rows'])
                   for f in _glob.glob(os.path.join(REPO, 'data', 'live', 'w16_*_*.json'))
                   if 'frozen' not in f and json.load(open(f, encoding='utf-8')).get('final_since')], ignore_index=True)

# ------------------------------------------------------------------ player lines
w = load_weekly_2026()
w = w[w.week <= 15]
hist = {k: h.sort_values('week') for k, h in w.groupby('key')}
last_team = w.sort_values('week').groupby('key').team.last()
last_week = w.groupby('key').week.max()
pos_of = w.groupby('key').position.agg(lambda s: s.mode().iat[0])


def season_line(k, site):
    h = hist.get(k)
    if h is None or not len(h):
        return 0.0, 0.0
    x = h[site].values
    m = 0.5 * x.mean() + 0.5 * x[-6:].mean()
    s = max(x.std() if len(x) > 2 else 0.0, 0.45 * m, 2.0 if m > 0 else 0.0)
    return m, s


def p_play17(k):
    if k in OWNER_OUT:
        return 0.0
    lw = last_week.get(k)
    if lw is None or lw <= 13:
        return 0.0
    if k in OUT16:
        return 0.5
    return 0.5 if lw == 14 else 1.0


_known = last_team.to_dict()
_rows['key'] = _live.resolve(_rows, _known)[0]
PTS16 = _live.points_by_key(_rows, _known)[0]          # {key: (dk, ud, team)} in the games final


# matchup factor for week 17
g = pd.read_csv(os.path.join(NFLVERSE, 'games.csv'))
gs = g[(g.season == 2026) & (g.game_type == 'REG') & (g.week <= 15) & g.home_score.notna()]
pts_for = pd.concat([gs.set_index('home_team').home_score, gs.set_index('away_team').away_score]).groupby(level=0).mean()
pts_agst = pd.concat([gs.set_index('home_team').away_score, gs.set_index('away_team').home_score]).groupby(level=0).mean()
g17 = g[(g.season == 2026) & (g.week == 17) & (g.game_type == 'REG')]
opp17, game17 = {}, {}
for i, (a, h) in enumerate(zip(g17.away_team, g17.home_team)):
    opp17[a], opp17[h] = h, a
    game17[a] = game17[h] = i
mult17 = {t: float(np.clip(0.5 * (pts_for[t] + pts_agst[opp17[t]]) / pts_for[t], 0.85, 1.15)) for t in opp17}

# --sweat: the sportsbook props for week 17 (the books' lines already carry the matchup)
PP, PROPS_AT = {}, None
if SWEAT:
    import props_proj  # noqa: E402
    _odds = props_proj.load(fetch='--no-fetch' not in sys.argv)
    if _odds:
        PROPS_AT = _odds.get('lastUpdated')
        _avg = w.assign(any_tds=w.rushing_tds.fillna(0) + w.receiving_tds.fillna(0)).groupby('key').agg(
            pass_yds=('passing_yards', 'mean'), pass_tds=('passing_tds', 'mean'), rush_yds=('rushing_yards', 'mean'),
            rec_yds=('receiving_yards', 'mean'), receptions=('receptions', 'mean'), any_tds=('any_tds', 'mean'))
        PP = props_proj.projections(_odds, {props_proj.matchup_code(a_, h_) for a_, h_ in zip(g17.away_team, g17.home_team)},
                                    _avg.to_dict('index'), pos_of.to_dict())
    print(f'sweat: props {PROPS_AT}, {len(PP)} players with a week-17 line from the books', flush=True)

base16 = {norm_name(p['name']): p for p in W16J['players']}      # the live sweat's lines for the games still to play

# ------------------------------------------------------------------ teams
# Underdog field: other teams in the owner's draft rooms that reached week 15
pods = pd.read_parquet(os.path.join(PROC, 'ud_pods.parquet'))
pt = pd.read_parquet(os.path.join(PROC, 'ud_pod_teams.parquet'))
pk = pd.read_parquet(os.path.join(PROC, 'ud_pod_picks.parquet'))
pt = pt.merge(pods[['pod_id', 'tournament', 'fmt']], on='pod_id')
# Superflex pods have no advance flag in the pipeline: the top 4 of 12 by season total (the Frenchie 3 rule)
sfx = (pt.fmt == 'Superflex') & pt.advanced.isna()
pt.loc[sfx, 'advanced'] = (pt[sfx].groupby('pod_id').total.rank(ascending=False, method='first') <= 4).astype(float)
fld = pt[(~pt.is_me) & (pt.advanced == 1)].copy()
fld = fld[fld.fmt.isin(['Standard', 'Superflex'])]
ros = {tid: list(zip(d.key, d.pos)) for tid, d in pk[pk.team_id.isin(fld.team_id)].groupby('team_id')}
fld = fld[fld.team_id.isin(ros)]
fld['n'] = fld.team_id.map(lambda t: len(ros[t]))

pay = pd.read_csv(os.path.join(REPO, 'data', 'external', 'ud_payouts', 'ud_payouts.csv'))
pay = pay[pay.season.astype(str) == '2026']


def ladders():
    """(site, tournament) -> (prize per place, any band an estimate). Underdog: Final rows with place bands (cumulative
    tournament totals); DraftKings: dk_ladders.csv. A table with a gap or a blank prize is left out."""
    out = {}
    u = pay[(pay['round'] == 'Final') & (pay.prize_basis == 'cumulative')]
    d = pd.read_csv(os.path.join(REPO, 'data', 'external', 'dk_payouts', 'dk_ladders.csv'))
    d = d[(d.season.astype(str) == '2026') & (d['round'] == 'Final')]
    for site, frame, col, src in (('UD', u, 'tournament', 'source_url'), ('DK', d, 'contest', 'source')):
        for t, g_ in frame.groupby(col):
            v = np.full(int(g_.place_to.max()), np.nan)
            for r_ in g_.itertuples():
                v[int(r_.place_from) - 1:int(r_.place_to)] = float(r_.prize) if pd.notna(r_.prize) else np.nan
            if np.isnan(v).any():
                print(f'{site} {t}: payout table has a gap or a blank prize, not used')
                continue
            if site == 'UD':        # only a whole table: its last place is the final's last seat, its total the finalists' pool
                avg = pay[(pay.tournament == t) & (pay['round'] == 'Final') & (pay.prize_basis == 'cumulative_average')]
                if not len(avg) or int(avg.teams_in_round.iloc[0]) != len(v) or abs(v.mean() / float(avg.prize.iloc[0]) - 1) > 0.01:
                    continue
            out[(site, t)] = (v, bool(g_[src].astype(str).str.startswith('estimate').any()))
    return out


LAD = ladders()


def rnd(t, r):
    x = pay[(pay.tournament == t) & (pay['round'] == r)]
    return x.iloc[0] if len(x) else None


# week-15 pod exit: chance a field team's week-15 score got it out of its pod (its tournament's QF pod, else 5 / 1)
def p_out15(frame):
    out = np.zeros(len(frame))
    for t, idx in frame.groupby('tournament').groups.items():
        r = rnd(t, 'QF')
        n, k = (int(r.pod_size), int(r.advance_per_pod)) if r is not None and pd.notna(r.pod_size) else (5, 1)
        sc = frame.loc[idx, 'w15'].values
        allsc = np.sort(frame.w15.values)       # pooled week-15 scores of teams that reached week 15
        q = 1 - np.searchsorted(allsc, sc) / len(allsc)
        out[frame.index.get_indexer(idx)] = binom.cdf(k - 1, n - 1, q)
    return out


fld = fld.reset_index(drop=True)
fld['w15'] = fld.w15.fillna(fld.w15.median())
fld['w_15'] = p_out15(fld)

# the owner's week-16 Underdog teams
R = json.load(open(os.path.join(PROC, 'ud_real_s16.json'), encoding='utf-8'))
W16 = W16J
p16 = {x['pod']: x for x in W16['ud']['teams']}
mine = []
for i, pod in enumerate(R['pods']):
    c = [c for c in pod['cards'] if c.get('sel')][0]
    mine.append(dict(site='UD', code=p16[i]['code'], t=pod['t'], p_reach=p16[i]['p_sim'],
                     roster=[(norm_name(n), p) for n, p, *_ in c['p']],
                     fmt='ud_sf' if 'superflex' in pod['t'].lower() else 'ud'))

# DraftKings: field = other advanced teams from the owner's round-1 pods; the owner's alive lineups
lay = pd.read_parquet(os.path.join(PROC, 'dk_layout.parquet'))
dkt = pd.read_parquet(os.path.join(PROC, 'dk_teams.parquet'))
lay = lay[(lay.slot_order >= 0) & lay.pos.isin(list(POS_CODE))]
dros = {tid: list(zip(d.key, d.pos)) for tid, d in lay.groupby('team_id')}
dfld = dkt[(~dkt.is_me) & dkt.advanced & dkt.team_id.isin(dros)].reset_index(drop=True)
dfld['w15'] = dfld.w15.fillna(dfld.w15.median())
allsc = np.sort(dfld.w15.values)
dfld['w_15'] = (np.searchsorted(allsc, dfld.w15.values) / len(allsc)) ** 11      # won a week-15 group of 12
for x in W16['dk']['teams']:
    mine.append(dict(site='DK', code=x['code'], t=x['contest'], p_reach=x['p_win'], roster=dros[x['code']], fmt='dk'))
if SWEAT:       # only the teams that reached the final
    FIN = {t['code']: t for t in json.load(open(PAGE17, encoding='utf-8'))['preview']['teams']}
    mine = [m for m in mine if m['code'] in FIN]
    print('sweat:', len(mine), 'finalists:', ', '.join(m['code'] for m in mine), flush=True)
SW = {}

# ------------------------------------------------------------------ simulation
keys = sorted({k for r in ros.values() for k, _ in r} | {k for r in dros.values() for k, _ in r}
              | {k for m in mine for k, _ in m['roster']})
ki = {k: i for i, k in enumerate(keys)}
teams_nfl = sorted(set(last_team.values))
pos_arr = np.array([pos_of.get(k, 'WR') for k in keys])
a = np.sqrt(np.where(np.isin(pos_arr, ['QB', 'WR', 'TE']), RHO_PASS, RHO_RUN))
tix = np.array([teams_nfl.index(last_team[k]) if k in last_team else -1 for k in keys])


def draw(ns, M, S, P, use_game, floor=None):
    Zt = rng.standard_normal((ns, len(teams_nfl)))
    if use_game:
        gi = np.array([game17.get(t, -1) for t in teams_nfl])
        Zg = rng.standard_normal((ns, max(gi.max() + 1, 1)))
        Zt = np.where(gi >= 0, np.sqrt(1 - GAME_SHARE) * Zt + np.sqrt(GAME_SHARE) * Zg[:, np.maximum(gi, 0)], Zt)
    e = rng.standard_normal((ns, len(keys)))
    Z = np.where(tix >= 0, a * Zt[:, np.maximum(tix, 0)] + np.sqrt(1 - a ** 2) * e, e)
    X = np.maximum(0 if floor is None else floor, M + S * Z)
    X *= rng.random((ns, len(keys))) < P
    return X.astype(np.float32)


def lines(site, week):
    M, S, P = np.zeros(len(keys)), np.zeros(len(keys)), np.ones(len(keys))
    for k, i in ki.items():
        if week == 16 and k in base16:
            b = base16[k]
            M[i], S[i] = b[f'm_{site}'] + b[f'now_{site}'], b[f's_{site}']
            continue
        if week == 16 and last_team.get(k) in FINAL16:       # his game is final: his ESPN points (none: 0)
            x = PTS16.get(k)
            M[i], S[i], P[i] = ((x[0] if site == 'dk' else x[1]) if x else 0.0), 0.0, 1.0
            continue
        if week == 17 and k in PP and k not in OWNER_OUT:      # --sweat only: the books' line, sweat.py's spread
            x = hist[k][site].values if k in hist else np.zeros(0)
            cv = min(max(x.std() / x.mean(), 0.45), 1.0) if len(x) > 2 and x.mean() > 0 else 0.8
            m = PP[k][f'm_{site}']
            M[i], S[i], P[i] = m, max(cv * m, 1.5), 1.0
            continue
        m, s = season_line(k, site)
        if week == 17:
            t = last_team.get(k)
            f = mult17.get(t, 1.0)
            M[i], S[i], P[i] = m * f, s * f, p_play17(k)
            if SWEAT and k in HURT16:
                P[i] = min(P[i], 0.5)
        else:
            M[i], S[i], P[i] = m, s, (0.0 if k in OUT16 or last_week.get(k, 0) <= 13 else 1.0)
    return M, S, P


LINE0 = {}          # --live: each player's Underdog line from before his game started


def live17(Mu, Su, Pu, Md, Sd, Pd):
    """--live: the week-17 lines as the games stand (in place); returns each player's floor (points so far) per site and
    the counts. A player whose game hasn't started gets his line frozen for when it does."""
    L = json.load(open(os.path.join(LIVE_DIR, 'w17_preview_live.json'), encoding='utf-8'))
    ff = os.path.join(LIVE_DIR, 'w17_preview_frozen.json')
    fz = json.load(open(ff, encoding='utf-8')) if os.path.exists(ff) else {}
    st = {}
    for g_ in L['games']:
        st[g_['away']] = st[g_['home']] = g_
    pts, team = L['pts'], L['team']
    Fu, Fd = np.zeros(len(keys)), np.zeros(len(keys))
    n = dict(final=0, on=0, pre=0, unfrozen=0)
    for k, i in ki.items():        # the line before his game started, for the page
        LINE0[k] = float(Mu[i] * Pu[i]) if k not in fz else float(fz[k][0] * fz[k][2])
    for k, i in ki.items():
        g_ = st.get(team.get(k) or last_team.get(k))
        if g_ is None or g_['state'] == 'pre':
            fz[k] = [float(v) for v in (Mu[i], Su[i], Pu[i], Md[i], Sd[i], Pd[i])]
            LINE0[k] = float(Mu[i] * Pu[i])
            n['pre'] += 1
            continue
        if k not in fz:
            n['unfrozen'] += 1          # started before any pass froze him: his line as it is now
        mu, su, pu, md, sd_, pd_ = fz.get(k) or (Mu[i], Su[i], Pu[i], Md[i], Sd[i], Pd[i])
        x = pts.get(k)                  # [dk, ud] so far, or None: no line in the box score yet
        if g_['state'] == 'final':
            Md[i], Mu[i] = (x[0], x[1]) if x else (0.0, 0.0)
            Sd[i] = Su[i] = 0.0
            Pd[i] = Pu[i] = 1.0
            Fd[i], Fu[i] = Md[i], Mu[i]
            n['final'] += 1
            continue
        left = float(min(max(g_.get('left') if g_.get('left') is not None else 1.0, 0.0), 1.0))
        now_d, now_u = (x[0], x[1]) if x else (0.0, 0.0)
        Md[i], Mu[i] = now_d + md * left, now_u + mu * left
        Sd[i], Su[i] = sd_ * np.sqrt(left), su * np.sqrt(left)
        Pd[i], Pu[i] = (1.0, 1.0) if x else (pd_, pu)
        Fd[i], Fu[i] = now_d, now_u
        n['on'] += 1
    tmp = ff + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f_:
        json.dump(fz, f_)
    os.replace(tmp, ff)
    print(f"live ({L.get('updated')}): {n['final']} players in games final, {n['on']} in games on, {n['pre']} to play"
          + (f", {n['unfrozen']} with no line frozen before kickoff" if n['unfrozen'] else ''), flush=True)
    return Fu, Fd, n


def score(X, rosters, fmt, chunk=60):
    n = max(len(r) for r in rosters)
    idx = np.full((len(rosters), n), -1)
    pos = np.full((len(rosters), n), -1)
    for j, r in enumerate(rosters):
        for s_, (k, p) in enumerate(r):
            idx[j, s_], pos[j, s_] = ki[k], POS_CODE.get(p, -1)
    out = np.zeros((X.shape[0], len(rosters)), dtype=np.float32)
    for a0 in range(0, len(rosters), chunk):
        ii = idx[a0:a0 + chunk]
        S_ = np.where(ii >= 0, X[:, np.maximum(ii, 0)], 0.0)
        out[:, a0:a0 + chunk] = best_ball(S_, pos[a0:a0 + chunk], fmt)
    return out


def tail(F, wts, Xq):
    """per simulation: weighted share of field teams scoring above each query score Xq[s, j]"""
    o = np.argsort(F, axis=1)
    Fs = np.take_along_axis(F, o, 1)
    cw = np.cumsum(wts[o], axis=1)
    cw /= cw[:, -1:]
    out = np.empty(Xq.shape)
    for s in range(F.shape[0]):
        p = np.searchsorted(Fs[s], Xq[s])
        out[s] = 1 - np.where(p > 0, cw[s, np.maximum(p - 1, 0)], 0.0)
    return out


bb = json.load(open(os.path.join(REPO, 'data', 'external', 'bbmdb_players_s16.json'), encoding='utf-8'))['tournaments']


def rake(frame, t, roster_n):
    """IPF weights on the pooled field so player ownership matches bbmdb's week-16 ownership in tournament t"""
    x = bb.get(t)
    w0 = frame.w_15.values.copy() + 1e-9
    if not x:
        return w0, None
    nteams = x['sum_rostered'] / roster_n
    tgt = {norm_name(r['player']): r['rostered_teams'] / nteams for r in x['rows']}
    has = {}
    tids = frame.team_id.values
    for j, tid in enumerate(tids):
        for k, _ in ros[tid]:
            has.setdefault(k, []).append(j)
    use = [k for k, v in tgt.items() if v >= 0.03 and k in has]
    wt = w0.copy()
    for _ in range(40):
        for k in use:
            m = np.zeros(len(wt), bool)
            m[has[k]] = True
            cur = wt[m].sum() / wt.sum()
            t_ = min(max(tgt[k], 0.002), 0.98)
            cur = min(max(cur, 1e-6), 1 - 1e-6)
            wt[m] *= (t_ / cur) ** 0.5
            wt[~m] *= ((1 - t_) / (1 - cur)) ** 0.5
        wt = np.clip(wt / wt.mean(), 0.02, 25)
    err = np.mean([abs(wt[has[k]].sum() / wt.sum() - tgt[k]) for k in use])
    return wt, dict(tgt=tgt, err=err, n_players=len(use), ess=wt.sum() ** 2 / (wt ** 2).sum())


# week 16 (only the field needs it: the owner's own chance to get there is the site's)
M16u, S16u, P16u = lines('ud', 16)
X16 = draw(NS16, M16u, S16u, P16u, use_game=False)
M16d, S16d, P16d = lines('dk', 16)
X16d = draw(NS16, M16d, S16d, P16d, use_game=False)
# week 17
M17u, S17u, P17u = lines('ud', 17)
M17d, S17d, P17d = lines('dk', 17)
FL17u = FL17d = None
LIVE_N = None
if LIVE:
    FL17u, FL17d, LIVE_N = live17(M17u, S17u, P17u, M17d, S17d, P17d)
X17 = draw(NS17, M17u, S17u, P17u, use_game=True, floor=FL17u)
X17d = draw(NS17, M17d, S17d, P17d, use_game=True, floor=FL17d)

results = []
pools, wcache = {}, {}
for m in mine:
    if m['site'] == 'UD':
        sf = m['fmt'] == 'ud_sf'
        n_ro = len(m['roster'])
        frame = fld[(fld.fmt == ('Superflex' if sf else 'Standard')) & (fld.n == n_ro)].reset_index(drop=True)
        pk_ = (m['fmt'], n_ro)
        if len(frame) < 40:
            frame = fld[fld.fmt == ('Superflex' if sf else 'Standard')].reset_index(drop=True)
            pk_ = (m['fmt'], 'any')
        if pk_ not in pools:
            rs = [ros[t] for t in frame.team_id]
            pools[pk_] = (frame, score(X16, rs, m['fmt']), score(X17, rs, m['fmt']))
        frame, F16, F17 = pools[pk_]
        if m['t'] not in wcache:
            wt, info = rake(frame, m['t'], n_ro)
            r16 = rnd(m['t'], 'SF')
            n16, k16 = (int(r16.pod_size), int(r16.advance_per_pod)) if r16 is not None and pd.notna(r16.pod_size) else (5, 1)
            q16 = tail(F16, wt, F16)             # each field team's share of the field above it, per week-16 sim
            pw = binom.cdf(k16 - 1, n16 - 1, q16).mean(0)
            wcache[m['t']] = (wt * pw, info)
        wfin, info = wcache[m['t']]
        fin = rnd(m['t'], 'Final')
        N = int(fin.teams_in_round) if fin is not None and pd.notna(fin.teams_in_round) else None
        r16 = rnd(m['t'], 'SF')
        if N is None and r16 is not None and pd.notna(r16.teams_in_round):
            N = int(round(r16.teams_in_round * r16.advance_per_pod / r16.pod_size))
        mine17 = score(X17, [m['roster']], m['fmt'])[:, 0]
        tgt = info['tgt'] if info else {}
    else:
        if 'DK' not in pools:
            rs = [dros[t] for t in dfld.team_id]
            F16 = score(X16d, rs, 'dk')
            wt = dfld.w_15.values + 1e-9
            pw = ((1 - tail(F16, wt, F16)) ** 11).mean(0)
            pools['DK'] = (dfld, F16, score(X17d, rs, 'dk'))
            wcache['DK'] = (wt * pw, None)
        frame, F16, F17 = pools['DK']
        wfin, info = wcache['DK']
        N = None
        mine17 = score(X17d, [m['roster']], 'dk')[:, 0]
        tgt = {}
        for j, tid in enumerate(frame.team_id):
            for k, _ in dros[tid]:
                tgt[k] = tgt.get(k, 0) + wfin[j]
        tot = wfin.sum()
        tgt = {k: v / tot for k, v in tgt.items()}
    q = tail(F17, wfin, mine17[:, None])[:, 0]        # share of the likely final field above me, per sim
    # smoothed tail: the field's scores in each simulation as a normal with its weighted mean and spread; the same
    # method on the field's own teams gives what an average finalist gets (the fair share), so ratios cancel its bias
    lad, lad_est = LAD.get((m['site'], m['t']), (None, False))
    if lad is not None and N is not None and N != len(lad):
        print(f"{m['code']} {m['t']}: the payout table has {len(lad)} places but the final {N} seats: table used")
    if lad is not None:
        N = None
    Nn = N or (len(lad) if lad is not None else 100)
    ck = m['t'] if m['site'] == 'UD' else ('DK', Nn, m['t'] if lad is not None else '')
    if ('base', ck) not in wcache:
        W = wfin.sum()
        mu = (F17 * wfin).sum(1) / W
        sd = np.sqrt(((F17 - mu[:, None]) ** 2 * wfin).sum(1) / W)
        qf = norm.sf((F17 - mu[:, None]) / sd[:, None])
        p1f = ((1 - qf) ** (Nn - 1)).mean(0)
        t1f = (qf < 0.01).mean(0)
        msite_ = M17u if m['site'] == 'UD' else M17d
        rmap = ros if m['site'] == 'UD' else dros
        tg = tgt
        ownf = np.array([sum(tg.get(k, 0) * msite_[ki[k]] * P17u[ki[k]] for k, _ in rmap[t]) /
                         max(sum(msite_[ki[k]] * P17u[ki[k]] for k, _ in rmap[t]), 1e-9) for t in frame.team_id])
        fev = None
        if lad is not None:
            rng = np.random.default_rng(7)
            js = rng.choice(len(wfin), 400, p=wfin / W)
            fev = float(np.mean([lm.ev(qf[:4000, js[c0:c0 + 50]], lad).mean(0) for c0 in range(0, len(js), 50)]))
        wcache[('base', ck)] = (mu, sd, (p1f * wfin).sum() / W, (t1f * wfin).sum() / W, (ownf * wfin).sum() / W, fev)
    mu, sd, p1_avg, t1_avg, own_avg, fev = wcache[('base', ck)]
    qn = norm.sf((mine17 - mu) / sd)
    fm = (F17 * wfin).sum(1) / wfin.sum()
    field_mean = float(fm.mean())
    field_proj = (F17.mean(0))
    pct_proj = float((wfin * (field_proj < mine17.mean())).sum() / wfin.sum())
    res = dict(site=m['site'], code=m['code'], t=m['t'], p_reach=m['p_reach'], N=N,
               proj=float(mine17.mean()), p90=float(np.percentile(mine17, 90)), p99=float(np.percentile(mine17, 99)),
               field_proj=field_mean, proj_pctile=pct_proj, share_beaten=float(1 - q.mean()),
               p_top1pct=float((q < 0.01).mean()), p_top10pct=float((q < 0.10).mean()))
    res['p_first_n'] = float(((1 - qn) ** (Nn - 1)).mean())
    res['ratio_first'] = res['p_first_n'] / p1_avg
    res['p_top1_n'] = float((qn < 0.01).mean())
    res['ratio_top1'] = res['p_top1_n'] / t1_avg
    res['calib_first_xN'] = p1_avg * Nn
    res['calib_top1'] = t1_avg
    res['own_field'] = own_avg
    res['p_first_fair'] = res['ratio_first'] / Nn
    if lad is not None:
        prize_b, pb = lm.band_probs(qn, lad)
        ev = pb @ prize_b
        res.update(seats=Nn, seat_avg=float(lad.mean()), ev_raw=float(ev.mean()), ev_field=fev, lad_est=lad_est,
                   ev_adj=float(ev.mean() / fev * lad.mean()), p1_raw=float(lm.place_cdf(qn, Nn, 0).mean()),
                   p_top5_raw=float(lm.place_cdf(qn, Nn, min(4, Nn - 1)).mean()),
                   p_bottom_band=float(pb[:, prize_b == prize_b.min()].sum(1).mean()))
        if SWEAT:       # every simulation's prize, scaled as ev_adj is
            SW[m['code']] = dict(ev=ev * lad.mean() / fev, qn=qn, mu=mu, sd=sd, Nn=Nn, lad=lad, t=m['t'],
                                 tids=list(frame.team_id), wfin=wfin, roster=m['roster'])
    if N:
        res['p_first'] = float(((1 - q) ** (N - 1)).mean())
        res['x_fair'] = res['p_first'] * N
        res['p_top10'] = float(binom.cdf(9, N - 1, qn).mean())
    # uniqueness: ownership of my players among the (week-16 bbmdb or weighted DK) field, weighted by week-17 projection
    msite = M17u if m['site'] == 'UD' else M17d
    own = [(k, tgt.get(k, 0.0), msite[ki[k]] * P17u[ki[k]]) for k, _ in m['roster']]
    tw = sum(x[2] for x in own) or 1
    res['own_w'] = sum(o * p for _, o, p in own) / tw
    top = sorted(own, key=lambda x: -x[2])[:8]
    res['top'] = [(k, round(o * 100, 1), round(p, 1)) for k, o, p in top]
    res['lev'] = [(k, round(o * 100, 1), round(p, 1)) for k, o, p in sorted(own, key=lambda x: -x[2]) if p >= 9 and o < 0.08][:5]
    # stacks: QB + same-team pass catchers
    qbs = [k for k, p in m['roster'] if p == 'QB']
    st = []
    for qb in qbs:
        t = last_team.get(qb)
        mates = [k for k, p in m['roster'] if p in ('WR', 'TE') and last_team.get(k) == t]
        bring = [k for k, p in m['roster'] if p in ('WR', 'TE', 'RB') and last_team.get(k) == opp17.get(t)]
        if mates:
            st.append((qb, t, mates, bring))
    res['stacks'] = st
    res['info'] = None if not info else dict(err=round(info['err'] * 100, 2), ess=round(info['ess']), n=info['n_players'])
    results.append(res)
    print(m['site'], m['code'], m['t'], f"reach {m['p_reach']:.3f} proj {res['proj']:.1f} vs field {field_mean:.1f} "
          f"pctile {pct_proj:.2f} | normal: first {res['p_first_n']:.4f} ratio {res['ratio_first']:.2f} top1 {res['p_top1_n']:.3f} ratio {res['ratio_top1']:.2f} "
          f"(calib xN {res['calib_first_xN']:.2f}, top1 {res['calib_top1']:.3f}) own {res['own_w']:.3f} vs {own_avg:.3f} seat {res.get('ev_adj')}", flush=True)

def write_sweat():
    """data/processed/finals_sweat_w17.json from the kept simulations (--sweat)"""
    old = json.load(open(os.path.join(PROC, 'finals_value_w17.json'), encoding='utf-8'))['teams']
    byc = {r['code']: r for r in results}
    rg = np.random.default_rng(1717)
    D, R, V, p1s, teams = np.zeros(NS17), np.zeros(NS17), {}, [], {}
    for code, s in SW.items():
        r, f, N, lad = byc[code], FIN[code], s['Nn'], s['lad']
        scale = lad.mean() / r['ev_field']
        # what the earlier rounds already paid: the seat on the page is the week-16 run's expected prize minus it
        paid = max(old[code]['ev_adj'] - f['seat'], 0.0) if code in old and f.get('seat') is not None else 0.0
        V[code] = s['ev'] - paid
        D += V[code]
        place = 1 + rg.binomial(N - 1, np.clip(s['qn'], 0, 1))         # one place per simulation, for the spread
        R += lad[place - 1] * scale - paid
        p1s.append(lm.place_cdf(s['qn'], N, 0) * r['p_first_fair'] / max(r['p1_raw'], 1e-12))
        prize_b, ends = lm.bands(lad)
        teams[code] = dict(t=s['t'], seats=N, first_prize=float(lad[0]), min_prize=float(lad.min()),
                           ev=round(float(V[code].mean()), 2), paid=round(paid, 2), seat16=f.get('seat'),
                           p_first=r['p_first_fair'], p_top5=r['p_top5_raw'], p_top10=float(lm.place_cdf(s['qn'], N, 9).mean()),
                           p_over_min=float(lm.place_cdf(s['qn'], N, int(np.flatnonzero(lad > lad.min())[-1])).mean()) if (lad > lad.min()).any() else 0.0,
                           places_over_min=int((lad > lad.min()).sum()),
                           proj=r['proj'], p90=r['p90'], p99=r['p99'], field_proj=r['field_proj'],
                           win_score=float(np.median(s['mu'] + s['sd'] * norm.ppf(0.5 ** (1 / (N - 1))))),
                           top10_score=float(np.median(s['mu'] + s['sd'] * norm.isf(10 / N))))
    # each final's field: the weighted share of its likely finalists that have each player
    own = {}
    for s in SW.values():
        Wt, o = s['wfin'].sum(), {}
        for wj, tid in zip(s['wfin'], s['tids']):
            for k, _ in ros[tid]:
                o[k] = o.get(k, 0.0) + wj
        own[s['t']] = {k: v / Wt for k, v in o.items()}
    # each player's own effect, his teammates and game held as simulated (as the Week 16 sweat measures it): one
    # regression of the total on every player your finalists or 1% of a final's field have, slope x his spread
    my_keys = {k for s in SW.values() for k, _ in s['roster']}
    cand = sorted(my_keys | {k for o in own.values() for k, v in o.items() if v >= 0.01})
    cand = [k for k in cand if k in ki and S17u[ki[k]] > 0 and P17u[ki[k]] > 0]
    Xc = X17[:, [ki[k] for k in cand]].astype(np.float64)
    Xc -= Xc.mean(0)
    sx = Xc.std(0)
    sx[sx == 0] = 1.0
    codes = list(V)
    Y = np.stack([D] + [V[c] for c in codes], 1)
    B = np.linalg.lstsq(Xc / sx, Y - Y.mean(0), rcond=None)[0]     # dollars per +1 SD of his week-17 points
    eff = B[:, 0]
    by = {c: B[:, 1 + j] for j, c in enumerate(codes)}
    dn = w.groupby('key').player_display_name.last()
    players = []
    for j, k in enumerate(cand):
        i = ki[k]
        players.append(dict(name=dn.get(k, k), key=k, team=last_team.get(k), pos=pos_of.get(k),
                            mine=[c for c, s in SW.items() if any(k == k_ for k_, _ in s['roster'])],
                            own={t: round(o.get(k, 0.0), 4) for t, o in own.items()},
                            m=round(LINE0.get(k, float(M17u[i] * P17u[i])), 2), sd=round(float(S17u[i]), 2), p_play=round(float(P17u[i]), 2),
                            src='props' if (k in PP and k not in OWNER_OUT) else 'season',
                            eff=round(float(eff[j]), 2), by={c: round(float(b[j]), 2) for c, b in by.items()}))
    players.sort(key=lambda p: -abs(p['eff']))
    any1 = 1 - np.prod([1 - np.clip(p, 0, 1) for p in p1s], axis=0)
    out = dict(built=pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%dT%H:%M:%SZ'), n_sim=NS17, props=PROPS_AT,
               owner_out=sorted(OWNER_OUT), hurt16=sorted(HURT16), teams=teams, live=LIVE_N,
               total=dict(ev=round(float(D.mean()), 2), p_any_first=float(any1.mean()),
                          pct={str(q): round(float(np.percentile(R, q)), 2) for q in (10, 25, 50, 75, 90, 95, 99)},
                          p_over={str(a): float((R >= a).mean()) for a in (500, 1000, 2500, 5000, 10000, 25000)},
                          best=round(float(R.max()), 2)),
               players=players)
    tmp = SWEAT_OUT + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f_:
        json.dump(out, f_, indent=1)
    os.replace(tmp, SWEAT_OUT)
    print('wrote', SWEAT_OUT, f"expected {out['total']['ev']:.2f}, any first {out['total']['p_any_first']:.4f},",
          len(players), 'players')


if SWEAT:
    write_sweat()
    sys.exit(0)

keep = ('site', 't', 'seats', 'seat_avg', 'ev_adj', 'ratio_first', 'p_first_fair', 'p1_raw', 'p_top5_raw', 'proj', 'field_proj', 'lad_est')
out = dict(built=pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%dT%H:%M:%SZ'), n_sim=NS17,
           week16_lines=W16J.get('live_updated') or W16J.get('built'),
           teams={r['code']: {k: (round(r[k], 6) if isinstance(r.get(k), float) else r.get(k)) for k in keep if k in r} for r in results})
tmp = os.path.join(PROC, 'finals_value_w17.json.tmp')      # whole or not at all: live.py may read it mid-write
with open(tmp, 'w', encoding='utf-8') as f:
    json.dump(out, f, indent=1)
os.replace(tmp, os.path.join(PROC, 'finals_value_w17.json'))
print('wrote', os.path.join(PROC, 'finals_value_w17.json'), sum('ev_adj' in r for r in results), 'teams with a payout table')
print('pools:', {str(k): len(v[0]) for k, v in pools.items()}, 'ess:', {k: round(float(v[0].sum() ** 2 / (v[0] ** 2).sum())) for k, v in wcache.items()})
