"""Weeks 16 and 17 (round 3 and the final): the "Week 16" and "Week 17" tabs. Writes docs/data/week16.json and,
once week 17 is known, docs/data/week17.json.

  * Underdog: bbmdb's pods of that week (ud_real_s{week}.json, ud_bbmdb.py), opponents anonymous, each of your
    teams with bbmdb's chance and the simulation's (sweat_w{week}.json). Week 17 waits for bbmdb to serve it.
  * DraftKings: your lineups playing that week (common.dk_alive: week 16 the week-15 group winners; week 17 the
    round-3 ticket holders in the entry history), each with its roster and, where the owner has given it, its real
    group (dk_groups_w{week}.json, dk_groups.py); otherwise the simulation measures it against a stand-in field.
    Results come from the entry history (dk_round3 / dk_round4.parquet, dk_history.py): place, points, cash,
    ticket, and how the row was tied to the lineup.
  * Who you're sweating: sweat_w{week}.json (sweat.py); what was expected before the first game:
    sweat_w{week}_pre.json.

Once every game of the week is final and bbmdb was read after the last one, the read is frozen as
data/processed/ud_week{week}_final.json, so ud_freeze.py can record who reached the next week (bbmdb then moves on).
Refuses to write a user name or an id.
"""
import json
import os
import re
import shutil
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (DOCS, NFLVERSE, POS_CODE, PROC, ROOT, SEASON, best_ball, dk_alive, dk_round,  # noqa: E402
                    load_weekly_2026, norm_name, week_over_at)

WEEKS = (16, 17)
ROUND = {16: 3, 17: 4}
GROUP = 12            # the stand-in group size in week 16 (sweat.py)
MAX_CARDS = 30        # a group's cards are published up to this size (a final can have a thousand)
PAYOUTS = os.path.join(ROOT, 'data', 'external', 'ud_payouts', 'ud_payouts.csv')     # private research table (README beside it)
SEAT_STANDIN = {'The Frenchie 3 but Superflex': 'The Frenchie 3'}   # no prize pool known: its sister contest's final
DK_PAYOUTS = os.path.join(ROOT, 'data', 'external', 'dk_payouts')    # private: week-16 loser cash and finals payout tables
FINALS_VALUE = os.path.join(PROC, 'finals_value_w17.json')          # finals_value.py: each team's seat for its strength


def r(x, n=2):
    return None if x is None or (isinstance(x, float) and pd.isna(x)) else round(float(x), n)


def load(path):
    return json.load(open(path, encoding='utf-8')) if os.path.exists(path) else None


def games(week):
    g = pd.read_csv(os.path.join(NFLVERSE, 'games.csv'), usecols=['season', 'week', 'game_type', 'away_team', 'home_team', 'home_score'])
    g = g[(g.season == SEASON) & (g.week == week) & (g.game_type == 'REG')]
    return len(g), [f'{a} at {h}' for a, h, s in zip(g.away_team, g.home_team, g.home_score) if pd.isna(s)]


def schedule(week):
    """every game of the week with its kickoff (UTC; games.csv gives Eastern time) and the final score once nflverse has
    it. The page's quick look orders the games by it, and opens the week's tab from the first kickoff to the end of the
    last game"""
    g = pd.read_csv(os.path.join(NFLVERSE, 'games.csv'), usecols=['season', 'week', 'game_type', 'gameday', 'gametime', 'away_team',
                                                                  'home_team', 'away_score', 'home_score'])
    g = g[(g.season == SEASON) & (g.week == week) & (g.game_type == 'REG')].copy()
    g['kick'] = pd.to_datetime(g.gameday + ' ' + g.gametime).dt.tz_localize('America/New_York').dt.tz_convert('UTC')
    sc = lambda v: None if pd.isna(v) else int(v)  # noqa: E731
    return [dict(game=f'{x.away_team} at {x.home_team}', away=x.away_team, home=x.home_team, kick=x.kick.strftime('%Y-%m-%dT%H:%M:%SZ'),
                 final=not pd.isna(x.home_score), away_score=sc(x.away_score), home_score=sc(x.home_score))
            for x in g.sort_values(['kick', 'away_team']).itertuples()]


def ud_seats():
    """tournament -> (dollars a finals seat still pays on average, how it was found). The payout table's average finals
    prize (the finalists' pool per seat, a tournament total) minus the Qual and QF payments every finalist was already
    paid. A tournament with no pool on file borrows SEAT_STANDIN's average (and keeps its own payments)."""
    if not os.path.exists(PAYOUTS):
        return {}
    P = pd.read_csv(PAYOUTS, dtype=str)
    P = P[P.season.str.strip() == str(SEASON)]
    P = P.assign(prize=pd.to_numeric(P.prize, errors='coerce'))
    fin = P[(P['round'] == 'Final') & (P.prize_basis == 'cumulative_average')].groupby('tournament').prize.first()
    paid = P[P['round'].isin(['Qual', 'QF']) & (P.prize_basis == 'round')].groupby(['tournament', 'round']).prize.first() \
        .groupby(level=0).sum()
    out = {}
    for t in set(P.tournament):
        src = t if t in fin.index and pd.notna(fin.get(t)) else SEAT_STANDIN.get(t)
        if src is None or src not in fin.index or pd.isna(fin[src]):
            continue
        out[t] = (round(float(fin[src]) - float(paid.get(t, 0) or 0), 2),
                  'payout table' if src == t else f'estimate: {src}\'s finals prize pool (its own is not known)')
    return out


def dk_finals():
    """DraftKings contest -> dict(lose=cash to a week-16 loser, avg=the final's average seat, seats, est=any part an
    estimate), from the private payout files (README beside them). {} without them."""
    f, l_ = os.path.join(DK_PAYOUTS, 'dk_payouts.csv'), os.path.join(DK_PAYOUTS, 'dk_ladders.csv')
    if not (os.path.exists(f) and os.path.exists(l_)):
        return {}
    P = pd.read_csv(f, dtype=str)
    P = P[(P.season.str.strip() == str(SEASON)) & (P['round'] == 'Round 3')]
    L = pd.read_csv(l_, dtype=str)
    L = L[(L.season.str.strip() == str(SEASON)) & (L['round'] == 'Final')]
    out = {}
    for x in P.itertuples():
        lose = pd.to_numeric(x.loser_cash, errors='coerce')
        g = L[L.contest == x.contest]
        n = (g.place_to.astype(int) - g.place_from.astype(int) + 1)
        prize = pd.to_numeric(g.prize, errors='coerce')
        whole = len(g) and prize.notna().all() and n.sum() == g.place_to.astype(int).max()
        out[x.contest] = dict(lose=None if pd.isna(lose) else float(lose),
                              avg=float((n * prize).sum() / n.sum()) if whole else None, seats=int(n.sum()) if whole else None,
                              est=x.confidence == 'estimate' or g.source.astype(str).str.startswith('estimate').any())
    return out


def finals_value():
    """team code -> finals_value.py's row (its seat for its week-17 strength), or {} without the file"""
    return (load(FINALS_VALUE) or {}).get('teams', {})


def add_ev(teams, head, p_of, seat_of, lose_of=lambda t: 0.0):
    """each team's `seat` (dollars reaching the next round is worth from here), `seat_how` and `lose` (dollars if it
    does not); head `ev` / `ev_pre`: chance x seat + (1 - chance) x lose (now, and before kickoff), summed. A settled
    result counts as 1 or 0."""
    ev = ev_pre = 0.0
    n = 0
    for t in teams:
        seat, how = seat_of(t)
        lose = lose_of(t) or 0.0
        t['seat'], t['seat_how'], t['lose'] = r(seat), how, r(lose)
        p_now, p_pre = p_of(t), t.get('p_pre')
        if seat is None or p_now is None:
            continue
        n += 1
        ev += p_now * seat + (1 - p_now) * lose
        ev_pre += (p_pre or 0) * seat + (1 - (p_pre or 0)) * lose
    head['ev'], head['ev_pre'], head['ev_teams'] = (r(ev), r(ev_pre), n) if n else (None, None, 0)


def freeze(week, R):
    live, final = os.path.join(PROC, f'ud_real_s{week}.json'), os.path.join(PROC, f'ud_week{week}_final.json')
    over = week_over_at(week)
    if over is not None and pd.Timestamp(R['fetched_at']) >= over:
        shutil.copy2(live, final)
        print(f'froze the final week-{week} read (bbmdb {R["fetched_at"]}, last game ended ~{over:%Y-%m-%d %H:%M} UTC)')
        return True
    return os.path.exists(final)


def underdog(week, R, S, PRE, proj):
    W15 = load(os.path.join(DOCS, 'data', 'week15.json'))
    w15_ud = {t['team']: t for t in W15['ud']['teams']}
    final = freeze(week, R)
    sim_pod = {p['pod']: p for p in S.get('ud_pods', [])}
    teams = []
    for x in R['teams']:
        if x.get('pod') is None:
            continue
        pod = R['pods'][x['pod']]
        me = ([c for c in pod['cards'] if c['sel']] or [c for c in pod['cards'] if c['me']])[0]
        sp = sim_pod.get(x['pod'], {})
        code = x.get('milly_pod')
        teams.append(dict(code=code, t=x['t'], d=x['d'], w15=r((w15_ud.get(code) or {}).get('pts')), pts=r(x['pts']),
                          rank=x['rank'], size=x['size'], slots=x['slots'], now=bool(x['now']), adv=r(x['adv'], 1),
                          exp=r(x['exp'], 1), behind=r(x['behind'], 1), pod=x['pod'],
                          p_sim=sp.get('p_adv'), share=sp.get('share'), exp_place=sp.get('exp_place'), sweat=sp.get('sweat', []),
                          left=sum(1 for p in me['p'] if p[5] not in ('final', 'nogame') and not p[4])))
    pre = {p['pod']: p for p in (PRE or {}).get('ud_pods', [])}
    for t in teams:
        t['p_pre'] = (pre.get(t['pod']) or {}).get('p_adv')
    pods = []
    for pod in R['pods']:
        cards = []
        for c in pod['cards']:
            cards.append(dict(me=c['me'], sel=c['sel'], label=c['label'], pts=c['pts'], exp=c['exp'], adv=c['adv'],
                              p=[[nm, pos, pts, used, out, st, r((proj.get(norm_name(nm)) or {}).get('m_ud'), 1)]
                                 for nm, pos, pts, used, out, st in c['p']]))
        pods.append(dict(t=pod['t'], cards=cards))
    summ = R.get('summary') or {}
    head = dict(alive=len(teams), now=sum(t['now'] for t in teams), slots=sum(t['slots'] or 0 for t in teams),
                even=r(sum((t['slots'] or 0) / t['size'] for t in teams if t['size']), 2),
                bbmdb_exp=summ.get('expected_teams_count-portfolio'), bbmdb_base=summ.get('baseline_teams_count-portfolio'),
                sim=S.get('ud_expected'), p10=r(S.get('ud_p10'), 1), p90=r(S.get('ud_p90'), 1),
                pre=(PRE or {}).get('ud_expected'), reached=sum(t['now'] for t in teams) if final else None)
    if week == 16:          # what reaching the final is worth
        seats, fv = ud_seats(), finals_value()

        def seat(t):
            s, how = seats.get(t['t'], (None, None))
            v = fv.get(t['code']) or {}
            if s is None or v.get('ev_adj') is None or v.get('t') != t['t']:
                return s, how
            # the payout table's places: this team's expected total for its week-17 strength, minus what it was paid
            return s + v['ev_adj'] - v['seat_avg'], (f"payout table: {v['seats']:,} seats, ${v['seat_avg']:,.2f} each on average "
                                                     f"(tournament total); this team's week-17 strength makes its seat "
                                                     f"${v['ev_adj']:,.2f}, minus what it was already paid")
        add_ev(teams, head, lambda t: float(t['now']) if final else t.get('p_sim'), seat)
    return dict(fetched=R['fetched_at'], final=final, teams=teams, pods=pods, head=head)


def draftkings(week, S, PRE, proj):
    alive = dk_alive(week)
    if alive is None:
        return None
    lay = pd.read_parquet(os.path.join(PROC, 'dk_layout.parquet'))
    done = load_weekly_2026().pipe(lambda w: w[w.week == week]).groupby('key').dk.sum()
    G = (load(os.path.join(PROC, f'dk_groups_w{week}.json')) or {}).get('groups', {})
    sim = {x['code']: x for x in S.get('dk_teams', [])}
    pre = {x['code']: x for x in (PRE or {}).get('dk_teams', [])}
    rows = dk_round(ROUND[week])
    res = {}
    unlinked = []
    if rows is not None:
        for x in rows.itertuples():
            d = dict(place=int(x.place), size=int(x.group_size), pts=r(x.points), cash=r(x.cash), ticket=r(x.ticket),
                     adv=bool(x.advanced), settled=bool(x.settled), how=x.match)
            if isinstance(x.team_id, str):
                res[x.team_id] = d
            else:
                unlinked.append(dict(d, contest=x.tournament))
    teams = []
    for a in alive:
        x = dict(a)
        x.update({k: v for k, v in sim.get(a['code'], {}).items() if k not in x and k != 'cards'})
        t = lay[(lay.team_id == a['code']) & (lay.slot_order >= 0)].sort_values('slot_order')
        x['roster'] = [[p.player, p.pos, p.team, r(done.get(p.key), 2), r((proj.get(p.key) or {}).get('m_dk'), 1)] for p in t.itertuples()]
        g = G.get(a['code'])
        x['group'] = None
        if g:
            x['group_size'] = len(g['cards'])
            if len(g['cards']) <= MAX_CARDS:
                sc = sim.get(a['code'], {}).get('cards') or [{}] * len(g['cards'])
                x['group'] = []
                for c, cs in zip(g['cards'], sc):
                    pts = [done.get(norm_name(n)) for n, _ in c['p']]
                    now = best_ball(np.array([v or 0.0 for v in pts]), np.array([POS_CODE.get(p_, -1) for _, p_ in c['p']]), 'dk')
                    x['group'].append(dict(me=c['me'], label=c['label'], now=r(now), proj=cs.get('proj'), p_first=cs.get('p_first'),
                                           p=[[n, pos, r(v, 2), r((proj.get(norm_name(n)) or {}).get('m_dk'), 1)] for (n, pos), v in zip(c['p'], pts)]))
        x['p_pre'] = (pre.get(a['code']) or {}).get('p_win')
        x['res'] = res.get(a['code'])
        teams.append(x)
    sizes = [x.get('group_size') or x.get('size') or (GROUP if week == 16 else None) for x in teams]
    R_ = [x['res'] for x in teams if x['res'] and x['res']['settled']]      # live places don't count as results
    head = dict(alive=len(teams), groups=sum(1 for x in teams if x.get('group_size')), exp=S.get('dk_expected'),
                p10=r(S.get('dk_p10'), 2), p90=r(S.get('dk_p90'), 2),
                even=r(sum(1 / s for s in sizes if s), 2) if all(sizes) else None, pre=(PRE or {}).get('dk_expected'),
                results=len(R_), settled=bool(R_) and all(d['settled'] for d in R_) and not unlinked,
                won=sum(d['adv'] for d in R_), cash=r(sum(d['cash'] or 0 for d in R_ + unlinked)),
                tickets=r(sum(d['ticket'] or 0 for d in R_ + unlinked)))
    if week == 16:
        # a finals seat: the final's payout table (dk_payouts/, from the DK app), scaled by the lineup's week-17 strength
        # (finals_value.py) when it has run; without a table, the week-16 ticket times the group size less the cash the
        # losers get (a group's tickets add up to what it pays out). A settled result counts what DraftKings paid.
        W15 = {t['team']: t for t in load(os.path.join(DOCS, 'data', 'week15.json'))['dk']['teams']}
        FIN, fv = dk_finals(), finals_value()

        def seat(x):
            res = x['res'] if x['res'] and x['res']['settled'] else None
            if res and res['adv'] and res['ticket']:
                return res['ticket'], 'the finals seat DraftKings paid'
            f, v = FIN.get(x['contest']) or {}, fv.get(x['code']) or {}
            est = 'estimate: ' if f.get('est') else ''
            if f.get('avg') and v.get('ev_adj') is not None and v.get('t') == x['contest']:
                return v['ev_adj'], (f"{est}payout table: {f['seats']:,} seats, ${f['avg']:,.2f} each on average; this lineup's "
                                     f"week-17 strength makes its seat ${v['ev_adj']:,.2f}")
            if f.get('avg'):
                return f['avg'], f"{est}payout table: {f['seats']:,} seats, ${f['avg']:,.2f} each on average"
            t_, size = (W15.get(x['code']) or {}).get('ticket'), x.get('group_size') or x.get('size') or GROUP
            if not t_:
                return None, None
            lose = f.get('lose') or 0.0
            return t_ * size - (size - 1) * lose, (f'estimate: the week-16 ticket (${t_:,.2f}) x the group of {size}'
                                                    + (f' less {size - 1} x ${lose:,.2f} to the losers' if lose else ''))

        def lose(x):
            res = x['res'] if x['res'] and x['res']['settled'] else None
            if res:
                return 0.0 if res['adv'] else (res['cash'] or 0.0)
            return (FIN.get(x['contest']) or {}).get('lose') or 0.0

        def p(x):
            res = x['res'] if x['res'] and x['res']['settled'] else None
            return float(res['adv']) if res else x.get('p_win')
        add_ev(teams, head, p, seat, lose)
    return dict(teams=teams, unlinked=unlinked, head=head)


def write(J, out):
    """week{N}.json, after the privacy checks (build/live.py writes it again with the last game's sweat added)"""
    week = J['week']
    s = json.dumps(J, indent=1, default=str)
    assert not re.search(r'\d{9,}', s), f'a 9+ digit number (an id?) in week{week}.json'
    assert not re.search(r'[0-9a-f]{8}-[0-9a-f]{4}-', s), f'an id in week{week}.json'
    assert 'pjmerica' not in s.lower(), f'a user name in week{week}.json'
    with open(out, 'w', encoding='utf-8') as f:
        f.write(s)


def build(week, S=None, out=None):
    """S: the sweat result to use instead of sweat_w{week}.json (build/live.py hands its pass over); out: write here"""
    out = out or os.path.join(DOCS, 'data', f'week{week}.json')
    R = load(os.path.join(PROC, f'ud_real_s{week}.json'))
    S = (load(os.path.join(PROC, f'sweat_w{week}.json')) or {}) if S is None else S
    if S.get('week') not in (None, week):
        S = {}
    PRE = load(os.path.join(PROC, f'sweat_w{week}_pre.json'))
    proj = {norm_name(p['name']): p for p in S.get('players', [])}
    ud = underdog(week, R, S, PRE, proj) if R else None
    dk = draftkings(week, S, PRE, proj)
    if ud is None and dk is None:
        print(f'week {week}: bbmdb has not served it and the entry history does not show who reached it yet: nothing to write')
        return
    n_games, left = games(week)
    J = dict(built=pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%dT%H:%M:%SZ'), week=week, final_round=week == 17,
             n_games=n_games, games=left, props=(S.get('props') or {}).get('updated'), n_sim=S.get('n_sim'),
             sweat_built=S.get('built'), pre_built=(PRE or {}).get('built'),
             questionable=sorted(p['name'] for p in S.get('players', []) if p.get('src') == 'questionable'),
             noted_out=sorted(p['name'] for p in S.get('players', []) if p.get('src') == 'out (your note)'),
             ud=ud, dk=dk, players=S.get('players', []) if left else [])
    J['schedule'] = schedule(week)
    live_fields(J, S)
    write(J, out)
    print(f'wrote {out}: Underdog {len(ud["teams"]) if ud else "not served"}, DraftKings {len(dk["teams"]) if dk else "not known"} lineups '
          f'({dk["head"]["groups"] if dk else 0} real groups, {dk["head"]["results"] if dk else 0} results), {len(J["players"])} players to sweat')
    return J


# ---------------------------------------------------------------- live (build/live.py)
def _clock(sec):
    sec = int(round(sec or 0))
    return f'{sec // 60}:{sec % 60:02d}'


def live_fields(J, S):
    """The live fields, when the sweat result comes from a build/live.py pass (S['live']); absent otherwise.
      live_updated              when ESPN was read (UTC)
      live                      source, updated, counts, every game (score, state 'pre' | 'in' | 'final', quarter,
                                clock, ESPN's status text, kickoff, share left) and `players`: every player on a card
                                or roster whose game has started, name -> [DraftKings pts, Underdog pts, game, state]
      games / players           the games still to play, and the sweat table while any is left (as in a normal build);
                                each row also has now_dk, now_ud (points so far), left (share of his game left), game,
                                state; its m_dk / m_ud are the week's projection (points so far + the rest)
      ud.pods[].cards[]         pts = now = points now (best ball), p_live = chance to finish in a spot now,
                                proj_live = projected total; each player [name, pos, pts now, counted now, out,
                                'final' | 'live' | 'pending' | 'nogame', projection]
      ud.teams[]                pts, rank, now (in a spot now), behind, left: as bbmdb's, from the live points
      dk.teams[]                now = best-ball points now; roster and group cards with each player's points now
    The chances (p_sim, p_win, p_first, share, exp_place, sweat) are the live simulation's already."""
    L = S.get('live')
    if not L:
        return
    gs = {}
    for x in L['games']:
        gs[x['away']] = gs[x['home']] = x
    pts, team = L['pts'], L['team']
    seen = {}

    def now(k, tm=None):
        """(state of his game, DraftKings, Underdog points so far); (None, ...) if his team is not known. His team: this
        week's (nflverse's latest, or ESPN's), else tm (a roster's team from draft day)"""
        x = gs.get(team.get(k) or tm)
        if not x:
            return None, None, None
        if x['state'] == 'pre':
            return 'pre', None, None
        p = pts.get(k) or [0.0, 0.0]
        return x['state'], p[0], p[1]

    def note(name, k, tm=None):
        st, dk, ud = now(k, tm)
        if st in ('in', 'final'):
            seen[name] = [r(dk), r(ud), gs[team.get(k) or tm]['game'], st]

    J['live_updated'] = L['updated']
    order = {g: i for i, g in enumerate(J.get('games') or [])}       # the schedule's order
    J['games'] = sorted((x['game'] for x in L['games'] if x['state'] != 'final'), key=lambda g: (order.get(g, len(order)), g))
    J['players'] = S.get('players', []) if J['games'] else []
    # before the first kickoff the cards keep bbmdb's projected lineups and places
    U, K = (J.get('ud'), J.get('dk')) if any(x['state'] != 'pre' for x in L['games']) else (None, None)
    if U:
        sp = {p['pod']: p for p in S.get('ud_pods', [])}
        for i, pod in enumerate(U['pods']):
            row = sp.get(i) or {}
            sc = row.get('cards') or [{}] * len(pod['cards'])
            for c, cs in zip(pod['cards'], sc):
                for p in c['p']:       # [name, pos, pts, used, out, status, proj]
                    k = norm_name(p[0])
                    st, dk, ud = now(k)
                    if st in ('in', 'final') and not (p[5] == 'nogame' and k not in pts):
                        p[2] = r(ud if k in pts or p[5] != 'final' else p[2])
                        p[5] = 'live' if st == 'in' else 'final'
                    note(p[0], k)
                v = np.array([p[2] or 0.0 for p in c['p']])
                tot, used = best_ball(v, np.array([POS_CODE.get(p[1], -1) for p in c['p']]), row.get('fmt', 'ud'), return_used=True)
                for p, u in zip(c['p'], used):
                    p[3] = int(u)
                c['pts'] = c['now'] = r(tot)
                c['p_live'], c['proj_live'] = cs.get('p_adv'), cs.get('proj')
        for t in U['teams']:
            cards = U['pods'][t['pod']]['cards']
            me = next((j for j, c in enumerate(cards) if c['sel']), None)
            me = next(j for j, c in enumerate(cards) if c['me']) if me is None else me
            mine, others = cards[me]['pts'], sorted((c['pts'] for j, c in enumerate(cards) if j != me), reverse=True)
            k_ = t['slots'] or 1
            t['pts'], t['rank'] = mine, 1 + sum(o > mine for o in others)
            t['now'] = t['rank'] <= k_
            t['behind'] = r(others[k_ - 1] - mine, 1) if len(others) >= k_ else None
            t['left'] = sum(1 for p in cards[me]['p'] if p[5] in ('pending', 'live') and not p[4])
        U['head']['now'] = sum(t['now'] for t in U['teams'])
    if K:
        for t in K['teams']:
            for e in t['roster']:       # [name, pos, team, pts, proj]
                st, dk, ud = now(norm_name(e[0]), e[2])
                if st in ('in', 'final'):
                    e[3] = r(dk)
                note(e[0], norm_name(e[0]), e[2])
            t['now'] = r(best_ball(np.array([e[3] or 0.0 for e in t['roster']]), np.array([POS_CODE.get(e[1], -1) for e in t['roster']]), 'dk'))
            for c in t.get('group') or []:
                for e in c['p']:        # [name, pos, pts, proj]
                    st, dk, ud = now(norm_name(e[0]))
                    if st in ('in', 'final'):
                        e[2] = r(dk)
                    note(e[0], norm_name(e[0]))
                c['now'] = r(best_ball(np.array([e[2] or 0.0 for e in c['p']]), np.array([POS_CODE.get(e[1], -1) for e in c['p']]), 'dk'))
    G = sorted(L['games'], key=lambda x: (x.get('kickoff') or '', x['game']))
    # the quick look reads the schedule: each game's live score, its clock while on (status) and final
    by_game = {x['game']: x for x in G}
    for sg in J.get('schedule') or []:
        x = by_game.get(sg['game'])
        if not x or x['state'] == 'pre':
            continue
        sg['away_score'], sg['home_score'] = x.get('a_score'), x.get('h_score')
        sg['final'] = sg['final'] or x['state'] == 'final'
        sg['status'] = None if sg['final'] else (x.get('detail') or 'on now')
    J['live'] = dict(source=L.get('source'), updated=L['updated'],
                     final=sum(x['state'] == 'final' for x in G), in_progress=sum(x['state'] == 'in' for x in G),
                     to_play=sum(x['state'] == 'pre' for x in G),
                     games=[dict(game=x['game'], away=x['away'], home=x['home'], a_score=x.get('a_score'), h_score=x.get('h_score'),
                                 state=x['state'], quarter=x.get('period') if x['state'] == 'in' else None,
                                 clock=_clock(x.get('clock')) if x['state'] == 'in' else None, detail=x.get('detail'),
                                 kickoff=x.get('kickoff'), left=x.get('left')) for x in G],
                     players=dict(sorted(seen.items())))


def main():
    weeks = [int(a.split('=')[1]) for a in sys.argv if a.startswith('--week=')] or WEEKS
    for w in weeks:
        build(w)


if __name__ == '__main__':
    main()
