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

A game counts as played once nflverse's weekly stats file has it. During the games, build/live.py calls
main(live=...) with ESPN's live state: a final game's points are fixed, a player in a game in progress has his points
so far plus his projection times the share of the game left (spread times its square root; DraftKings' yardage bonuses he has not reached are drawn from his yards so far, live_dk_bonus), and the result carries
`live` (the games, everyone's points so far) for late_weeks.py. A game in progress keeps the projections of the last
pass before its kickoff (live['frozen']). Once his game is on, a player with a line plays: a questionable one is no
longer a coin flip, and one counted out (no props, bbmdb, your note) gets his 2026 line for the rest of the game; a
questionable one with no line by halftime is counted out.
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
SEED = None         # the simulations' seed (None: the week, so every call draws the same); a script may set it for more draws
EFFECTS = True      # False: skip each player's effect (a count-only run, many times faster)
KEEP = None         # a dict to fill with each team's result in every simulation: ud {pod: advanced}, dk {team: win}
RHO_PASS, RHO_RUN = 0.5, 0.3
Q_PLAY = 0.5        # a questionable player (see below) plays in this share of the simulations
Q_MIN_DK = 8.0      # ... if he averages this many DraftKings points (the books post no props for minor players)
GROUP = 12          # a DraftKings round-3 group when the real one isn't on file (past seasons: 12, a few 10)
SPREAD_EXP = 0.5    # in a game in progress, a player's spread is his full-game spread times (share left) ** this
# the owner's own news, ahead of the books (week,player,status,note; status out, questionable, done (hurt in a game in
# progress: his points so far are his final score) or "team ATL" for a player who changed teams and has not played for
# the new one yet): private, data/ is not published
STATUS = os.path.join(ROOT, 'data', 'external', 'player_status.csv')


def owner_status():
    """this week's rows of the owner's status file: (player, status lower-cased, note)"""
    if not os.path.exists(STATUS):
        return []
    st = pd.read_csv(STATUS)
    st = st[st.week == WEEK]
    return list(zip(st.player, st.status.str.strip().str.lower(), st.note))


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


_EARLIER = {}


def lineup(title, bb, pos, now):
    """Standard or Superflex: the one that reproduces bbmdb's current totals; while they can't tell (every card at 0
    before kickoff), the one that reproduced the same tournament's week-15 pods, else the title ('but Superflex')"""
    err = {f: np.abs(best_ball(bb, pos, f) - now).sum() for f in ('ud', 'ud_sf')}
    if err['ud'] != err['ud_sf']:
        return min(err, key=err.get)
    if not _EARLIER:
        for f in ('ud_week15_final.json', 'ud_real.json'):
            path = os.path.join(PROC, f)
            if os.path.exists(path):
                for pod in json.load(open(path, encoding='utf-8'))['pods']:
                    v = np.array([[x[2] for x in c['p']] for c in pod['cards']], dtype=float)
                    ps = np.array([[POS_CODE.get(x[1], -1) for x in c['p']] for c in pod['cards']])
                    tot = np.array([c['pts'] for c in pod['cards']])
                    e = {f_: np.abs(best_ball(v, ps, f_) - tot).sum() for f_ in ('ud', 'ud_sf')}
                    if e['ud'] != e['ud_sf']:
                        _EARLIER.setdefault(pod['t'], min(e, key=e.get))
                break
        _EARLIER.setdefault(None, None)
    return _EARLIER.get(title) or ('ud_sf' if 'superflex' in title.lower() else 'ud')


def dk_groups():
    f = os.path.join(PROC, f'dk_groups_w{WEEK}.json')
    return json.load(open(f, encoding='utf-8'))['groups'] if os.path.exists(f) else {}


def live_state(live, w, g):
    """ESPN's live state (build/live.py) against nflverse: {team: game dict}, the games still to play (not final, nflverse
    has no stats), and the ESPN lines nflverse does not have yet: {key: dk, ud, team}"""
    state = {}
    for x in (live or {}).get('games', []):
        state[x['away']] = state[x['home']] = x
    have = set(w.game_id[w.week == WEEK])           # games whose stats nflverse has: those stay the source
    played = [gid in have or (state.get(h) or {}).get('state') == 'final' for gid, h in zip(g.game_id, g.home_team)]
    todo = g[~np.array(played, dtype=bool)]
    nfl_teams = set(w.team[w.week == WEEK])
    lp = pd.DataFrame.from_dict((live or {}).get('pts', {}), orient='index', columns=['dk', 'ud', 'team'])
    lp = lp[~lp.team.isin(nfl_teams) & lp.team.map(lambda t: (state.get(t) or {}).get('state') in ('in', 'final'))]
    return state, todo, lp


BONUS_IDX = {'pass_yds': (0, 300), 'rush_yds': (1, 100), 'rec_yds': (2, 100)}   # live['yds'] order: pass, rush, rec


def live_dk_bonus(P, left, Z, D, yds):
    """DraftKings' +3 yardage bonuses for a player in a game in progress. Before kickoff his DraftKings line carries the
    expected bonuses (P.bonus, props_proj); during the game that share of it is taken out and each bonus he has not
    reached yet is drawn instead: his yards so far (yds: key -> [pass, rush, rec], build/live.py) plus the rest of his
    yardage line (P.yd: [line, spread], scaled like his points: line x share left, spread x share left ** SPREAD_EXP),
    with his own draw Z, so the bonus comes with his big games. A bonus already reached is in his points so far.
    Changes D['dk'] in place; returns the expected bonus still to come minus the share taken out, per player (for the
    projection the page shows)."""
    adj = np.zeros(len(P))
    for i, k in enumerate(P.index):
        yd = P.yd.iat[i]
        if left[i] >= 1 or not isinstance(yd, dict) or k not in yds or P.m_dk.iat[i] <= 0:
            continue
        cur, b = yds[k], np.zeros(Z.shape[0])
        for s, (j, thr) in BONUS_IDX.items():
            if s in yd and (cur[j] or 0) < thr:
                line, sd = yd[s]
                b += 3 * ((cur[j] or 0) + line * left[i] + sd * left[i] ** SPREAD_EXP * Z[:, i] >= thr)
        base = P.m_dk.iat[i] - P.bonus.iat[i]
        D['dk'][:, i] = np.maximum(0, base * left[i] + P.s_dk.iat[i] * left[i] ** SPREAD_EXP * Z[:, i]) + b
        adj[i] = b.mean() - P.bonus.iat[i] * left[i]
    return adj


# ---------------------------------------------------------------- each player's effect, exact
# A player's effect is the mean change in an outcome (advances, group wins, or in the final the share of teams
# beaten) when HIS score alone is one SD (of what is left) higher in every simulation, everyone else's draw unchanged;
# a questionable player's is him playing (at his own draw) against him sitting. Worked out on the same simulations,
# so a player on your roster and on no opponent's can never come out below 0 (more points never lower your place),
# and the other way round. (Until 2026-12-27 it was a regression slope over the simulations, which compared the
# simulations where a player happened to score more with the rest: 18% of the effects had a sign that is impossible,
# Raridon -0.0002 from the 4 of 6,000 simulations his team won, and the big ones came out a quarter to a third small,
# since in best ball a player's extra points count most once he is in the lineup.)

def roster_variants(S, pos, slots, fmt, hi, lo, q):
    """one roster's best-ball score with each of its players still to play changed alone, in every simulation:
    {player: [score with him 1 SD higher (questionable: playing), score with him sitting (questionable only) or
    None]}. S: [N_SIM, n] the roster's points as simulated; slots: [(slot, player index)]; hi: [N_SIM, players]
    the higher scores; lo: [players] a questionable player's points sitting; q: the questionable players."""
    V, keys = [], []
    for j, pi in slots:
        v = S.copy()
        v[:, j] = hi[:, pi]
        V.append(v)
        keys.append((pi, 0))
        if pi in q:
            v = S.copy()
            v[:, j] = lo[pi]
            V.append(v)
            keys.append((pi, 1))
    out = {}
    if V:
        B = best_ball(np.stack(V, 1), pos, fmt)
        for c, (pi, w) in enumerate(keys):
            out.setdefault(pi, [None, None])[w] = B[:, c]
    return out


def exact_effects(y_of, F, var, ref, n_players, q):
    """each player's effect on y = y_of(scores): F: [N_SIM, cards] the cards' scores as simulated (tie-break noise
    included); var: {card: roster_variants(...)}; ref: {card: the score its variants are measured from (F[:, card]
    without the noise)}."""
    e = np.zeros(n_players)
    y0 = y_of(F)
    for pi in sorted({p for v in var.values() for p in v}):
        ys = []
        for w in (0, 1):
            if w == 1 and pi not in q:
                ys.append(y0)
                continue
            F2 = F.copy()
            for ci, v in var.items():
                if pi in v:
                    F2[:, ci] = v[pi][w] + (F[:, ci] - ref[ci])
            ys.append(y_of(F2))
        e[pi] = float((ys[0] - ys[1]).mean())
    return e


def exact_effects_vs_field(Fm, Ff, vm, vf, rm, rf, y_cnt, n_players, q):
    """exact_effects for your teams against one field: y = y_cnt(counts [N_SIM, your teams] of field teams below
    each of yours). Fm, Ff: [N_SIM, teams] scores as simulated; vm, vf: {team column: roster_variants(...)}; rm, rf:
    what each team's variants are measured from. A changed score moves a count only where it crosses: your team's
    count is taken again against the field as simulated, and each changed field team adds or takes one off where it
    moves past yours."""
    def below(x):
        return (Ff < x[:, None]).sum(1)
    c0 = np.stack([below(Fm[:, t]) for t in range(Fm.shape[1])], 1)
    y0 = y_cnt(c0)
    e = np.zeros(n_players)
    for pi in sorted({p for v in (*vm.values(), *vf.values()) for p in v}):
        ys = []
        for w in (0, 1):
            if w == 1 and pi not in q:
                ys.append(y0)
                continue
            M, c = Fm.copy(), c0.copy()
            for t, v in vm.items():
                if pi in v:
                    M[:, t] = v[pi][w] + (Fm[:, t] - rm[t])
                    c[:, t] = below(M[:, t])
            for f, v in vf.items():
                if pi in v:
                    new = v[pi][w] + (Ff[:, f] - rf[f])
                    c += (new[:, None] < M).astype(int) - (Ff[:, [f]] < M).astype(int)
            ys.append(y_cnt(c))
        e[pi] = float((ys[0] - ys[1]).mean())
    return e


def main(live=None, out=None):
    """live: build/live.py's dict(updated, source, games=[...], pts={key: (dk, ud, team)}) or None (nflverse only).
    out: write here instead of sweat_w{week}.json (and never the before-kickoff copy)."""
    global rng
    rng = np.random.default_rng(WEEK if SEED is None else SEED)   # the same draws on every call (live.py runs it again and again)
    out_path = out or OUT
    w = load_weekly_2026()
    g = pd.read_csv(os.path.join(NFLVERSE, 'games.csv'))
    g = g[(g.season == 2026) & (g.week == WEEK) & (g.game_type == 'REG')]
    state, todo, lp = live_state(live, w, g)
    live_teams = set(todo.home_team) | set(todo.away_team)
    games = [f'{a} at {h}' for a, h in zip(todo.away_team, todo.home_team)]
    print('still to play:', games)
    if todo.empty and live is None:
        if os.path.exists(out_path) and any(json.load(open(out_path, encoding='utf-8')).get(f) for f in ('players', 'live')):
            print(f'every week-{WEEK} game is final: {os.path.basename(out_path)} keeps the last sweat')
            return
        json.dump(dict(games=[], week=WEEK, note='every game of the week is final'),
                  open(out_path, 'w', encoding='utf-8'))
        print('nothing left to sweat this week')
        return
    first_kick = pd.to_datetime(g.gameday + ' ' + g.gametime).min().tz_localize('America/New_York')
    before_kickoff = (len(todo) == len(g) and out is None and pd.Timestamp.now(tz='UTC') < first_kick
                      and all(x['state'] == 'pre' for x in state.values()))

    last_team = w.sort_values('week').groupby('key').team.last()
    done = w[w.week == WEEK].groupby('key')[['dk', 'ud']].sum()
    fixed = set(done.index)          # players whose game is over: their points are fixed
    if len(lp):
        # ESPN's lines until nflverse has the game: final ones fixed, in-progress ones are points so far; ESPN knows
        # each player's team this week
        last_team = pd.concat([last_team[~last_team.index.isin(lp.index)], lp.team])
        fixed |= set(lp.index[lp.team.map(lambda t: state[t]['state'] == 'final')])
        done = pd.concat([done, lp[['dk', 'ud']].astype(float)]).groupby(level=0).sum()
    # the owner's team moves (status "team ATL"): a player who changed teams and has not played for the new one yet
    # still has his old team in nflverse; ESPN's box score wins once he has a line this week
    nfl_codes = set(g.home_team) | set(g.away_team) | set(w.team.dropna())
    for nm, s_, _ in owner_status():
        if s_.startswith('team '):
            t_ = s_.split()[1].upper()
            if t_ not in nfl_codes:
                raise SystemExit(f'{os.path.basename(STATUS)}: {nm}: {t_!r} is not an NFL team code (nflverse codes, e.g. ATL, LA, JAX)')
            k = norm_name(nm)
            if k not in lp.index:
                print(f'{os.path.basename(STATUS)}: {nm} on {t_} (was {last_team.get(k)})')
                last_team[k] = t_
    hist = w[w.week < WEEK]
    hist_by = dict(tuple(hist.groupby('key', sort=False)))
    no_hist = hist.iloc[:0]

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

    # pending players: latest team still to play and no final line yet this week
    pend = sorted(k for k, t in last_team.items() if t in live_teams and k not in fixed)
    G = dk_groups()
    pos_of = hist.groupby('key').position.agg(lambda s: s.mode().iat[0])
    rows, season_line = [], {}      # season_line: each player's 2026 line, for one the live box score shows playing
    for k in pend:
        h = hist_by.get(k, no_hist)
        pos = bb_pos.get(k) or pos_of.get(k)
        if pos not in POS_CODE:
            continue
        team = last_team.get(k)
        r = dict(key=k, name=h.player_display_name.iloc[-1] if len(h) else k, pos=pos, team=team, games=len(h),
                 out=k in out_keys, bonus=0.0, yd=None)
        for site in ('ud', 'dk'):
            x = h[site].values
            recent = x[-6:]
            m = 0.5 * x.mean() + 0.5 * recent.mean() if len(x) else 0.0
            s = max(x.std() if len(x) > 2 else 0.0, 0.45 * m, 2.0 if m > 0 else 0.0)
            r[f'm_{site}'], r[f's_{site}'] = (0.0, 0.0) if r['out'] else (m, s)
            season_line[k] = season_line.get(k, {}) | {f'm_{site}': m, f's_{site}': s}
        r['src'] = 'out' if r['out'] else 'season'
        rows.append(r)
    row_of = {r['key']: r for r in rows}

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
        pp = props_proj.projections(odds, matchups, avg.to_dict('index'), {r['key']: r['pos'] for r in rows})
        covered = {v['matchup'] for v in pp.values()}
        print(f"props: {odds.get('lastUpdated')}, {len(pp)} players in {sorted(covered)}")
        for r in rows:       # a line in another game: he changed teams (nflverse still has his old one)
            if r['key'] in pp and pp[r['key']]['matchup'] != game_of.get(r['team']):
                print(f"TEAM CHECK: the books put {r['name']} in {pp[r['key']]['matchup']}, not {r['team']}'s game: "
                      f"add a row '{WEEK},{r['name']},team XXX,...' to {os.path.basename(STATUS)}")
        qb_teams = {row_of[j]['team'] for j in pp if j in row_of and row_of[j]['pos'] == 'QB'}
        for r in rows:
            k = r['key']
            game = game_of.get(r['team']) if game_of.get(r['team']) in covered else None
            if k in pp:
                h = hist_by.get(k, no_hist)
                for site in ('ud', 'dk'):
                    x = h[site].values
                    cv = min(max(x.std() / x.mean(), 0.45), 1.0) if len(x) > 2 and x.mean() > 0 else 0.8
                    m = pp[k][f'm_{site}']
                    r[f'm_{site}'], r[f's_{site}'] = (0.0, 0.0) if r['out'] else (m, max(cv * m, 1.5))
                r['src'] = 'out' if r['out'] else 'props'
                if not r['out']:
                    r['bonus'], r['yd'] = pp[k].get('bonus', 0.0), pp[k].get('yd') or None
            elif game:
                played = set(hist_by.get(k, no_hist).week)
                starter_qb = r['pos'] == 'QB' and r['team'] in qb_teams
                if (not r['out'] and not starter_qb and r['m_dk'] >= Q_MIN_DK
                        and (WEEK - 1 in played or (WEEK - 2 in played and k in bb_pos))):
                    r['src'] = 'questionable'      # keeps his 2026 line; plays in Q_PLAY of the simulations
                else:
                    r['m_ud'] = r['s_ud'] = r['m_dk'] = r['s_dk'] = 0.0
                    r['src'] = 'no props (inactive)'
        props_info = dict(updated=odds.get('lastUpdated'), games=sorted(covered),
                          players={row_of[k]['name']: v['stats'] for k, v in pp.items() if k in row_of})
    else:
        props_info = None
    P = pd.DataFrame(rows, columns=['key', 'name', 'pos', 'team', 'games', 'out', 'm_ud', 's_ud', 'm_dk', 's_dk', 'src', 'bonus', 'yd']).set_index('key')
    P['bonus'] = P.bonus.fillna(0.0).astype(float)
    P['yd'] = P.yd.astype(object)
    if live is not None:
        # a game that has started keeps the projections of the last pass before its kickoff (the books take its
        # props down): live.py hands them back in live['frozen']
        for k, f in (live.get('frozen') or {}).items():
            if k in P.index and (state.get(P.team[k]) or {}).get('state') == 'in':
                P.loc[k, ['m_ud', 's_ud', 'm_dk', 's_dk', 'src', 'out']] = [f['m_ud'], f['s_ud'], f['m_dk'], f['s_dk'], f['src'], bool(f['out'])]
                P.at[k, 'bonus'], P.at[k, 'yd'] = float(f.get('bonus') or 0.0), f.get('yd') or None
    # the owner's news for this week overrides the books and bbmdb: out = 0 in every simulation; questionable = plays in Q_PLAY of them
    for nm, s_, note in owner_status():
        k = norm_name(nm)
        if s_.startswith('team '):
            continue                    # applied to last_team above
        if s_ not in ('out', 'questionable', 'done'):
            raise SystemExit(f'{os.path.basename(STATUS)}: status for {nm} must be out, questionable, done or team XXX, not {s_!r}')
        if k not in P.index:
            print(f'{os.path.basename(STATUS)}: {nm} has no game left this week (ignored)')
            continue
        if s_ == 'out':
            P.loc[k, ['m_ud', 's_ud', 'm_dk', 's_dk']] = 0.0
            P.loc[k, ['out', 'src']] = (True, 'out (your note)')
        elif s_ == 'done':              # hurt in his game: nothing more to come, his points so far stand
            P.loc[k, ['m_ud', 's_ud', 'm_dk', 's_dk', 'bonus']] = 0.0
            P.at[k, 'yd'] = None
            P.loc[k, ['out', 'src']] = (False, 'done (your note)')
        else:
            P.loc[k, 'src'] = 'questionable'
        print(f'{os.path.basename(STATUS)}: {nm} {s_} ({note})')
    frozen = {k: dict(m_ud=float(P.m_ud[k]), s_ud=float(P.s_ud[k]), m_dk=float(P.m_dk[k]), s_dk=float(P.s_dk[k]),
                      src=str(P.src[k]), out=bool(P.out[k]), bonus=float(P.bonus[k]),
                      yd=P.yd[k] if isinstance(P.yd[k], dict) else None)
              for k in P.index if (state.get(P.team[k]) or {}).get('state', 'pre') == 'pre'}
    # in a game in progress: points so far (fixed) + the rest of his line, scaled to the share of the game left
    left = np.array([(state.get(t) or {}).get('left', 1.0) if (state.get(t) or {}).get('state') == 'in' else 1.0
                     for t in P.team], dtype=float)
    now_ud = np.array([done.ud.get(k, 0.0) for k in P.index]) * (left < 1)
    now_dk = np.array([done.dk.get(k, 0.0) for k in P.index]) * (left < 1)
    if live is not None:
        playing = {k for k in P.index if k in done.index and (state.get(P.team[k]) or {}).get('state') == 'in'}
        for k in playing:
            if P.src[k] == 'done (your note)':
                continue                                        # hurt: his line so far is all he gets
            if P.src[k] == 'questionable':
                P.loc[k, 'src'] = 'questionable, playing'      # he has a line: no coin flip
            elif P.m_dk[k] == 0 and k in season_line:            # counted out (books, bbmdb, your note) but he plays
                P.loc[k, ['m_ud', 's_ud', 'm_dk', 's_dk']] = [season_line[k][c] for c in ('m_ud', 's_ud', 'm_dk', 's_dk')]
                P.loc[k, ['out', 'src']] = (False, 'playing (was ' + str(P.src[k]) + ')')
                P.at[k, 'bonus'], P.at[k, 'yd'] = 0.0, None        # a 2026 average: no yardage lines
        for k in P.index[(P.src == 'questionable').values]:     # no line by halftime: he is not playing
            x = state.get(P.team[k]) or {}
            if x.get('state') == 'in' and x.get('left', 1.0) <= 0.5 and k not in done.index:
                P.loc[k, ['m_ud', 's_ud', 'm_dk', 's_dk']] = 0.0
                P.loc[k, 'src'] = 'questionable, no line by halftime'
    nP = len(P)
    # correlated draws: one factor per NFL team
    teams = sorted(set(P.team.dropna()))
    Zt = rng.standard_normal((N_SIM, len(teams)))
    ti = np.array([teams.index(t) if t in teams else -1 for t in P.team], dtype=int)
    a = np.where(P.pos.isin(['QB', 'WR', 'TE']), RHO_PASS, RHO_RUN) ** 0.5
    Z = rng.standard_normal((N_SIM, nP))
    Z = np.where(ti >= 0, a * Zt[:, np.maximum(ti, 0)] + np.sqrt(1 - a ** 2) * Z, Z)
    # what is left of his line (all of it before kickoff), plus his points so far in a game in progress
    D = {s: np.maximum(0, P[f'm_{s}'].values * left + P[f's_{s}'].values * left ** SPREAD_EXP * Z) for s in ('ud', 'dk')}
    live_bonus = live_dk_bonus(P, left, Z, D, (live or {}).get('yds') or {}) if live is not None else np.zeros(nP)
    # each player's effect (who to root for): the same simulations again with only HIS score one SD (of what is left)
    # higher, everyone else's draw unchanged. D1 holds those scores; a questionable player's is him playing, at his own
    # draw, against him sitting (his points so far). No random numbers are drawn for it, so the chances are unchanged.
    D1 = {s: np.maximum(0, P[f'm_{s}'].values * left + P[f's_{s}'].values * left ** SPREAD_EXP * (Z + 1)) for s in ('ud', 'dk')}
    if live is not None:
        live_dk_bonus(P, left, Z + 1, D1, (live or {}).get('yds') or {})
    qidx = np.flatnonzero((P.src == 'questionable').values)
    plays = (rng.random((N_SIM, len(qidx))) < Q_PLAY).astype(float)
    for s_ in D:
        D1[s_][:, qidx] = D[s_][:, qidx]
        D[s_][:, qidx] *= plays
    D['ud'] += now_ud
    D['dk'] += now_dk
    D1['ud'] += now_ud
    D1['dk'] += now_dk
    sits = {'ud': now_ud, 'dk': now_dk}
    if KEEP is not None:            # each pending player's Underdog and DraftKings points in every simulation (float32)
        KEEP['players'], KEEP['D_ud'], KEEP['D_dk'] = list(P.name), D['ud'].astype(np.float32), D['dk'].astype(np.float32)
    if len(qidx):
        print('questionable (plays in', f'{Q_PLAY:.0%}', 'of the simulations):', P.name.iloc[qidx].tolist())
    pidx = {k: i for i, k in enumerate(P.index)}
    qset = {int(i) for i in qidx}

    def variants(S, pos, slots, fmt, site):
        if not EFFECTS:
            return {}
        return roster_variants(S, pos, slots, fmt, D1[site], sits[site], qset)

    def effects(y_of, F, var, ref):
        if not EFFECTS:
            return np.zeros(nP)
        return exact_effects(y_of, F, var, ref, nP, qset)

    def effects_vs_field(Fm, Ff, vm, vf, rm, rf, y_cnt):
        if not EFFECTS:
            return np.zeros(nP)
        return exact_effects_vs_field(Fm, Ff, vm, vf, rm, rf, y_cnt, nP, qset)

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
        bb = np.zeros((len(cards), n))     # bbmdb's own points as read, for the lineup check
        for ci, c in enumerate(cards):
            for j, (nm, ps, pts, used, out, st) in enumerate(c['p']):
                pos[ci, j] = POS_CODE.get(ps, -1)
                k = norm_name(nm)
                if not (st == 'pending' and k in pidx):
                    bb[ci, j] = pts
                if live is None:
                    if st == 'pending' and k in pidx:
                        cols.append((ci, j, pidx[k]))
                    else:
                        base[ci, j] = pts
                elif st == 'nogame' and k not in done.index:
                    pass                                    # bbmdb: no game, and no line: 0
                elif k in pidx:
                    cols.append((ci, j, pidx[k]))           # his game is not over
                else:                                       # over: nflverse or ESPN (bbmdb's points if neither has him)
                    base[ci, j] = done.ud.get(k, pts if st == 'final' else 0.0)
        now = np.array([c['pts'] for c in cards])
        fmt = lineup(pod['t'], bb, pos, now)       # Standard or Superflex
        fin = np.zeros((N_SIM, len(cards)))
        var = {}            # card -> its players' changed scores, for the effects
        for a0 in range(0, len(cards), CHUNK):
            S = np.repeat(base[None, a0:a0 + CHUNK], N_SIM, 0)
            for ci, j, pi in cols:
                if a0 <= ci < a0 + CHUNK:
                    S[:, ci - a0, j] = D['ud'][:, pi]
            fin[:, a0:a0 + CHUNK] = best_ball(S, pos[a0:a0 + CHUNK], fmt)
            for ci in range(a0, min(a0 + CHUNK, len(cards))):
                v = variants(S[:, ci - a0], pos[ci], [(j, pi) for cj, j, pi in cols if cj == ci], fmt, 'ud')
                if v:
                    var[ci] = v
        fin0 = fin.copy()
        fin += rng.uniform(0, 1e-6, (N_SIM, len(cards)))
        k = max(int(round(sum(c['adv'] or 0 for c in cards) / 100)), 1)
        sel = [i for i, c in enumerate(cards) if c.get('sel')][0]
        above = (fin > fin[:, [sel]]).sum(1)
        adv = (above < k).astype(float)
        if KEEP is not None:
            KEEP.setdefault('ud', {})[pi_] = adv.astype(bool)
        share = 1 - above / max(len(cards) - 1, 1)

        def y_pod(F, sel=sel, k=k, n=len(cards)):
            ab = (F > F[:, [sel]]).sum(1)
            return 1 - ab / max(n - 1, 1) if FINAL else (ab < k).astype(float)
        lv = effects(y_pod, fin, var, {ci: fin0[:, ci] for ci in var})
        ud_lev += lv
        ud_exp += adv
        mine = {P.index[pi] for ci, j, pi in cols if ci == sel}
        top = np.argsort(-np.abs(lv))[:3]
        row = dict(pod=pi_, t=pod['t'], k=k, p_adv=round(adv.mean(), 4), bbmdb_adv=round((cards[sel]['adv'] or 0) / 100, 4),
                   size=len(cards), exp_place=round(float(above.mean()) + 1, 1), share=round(float(share.mean()), 3),
                   pts=cards[sel]['pts'], line=float(np.sort(now)[::-1][k - 1]) if k <= len(now) else None,
                   my_pending=sorted(P.name[m] for m in mine),
                   sweat=[(P.name.iloc[i], round(float(lv[i]), 3)) for i in top if abs(lv[i]) > 0.005])
        if live is not None:        # every card's points now (live), projection and chance to finish in a spot
            nb = base.copy()
            for ci, j, pi in cols:
                nb[ci, j] = now_ud[pi]
            cnow = best_ball(nb, pos, fmt)
            rank = (-fin).argsort(1).argsort(1)
            row.update(pts=round(float(cnow[sel]), 2), line=float(np.sort(cnow)[::-1][k - 1]) if k <= len(cnow) else None,
                       fmt=fmt, cards=[dict(now=round(float(cnow[i]), 2), proj=round(float(fin[:, i].mean()), 1),
                                            p_adv=round(float((rank[:, i] < k).mean()), 4)) for i in range(len(cards))])
        pod_rows.append(row)

    # ---------------------------------------------------------------- DraftKings advanced teams
    lay = pd.read_parquet(os.path.join(PROC, 'dk_layout.parquet'))
    dkt = pd.read_parquet(os.path.join(PROC, 'dk_teams.parquet'))
    adv_ids = set(dkt.team_id[dkt.advanced])
    me_ids = set(dkt.team_id[dkt.advanced & dkt.is_me])
    L = lay[lay.team_id.isin(adv_ids) & (lay.slot_order >= 0) & lay.pos.isin(list(POS_CODE))]

    def dk_sim(keys, pos_list, with_var=False):
        """DraftKings best ball this week for one roster, per simulation (with_var: and variants(), for the effects)"""
        pos = np.array([POS_CODE.get(p, -1) for p in pos_list])
        base = np.array([done.dk.get(k, 0.0) for k in keys])
        pc = [(j, pidx[k]) for j, k in enumerate(keys) if k in pidx]
        if not pc:
            sc = np.full(N_SIM, best_ball(base, pos, 'dk'))
            return (sc, {}) if with_var else sc
        S = np.repeat(base[None], N_SIM, 0)
        for j, pi in pc:
            S[:, j] = D['dk'][:, pi]
        sc = best_ball(S, pos, 'dk')
        return (sc, variants(S, pos, pc, 'dk', 'dk')) if with_var else sc

    dk_rows = []
    if WEEK == 15:
        fins, fvar, ids = [], [], []
        dk_my_pending = {}
        for tid, t in L.groupby('team_id'):
            keys = t.key.tolist()
            sc, v = dk_sim(keys, t.pos.tolist(), True)
            fins.append(sc)
            fvar.append(v)
            ids.append(tid)
            if tid in me_ids:
                dk_my_pending[tid] = [P.name[k] for k in keys if k in pidx]
        F0 = np.array(fins).T
        F = F0 + rng.uniform(0, 1e-6, (N_SIM, len(ids)))
        mine = np.array([i in me_ids for i in ids])
        field = np.sort(F[:, ~mine], axis=1)
        my = F[:, mine]
        cdf = np.array([np.searchsorted(field[s], my[s]) for s in range(N_SIM)]) / field.shape[1]
        win = cdf ** 11
        dk_exp = win.sum(1)
        dk_none = (1 - win).prod(1)     # chance in each simulation that none of your groups is won
        mi, fi = np.flatnonzero(mine), np.flatnonzero(~mine)
        dk_lev = effects_vs_field(F[:, mi], F[:, fi], {a_: fvar[t_] for a_, t_ in enumerate(mi) if fvar[t_]},
                                  {b_: fvar[t_] for b_, t_ in enumerate(fi) if fvar[t_]},
                                  {a_: F0[:, t_] for a_, t_ in enumerate(mi)}, {b_: F0[:, t_] for b_, t_ in enumerate(fi)},
                                  lambda c, n=len(fi): ((c / n) ** 11).sum(1))
        my_keys_dk = L[L.team_id.isin(me_ids)].key.value_counts()
        fld_keys_dk = L[~L.team_id.isin(me_ids)].key.value_counts()
        n_dk_mine = int(mine.sum())
    else:
        alive = dk_alive(WEEK) or []
        r4 = dk_round(4) if FINAL else None
        final_size = dict(zip(r4.team_id, r4.group_size)) if r4 is not None else {}
        # the stand-in field: every other team that reached week 15 from your round-1 pods
        fld_ids = sorted(adv_ids - me_ids)
        # (only needed for a lineup whose real group or final is not on file)
        field = fld_u = fld_v = None
        if any(not G.get(a['code']) for a in alive):
            fs = [dk_sim(t.key.tolist(), t.pos.tolist(), True) for _, t in L[L.team_id.isin(fld_ids)].groupby('team_id')]
            fld_u = np.array([sc for sc, _ in fs]).T
            fld_v = {b_: v for b_, (_, v) in enumerate(fs) if v}
            field = np.sort(fld_u, axis=1)
        dk_exp = np.zeros(N_SIM)       # group wins (week 16) or final wins
        dk_none = np.ones(N_SIM)       # chance in each simulation that none is won (a stand-in group's win is a chance)
        dk_lev = np.zeros(nP)          # effects on group wins, or in the final on the share beaten: summed over the teams
        my_cnt, fld_cnt = {}, {}
        for a in alive:
            t = lay[(lay.team_id == a['code']) & (lay.slot_order >= 0) & lay.pos.isin(list(POS_CODE))]
            mine_f, mine_v = dk_sim(t.key.tolist(), t.pos.tolist(), True)
            for k in t.key:
                my_cnt[k] = my_cnt.get(k, 0) + 1
            g = G.get(a['code'])
            exp_place, card_rows = None, None
            if g:
                ov = [dk_sim([norm_name(n) for n, _ in c['p']], [p for _, p in c['p']], True) for c in g['cards'] if not c['me']]
                opp = [sc for sc, _ in ov]
                O0 = np.array(opp).T
                O = O0 + rng.uniform(0, 1e-6, (N_SIM, len(opp)))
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
            dk_exp += win
            if KEEP is not None:
                KEEP.setdefault('dk', {})[a['code']] = win
            dk_none = dk_none * (1 - win)
            if g:       # column 0 is your team, then the opponents
                def y_grp(F, k=g.get('k', 1), n=len(opp)):
                    ab = (F[:, 1:] > F[:, [0]]).sum(1)
                    return 1 - ab / max(n, 1) if FINAL else (ab < k).astype(float)
                var = {0: mine_v} if mine_v else {}
                var.update({1 + oi: v for oi, (_, v) in enumerate(ov) if v})
                ref = {0: mine_f} | {1 + oi: O0[:, oi] for oi in range(len(opp))}
                lv = effects(y_grp, np.column_stack([mine_f, O]), var, ref)
            else:
                n_f = fld_u.shape[1]
                lv = effects_vs_field(mine_f[:, None], fld_u, {0: mine_v} if mine_v else {}, fld_v, {0: mine_f},
                                      {b_: fld_u[:, b_] for b_ in fld_v},
                                      lambda c, n=n_f, size=size: (c[:, 0] / n if FINAL else
                                                                   (c[:, 0] / n) ** (size - 1) if size else np.zeros(N_SIM)))
            dk_lev += lv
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
    if live is not None:        # m_ = the week's projection (points so far + the rest), s_ = the spread of what is left
        for s_, nw in (('ud', now_ud), ('dk', now_dk)):
            out[f'm_{s_}'] = nw + P[f'm_{s_}'].values * left + (live_bonus if s_ == 'dk' else 0.0)
            out[f's_{s_}'] = P[f's_{s_}'].values * left ** SPREAD_EXP
        out['now_ud'], out['now_dk'], out['left'] = now_ud, now_dk, left
        out['game'] = [(state.get(t) or {}).get('game') for t in P.team]
        out['state'] = [(state.get(t) or {}).get('state', 'pre') for t in P.team]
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
    ud_n = np.rint(ud_exp).astype(int)
    print('Underdog teams through, share of the simulations: ' +
          ', '.join(f'{c}: {x:.1%}' for c, x in enumerate(np.bincount(ud_n, minlength=1) / N_SIM)) +
          f' | no DraftKings group won: {dk_none.mean():.1%} | no team at all: {((ud_n == 0) * dk_none).mean():.2%}')
    pd.set_option('display.width', 200)
    print(out.head(25).round(3).to_string())
    pr = pd.DataFrame(pod_rows, columns=None if pod_rows else ['pod', 'p_adv'])
    pr['swing'] = pr.p_adv * (1 - pr.p_adv)
    print(pr.sort_values('swing', ascending=False).head(20).drop(columns=['swing', 'cards'], errors='ignore').to_string())
    res = dict(games=games, week=WEEK, final_round=FINAL, n_sim=N_SIM, props=props_info,
                   built=pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%dT%H:%M:%SZ'), bbmdb_fetched=R.get('fetched_at'), ud_expected=round(float(ud_exp.mean()), 2),
                   ud_p10=float(np.percentile(ud_exp, 10)), ud_p90=float(np.percentile(ud_exp, 90)),
                   dk_expected=round(float(dk_exp.mean()), 3), dk_p10=float(np.percentile(dk_exp, 10)),
                   dk_p90=float(np.percentile(dk_exp, 90)),
                   # how many Underdog teams get through (share of the simulations with 0, 1, 2, ...), the chance no DraftKings
                   # group is won, and the chance of neither: no team at all in the next round
                   ud_dist=[round(float(x), 4) for x in np.bincount(np.rint(ud_exp).astype(int), minlength=1) / N_SIM],
                   dk_none=round(float(dk_none.mean()), 4), none=round(float(((np.rint(ud_exp) == 0) * dk_none).mean()), 4),
                   players=out.reset_index(drop=True).round(4).to_dict('records'),
                   ud_pods=pr.drop(columns='swing').to_dict('records'), dk_teams=dk_rows, dk_groups_on_file=len(G))
    if live is not None:        # the live state for late_weeks.py: every game, every player's points so far, rostered players' teams
        roster = ({norm_name(x[0]) for pod in R['pods'] for c in pod['cards'] for x in c['p']} | set(L.key)
                  | {norm_name(nm) for g_ in G.values() for c in g_['cards'] for nm, _ in c['p']})
        res['live'] = dict(updated=live.get('updated'), source=live.get('source', 'ESPN'),
                           games=[{k: v for k, v in x.items() if k != 'eid'} for x in live.get('games', [])],
                           pts={k: [round(float(done.dk[k]), 2), round(float(done.ud[k]), 2)] for k in done.index},
                           team={k: t for k, t in last_team.items() if k in roster or k in done.index})
    for f in [out_path] + ([PRE] if before_kickoff else []):
        json.dump(res, open(f, 'w', encoding='utf-8'), indent=1, default=str)
    if before_kickoff:
        print(f'no week-{WEEK} game has started: also kept as {os.path.basename(PRE)} (what was expected, for the results)')
    if dk_rows:
        print(pd.DataFrame(dk_rows).drop(columns=['sweat', 'my_pending']).to_string())
    # the projections of players whose game has not started, for live.py to hold once it does
    return dict(res, frozen=frozen)


if __name__ == '__main__':
    main()
