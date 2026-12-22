"""DraftKings week 15 (round 2) groups, read from the Milly Metrics book.

DraftKings never shows round-2 groups outside your account, and this project never contacts
DraftKings. The only way in is the owner's own Milly Metrics extension: pressing "Sync DraftKings"
on draftkings.com/mycontests reads, with the owner's signed-in session, each team's CURRENT weekly
contest (`lineups/v1/users/{userKey}/lineups` -> entries[0].contestKey) and that contest's entrants
and rosters (`contest/teams`, `lineup/findbyentryid`), and stores them in chrome.storage as
`dk_boards[contestKey] = {users, picks}`; build/milly_store.py copies that into data/raw.
Boards from earlier syncs stay (the extension merges), so one book can hold round-1 pods and
round-2 groups side by side.

A board is a round-2 group when it holds one of your rosters AND either
  * its contest starts in week 15 or later (contestStartDate of the lineup that points at it), or
  * (no date known) fewer than half of the other seats are your round-1 pod-mates for that roster.
Round-1 pods are the boards build/load_dk.py read (data/processed/dk_pods.parquet) plus any board
whose contest starts in weeks 1-14.

Week 15 is scored here with DraftKings rules (full PPR, 3-pt bonuses; common.dk_points) from the
nflverse week stats; players whose game has not been played are "pending" and simulated
(points per game, spread by their own week-to-week swings, correlated by NFL team) to give each
card an expected final score ("exp") and its chance of a top-`slots` finish ("adv").
How many advance from a DraftKings round-2 group is not in the data: 1 is assumed (flagged).

Writes data/processed/dk_w15_pods.json. It carries no DraftKings username, user key, entry key,
contest key or lineup id, so analyze.py can publish it as is. With no round-2 data it writes
{"available": false, ...} and exits 0.

    py build/dk_w15.py [--raw DIR] [--out FILE]
"""
import argparse
import datetime as dt
import glob
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from common import NFLVERSE, POS_CODE, PROC, RAW, SEASON, best_ball, load_weekly_2026, norm_name  # noqa: E402

WEEK = 15
SLOTS_ASSUMED = 1
N_SIM = 3000
HOW_TO_GET = ('On a computer with Chrome, sign in at draftkings.com/mycontests, click the Milly Metrics icon and press '
              '"Sync DraftKings". Wait until it says the teams are synced (if DraftKings pauses it, wait 30 minutes and '
              'press it again: it picks up where it stopped). No "Save my book" file is needed: the next rebuild '
              '(py build/run_all.py) reads the book straight from Chrome. Do it while week 15 is still the current '
              'week: once week 16 starts, DraftKings lists each team\'s week 16 contest instead.')


# ------------------------------------------------------------------ sources
def load_sources(raw):
    out = []
    for p in glob.glob(os.path.join(raw, 'milly_portfolio*.json')):
        try:
            d = json.load(open(p, encoding='utf-8'))
        except (OSError, ValueError) as e:
            print('  skipped', os.path.basename(p), e)
            continue
        if d.get('dk_lineups') or d.get('dk_boards'):
            out.append((str(d.get('exported_at') or ''), p, d))
    return sorted(out, key=lambda x: x[0])


def week_of(start, games):
    """NFL week of a contest start (ISO, UTC): the first week whose last game is on/after its ET date."""
    if not start:
        return None
    try:
        t = dt.datetime.fromisoformat(str(start)[:19]).replace(tzinfo=dt.timezone.utc)
    except ValueError:
        return None
    et = (t - dt.timedelta(hours=5)).date().isoformat()
    last = games.groupby('week').gameday.max()
    later = last[last >= et]
    return int(later.index.min()) if len(later) else None


def contest_info(sources, games):
    """contest key -> {week, name, start} from every source's lineups (newest wins)."""
    info = {}
    for _, _, d in sources:
        for l in d.get('dk_lineups') or []:
            ck = str(l.get('ContestKey') or '')
            if not ck:
                continue
            start = (l.get('DateFields') or {}).get('contestStartDate')
            info[ck] = dict(week=week_of(start, games), name=l.get('ContestName'), start=start)
    return info


def round1_source(raw=RAW):
    """For load_dk: the newest source whose DK lineups all point at round-1 (week <= 14) contests.
    A sync during the playoffs re-points advanced lineups at their round-2 contests; round 1 must
    keep reading the book from before that. Returns (path, dict) or None."""
    games = _games()
    best = None
    for exp, p, d in load_sources(raw):
        if not d.get('dk_boards'):
            continue
        wk = [week_of((l.get('DateFields') or {}).get('contestStartDate'), games) for l in d.get('dk_lineups') or []]
        if wk and all(w is not None and w < WEEK for w in wk):
            best = (p, d)
    return best


def _games():
    g = pd.read_csv(os.path.join(NFLVERSE, 'games.csv'))
    return g[(g.season == SEASON) & (g.game_type == 'REG')]


# ------------------------------------------------------------------ boards
def seats_of(board, pmap, my_rosters=()):
    """[(user dict or {}, [(name, pos, team, did)])] for every entrant; no-lineup seats keep an empty roster.
    The extension writes the account's own key on every seat of yours (content_draftkings.js
    inSeasonBoard: `uk = (isMe && myKey) || ...`), so two of your teams in one group arrive as one
    40-pick seat: those are split back by your own rosters (my_rosters: name sets)."""
    users = board.get('users') or []
    if isinstance(users, dict):
        users = list(users.values())
    by_uk = {}
    for pk in board.get('picks') or []:
        if not pk or len(pk) < 2:
            continue
        uk = str(pk[0])
        by_uk.setdefault(uk, [])
        if len(pk) >= 5 and pk[4] == 'nl':
            continue
        m = pmap.get(str(pk[1])) or {}
        if m.get('n'):
            by_uk[uk].append((m['n'], (m.get('p') or '').upper(), m.get('t'), pk[1]))
    users = [u for u in users if isinstance(u, dict)]
    n_users = {}
    for u in users:
        uk = str(u.get('userKey') or u.get('entryKey') or '')
        n_users[uk] = n_users.get(uk, 0) + 1
    split = {}
    for uk, k in n_users.items():
        if k < 2:
            continue
        names = {norm_name(x[0]) for x in by_uk.get(uk, [])}
        parts = [f for f in my_rosters if f and len(f & names) >= 0.9 * len(f)]
        if len(parts) >= k:
            split[uk] = [[x for x in by_uk[uk] if norm_name(x[0]) in f] for f in parts[:k]]
    out, seen = [], set()
    for u in users:
        uk = str(u.get('userKey') or u.get('entryKey') or '')
        out.append((u, split[uk].pop(0) if split.get(uk) else by_uk.get(uk, [])))
        seen.add(uk)
    for uk, pl in by_uk.items():
        if uk not in seen:
            out.append(({}, pl))
    return out


def fp(players):
    return frozenset(norm_name(n) for n, *_ in players)


def same_team(a, b, tol=0.9):
    return bool(a) and bool(b) and len(a & b) / max(len(a | b), 1) >= tol


# ------------------------------------------------------------------ week 15 scoring
def projections(w, keys):
    hist = w[w.week < WEEK]
    out = {}
    for k in keys:
        x = hist.loc[hist.key == k, 'dk'].values
        if not len(x):
            out[k] = (0.0, 0.0)
            continue
        m = 0.5 * x.mean() + 0.5 * x[-6:].mean()
        out[k] = (m, max(x.std() if len(x) > 2 else 0.0, 0.45 * m, 2.0 if m > 0 else 0.0))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--raw', default=RAW)
    ap.add_argument('--out', default=os.path.join(PROC, 'dk_w15_pods.json'))
    a = ap.parse_args()
    games = _games()
    sources = load_sources(a.raw)
    if not sources:
        return write(a.out, dict(available=False, reason='No Milly Metrics book with DraftKings teams in data/raw.',
                                 last_dk_sync=None, how_to_get=HOW_TO_GET))
    info = contest_info(sources, games)
    newest = sources[-1]
    # every board and name we have, newest source winning
    boards, pmap = {}, {}
    for _, _, d in sources:
        boards.update({str(k): v for k, v in (d.get('dk_boards') or {}).items()})
        pmap.update({str(k): v for k, v in (d.get('dk_player_map') or {}).items()})
    dk_weeks = sorted({v['week'] for v in info.values() if v['week']})
    last_sync = dict(source=os.path.basename(newest[1]), saved=newest[0][:19],
                     newest_contest_week=max(dk_weeks) if dk_weeks else None)

    # my rosters: every source's lineups (round 1 keeps its own copy in dk_layout)
    my_fps = []
    for _, _, d in sources:
        for l in d.get('dk_lineups') or []:
            f = frozenset(norm_name(f"{p.get('fn') or ''} {p.get('ln') or ''}") for p in l.get('Players') or [])
            if f and not any(f == x for x, _ in my_fps):
                my_fps.append((f, l))
    lay = pd.read_parquet(os.path.join(PROC, 'dk_layout.parquet'))
    dkt = pd.read_parquet(os.path.join(PROC, 'dk_teams.parquet')).set_index('team_id')
    pods_r1 = pd.read_parquet(os.path.join(PROC, 'dk_pods.parquet'))
    r1_keys = set(pods_r1.contest_key.astype(str)) | {k for k, v in info.items() if v['week'] and v['week'] < WEEK}
    real = lay[lay.slot_order >= 0]
    team_fp = real.groupby('team_id').key.agg(frozenset)
    pod_of = real.groupby('team_id').pod_id.first()
    my_r1 = {t: f for t, f in team_fp.items() if dkt.loc[t, 'is_me']}
    pod_fps = {p: set(team_fp[g.team_id.unique()]) for p, g in real.groupby('pod_id')}

    def my_team_id(f):
        for t, g in my_r1.items():
            if same_team(f, g):
                return t
        return None

    # ---------------------------------------------------------------- find round-2 groups
    groups = []     # (key, board, seats, my seat indexes, week, how)
    for ck, b in boards.items():
        if ck in r1_keys:
            continue
        seats = seats_of(b, pmap, [f for f, _ in my_fps])
        mine = [i for i, (u, pl) in enumerate(seats) if u.get('isMe') or any(same_team(fp(pl), f) for f, _ in my_fps)]
        if not mine:
            continue
        wk = (info.get(ck) or {}).get('week')
        if wk is not None and wk < WEEK:
            continue
        # a round-2 group is NOT your round-1 pod carrying on: most other seats must be new to you
        t = my_team_id(fp(seats[mine[0]][1]))
        mates = pod_fps.get(pod_of.get(t), set()) if t else set()
        others = [fp(pl) for i, (u, pl) in enumerate(seats) if i not in mine and pl]
        same = sum(any(same_team(o, m) for m in mates) for o in others)
        if others and same >= len(others) / 2:
            continue
        if wk is None and t is None:
            continue
        how = f'contest starts in week {wk}' if wk else f'{same} of {len(others)} other seats from your round-1 pod'
        groups.append((ck, b, seats, mine, wk, how))
    print(f'DK book: newest {last_sync}; {len(boards)} boards, {len(r1_keys)} round-1 contests, {len(groups)} later-round groups')
    if not groups:
        return write(a.out, dict(available=False,
                                 reason=('The newest DraftKings data in your Milly Metrics book is from week '
                                         f"{last_sync['newest_contest_week']} contests (round 1); no week 15 group has been synced."
                                         if last_sync['newest_contest_week'] else 'No DraftKings round-2 group in the Milly Metrics book.'),
                                 last_dk_sync=last_sync, how_to_get=HOW_TO_GET))

    # ---------------------------------------------------------------- score week 15
    w = load_weekly_2026()
    wk_rows = w[w.week == WEEK]
    pts15 = wk_rows.groupby('key').dk.sum()
    last_team = w.sort_values('week').groupby('key').team.last()
    g15 = games[games.week == WEEK]
    played = set(g15[g15.home_score.notna()].home_team) | set(g15[g15.home_score.notna()].away_team)
    to_play = set(g15[g15.home_score.isna()].home_team) | set(g15[g15.home_score.isna()].away_team)
    out_keys = set()
    try:
        R = json.load(open(os.path.join(PROC, 'ud_real.json'), encoding='utf-8'))
        out_keys = {norm_name(x[0]) for p in R['pods'] for c in p['cards'] for x in c['p'] if x[4]}
    except (OSError, ValueError, KeyError):
        pass

    def status(key, team):
        tm = last_team.get(key) or team
        if key in pts15.index or tm in played:
            return 'final'
        if tm in to_play:
            return 'pending'
        return 'nogame'

    all_keys = {norm_name(n) for *_, seats, _m, _w, _h in groups for _, pl in seats for n, *_r in pl}
    proj = projections(w, all_keys)
    teams_nfl = sorted({last_team.get(k) for k in all_keys if last_team.get(k) in to_play})
    rng = np.random.default_rng(WEEK)
    Zt = rng.standard_normal((N_SIM, max(len(teams_nfl), 1)))

    out_teams, out_pods = [], []
    for ck, b, seats, mine, wk, how in groups:
        n = max(len(pl) for _, pl in seats) or 1
        base = np.zeros((len(seats), n))
        pos = -np.ones((len(seats), n), dtype=int)
        stat = [[None] * n for _ in seats]
        sims = []           # (seat, slot, key)
        for si, (u, pl) in enumerate(seats):
            for j, (nm, ps, tm, _did) in enumerate(pl):
                k = norm_name(nm)
                pos[si, j] = POS_CODE.get(ps, -1)
                st = status(k, tm)
                if k in out_keys and st == 'pending':
                    st = 'out'
                stat[si][j] = st
                if st == 'pending':
                    sims.append((si, j, k))
                else:
                    base[si, j] = float(pts15.get(k, 0.0))
        now, used = best_ball(base, pos, 'dk', return_used=True)
        S = np.repeat(base[None], N_SIM, 0)
        for si, j, k in sims:
            m, s = proj.get(k, (0.0, 0.0))
            tm = last_team.get(k)
            z = rng.standard_normal(N_SIM)
            if tm in teams_nfl:
                rho = 0.5 if pos[si, j] in (0, 2, 3) else 0.3
                z = np.sqrt(rho) * Zt[:, teams_nfl.index(tm)] + np.sqrt(1 - rho) * z
            S[:, si, j] = np.maximum(0, m + s * z)
        fin = best_ball(S, pos, 'dk') + rng.uniform(0, 1e-6, (N_SIM, len(seats)))
        slots = SLOTS_ASSUMED
        rank_sim = (fin[:, :, None] < fin[:, None, :]).sum(2)       # teams ahead of each seat
        p_adv = (rank_sim < slots).mean(0)
        exp = fin.mean(0)
        order = sorted(range(len(seats)), key=lambda i: -now[i])
        for me_i in mine:
            cards, opp = [], 0
            for i in order:
                u, pl = seats[i]
                is_me = i in mine
                if not is_me:
                    opp += 1
                p = [[nm, ps, round(float(base[i, j]), 2), int(bool(used[i, j])), int(stat[i][j] == 'out'),
                      'pending' if stat[i][j] == 'out' else stat[i][j]] for j, (nm, ps, tm, _d) in enumerate(pl)]
                p.sort(key=lambda x: (POS_CODE.get(x[1], 9), -x[2]))
                cards.append(dict(me=is_me, sel=i == me_i, label='You' if is_me else f'Opponent {opp}', p=p,
                                  pts=round(float(now[i]), 2), exp=round(float(exp[i]), 2), adv=round(100 * float(p_adv[i]), 1),
                                  dk_pts=_num(u.get('points')), dk_rank=_num(u.get('rank')), no_lineup=not pl))
            my_fp = fp(seats[me_i][1])
            t1 = my_team_id(my_fp)
            r1 = dkt.loc[t1] if t1 else None
            lu = next((l for f, l in my_fps if same_team(my_fp, f)), {})
            rank = 1 + order.index(me_i)
            # points behind the advancing line; negative = lead over the first team out
            if rank <= slots:
                behind = -(now[me_i] - now[order[slots]]) if len(order) > slots else 0.0
            else:
                behind = now[order[slots - 1]] - now[me_i]
            out_teams.append(dict(t=(info.get(ck) or {}).get('name') or 'DraftKings round 2', d=str(lu.get('DraftDate') or '')[:10],
                                  week=wk, pts=round(float(now[me_i]), 2), rank=rank, size=len(seats), slots=slots,
                                  now=rank <= slots, adv=round(100 * float(p_adv[me_i]), 1), exp=round(float(exp[me_i]), 2),
                                  pending=int(sum(1 for si, j, k in sims if si == me_i)),
                                  behind=round(float(behind), 2),
                                  r1_rank=int(r1['rank']) if r1 is not None else None,
                                  r1_margin=round(float(r1['margin']), 1) if r1 is not None else None,
                                  r1_advanced=bool(r1['advanced']) if r1 is not None else None,
                                  how=how, pod=len(out_pods)))
            out_pods.append(dict(t=out_teams[-1]['t'], cards=cards))
    n_adv = int((dkt.is_me & dkt.advanced).sum())
    res = dict(available=True, slots_assumed=True, slots=SLOTS_ASSUMED, last_dk_sync=last_sync,
               stats_through=f'week {WEEK}: {", ".join(sorted(played))} played' if played else None,
               to_play=sorted(to_play), n_groups=len(groups), n_teams=len(out_teams), n_advanced_r1=n_adv,
               missing=max(n_adv - len(out_teams), 0),
               exp_wins=round(sum(t['adv'] for t in out_teams) / 100, 2), now_wins=sum(t['now'] for t in out_teams),
               teams=out_teams, pods=out_pods, how_to_get=HOW_TO_GET)
    check_private(res)
    write(a.out, res)
    print(f"{len(out_teams)} of your {n_adv} round-1 advancers found in week {WEEK} groups; "
          f"{res['now_wins']} lead now, expected group wins {res['exp_wins']}")


def _num(v):
    try:
        return round(float(v), 2)
    except (TypeError, ValueError):
        return None


def check_private(res):
    """No DraftKings username / key may reach the output."""
    bad = ('userName', 'displayName', 'userKey', 'entryKey', 'ContestKey', 'ContestEntryKey', 'LineupId', 'contest_key')
    s = json.dumps(res)
    for b in bad:
        if f'"{b}"' in s:
            raise SystemExit(f'dk_w15: refusing to write {b}')


def write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(obj, open(path, 'w', encoding='utf-8'), indent=1)
    if not obj.get('available'):
        print('DK week 15 groups: not available -', obj.get('reason'))
    return 0


if __name__ == '__main__':
    main()
