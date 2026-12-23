"""Seasons 2024 to now and the hall of fame, from DraftKings' contest entry history (data/raw/dk_entry_history/).

The file has one row per lineup per contest (see dk_history.py):
  * round 1 (weeks 1-14): one row a week; the week-1 row carries the tournament's name and the entry fee, the
    others are "Weekly Contest" rows at $0. Each row's place is the lineup's place in its pod THAT week (that
    week's points only), not the season standings.
  * round 2 (week 15), round 3 (week 16), round 4 = the final (week 17): one row per lineup that got there, with
    place, group size, points, cash and the ticket won (a ticket is the next round's entry).
So per season: teams drafted (week-1 rows), fees, how many reached each round, cash, and how the lineups placed
in their pods week by week. Playoff best-ball contests (January) are counted apart. Calendar dates before March
belong to the season before.

Hall of fame: every lineup that reached a week-17 final. Its roster comes from that final's standings export
(data/raw/dk_standings/contest-standings-{contest key}.csv, a contest's page > Export Lineups: only the owner's
rows are read, matched here on the PC by username) or, in the current season, from the roster exports. Scored
with that season's nflverse stats, the roster ties the lineup to its own round 1-3 rows by points to the cent.

Writes docs/data/seasons.json: no entry or contest keys, no usernames.
"""
import glob
import json
import os
import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DOCS, NFLVERSE, POS_CODE, PROC, RAW, SEASON, best_ball, load_weekly, norm_name, week_complete  # noqa: E402
from dk_history import newest_history  # noqa: E402

FIRST = 2024
STAND = os.path.join(RAW, 'dk_standings')
OWNER = os.environ.get('DK_USERNAME', 'pjmerica').lower()   # matched only inside the local standings exports
OUT = os.path.join(DOCS, 'data', 'seasons.json')
ROUND_WEEK = {2: 15, 3: 16, 4: 17}
ROUND_NAME = {1: 'Round 1 (weeks 1-14)', 2: 'Round 2 (week 15)', 3: 'Round 3 (week 16)', 4: 'Final (week 17)'}
SLOT_RE = re.compile(r'\b(QB|RB|WR|TE|FLEX|BN) (.+?)(?= (?:QB|RB|WR|TE|FLEX|BN) |$)')


def money(s):
    return pd.to_numeric(s.astype(str).str.replace(r'[$,]', '', regex=True), errors='coerce').fillna(0.0)


def tname(s):
    """Tournament from a contest name, the same for every round: '$15M Millionaire', '$50K Minicamp'. Early-bird
    entries are the same tournament (2026 names round 2 without 'Early Bird', 2025 with it)."""
    s = s.replace('NFL Best Ball ', '')
    s = re.sub(r'\((?:Early Bird )?(?:Tournament|Round \d)\)|\(\d+/\d+\)', '', s)
    s = re.sub(r'\[[^\]]*\]', '', s)
    s = re.sub(r'\bRound \d\b|\bWeek \d+\b', '', s)
    s = s.replace('Play Action', 'Play-Action')
    return re.sub(r'\s+', ' ', s).strip()


def r2(v):
    return None if v is None or (isinstance(v, float) and np.isnan(v)) else round(float(v), 2)


def cents(v):
    return int(round(float(v) * 100))


def load():
    src = newest_history()
    h = pd.read_csv(src, dtype={'Entry_Key': str, 'Contest_Key': str})
    print('DraftKings entry history:', os.path.basename(src), len(h), 'rows')
    h = h[(h.Sport == 'NFL') & h.Game_Type.isin(['Best Ball', 'Playoff Best Ball'])].copy()
    h['date'] = pd.to_datetime(h.Contest_Date_EST)
    h['day'] = h.date.dt.strftime('%Y-%m-%d')
    h['season'] = np.where(h.date.dt.month >= 3, h.date.dt.year, h.date.dt.year - 1)
    for c, n in (('Entry_Fee', 'fee'), ('Winnings_Non_Ticket', 'cash'), ('Winnings_Ticket', 'ticket'), ('Prize_Pool', 'pool')):
        h[n] = money(h[c])
    g = pd.read_csv(os.path.join(NFLVERSE, 'games.csv'), usecols=['season', 'week', 'gameday', 'game_type'])
    reg = g[g.game_type == 'REG']
    end = reg.groupby('season').gameday.max()
    h['playoff'] = (h.Game_Type.eq('Playoff Best Ball')
                    | h.Entry.str.contains(r'Playoff|Divisional|Wild Card|Super Bowl|Conference', regex=True)
                    | (h.day > h.season.map(end).fillna('9999')))
    # "(Round 2)" at the end; January 2024's playoff contests put it in the name instead ("$50K Play Action Round 2
    # [20 Entry Max] (Divisional-Super Bowl Tournament)"), and read as round 1 they counted ticket entries as fees
    rnd = h.Entry.str.extract(r'\((?:Early Bird )?Round (\d)\)')[0]
    h['round'] = rnd.fillna(h.Entry.str.extract(r'\bRound (\d)\b')[0]).fillna('1').astype(int)
    h['tk'] = h.Entry.map(tname)
    h['suffix'] = h.Entry.str.extract(r'\((\d+/\d+)\)\s*$')[0]
    weeks = []
    last = {s: x.groupby('week').gameday.max().sort_index() for s, x in reg.groupby('season')}
    for s, d, r in zip(h.season, h.day, h['round']):
        if r in ROUND_WEEK:
            weeks.append(ROUND_WEEK[r])
            continue
        lw = last.get(s)
        later = lw[lw >= d] if lw is not None else []
        weeks.append(int(later.index[0]) if len(later) else None)
    h['week'] = weeks
    return h


def round_rows(X):
    return dict(n=int(len(X)), wins=int((X.Place == 1).sum()), tickets=int((X.ticket > 0).sum()),
                cash=r2(X.cash.sum()), ticket_value=r2(X.ticket.sum()), avg_pts=r2(X.Points.mean()) if len(X) else None,
                avg_place=r2(X.Place.mean()) if len(X) else None,
                even=r2((1 / X.Contest_Entries).sum()) if len(X) else 0.0,
                places=[int(v) for v in X.Place.sort_values()], sizes=sorted({int(v) for v in X.Contest_Entries}))


def season_summary(season, X, current):
    r1 = X[X['round'] == 1]
    lineups = r1[r1.week == 1]
    n = len(lineups)
    per_week = r1.groupby('week').size()
    odd = per_week[per_week != n]
    if len(odd):
        print(f'  {season}: weeks with a different number of rows than week 1 ({n}): {odd.to_dict()}')
    R = {r: X[X['round'] == r] for r in (2, 3, 4)}
    tk_r1 = set(lineups.tk)
    for r in (2, 3, 4):
        miss = sorted(set(R[r].tk) - tk_r1)
        if miss:
            print(f'  {season} round {r}: tournaments with no week-1 row: {miss}')
    weekly = r1.groupby('week').agg(place=('Place', 'mean'), top2=('Place', lambda s: (s <= 2).mean()),
                                    pts=('Points', 'mean'), size=('Contest_Entries', 'mean'), n=('Place', 'size'))
    fees = float(lineups.fee.sum())
    cash = float(X.cash.sum())
    last_round = max([r for r in (2, 3, 4) if len(R[r])], default=1)
    open_tickets = float(R[last_round].ticket.sum()) if current and last_round in R and last_round < 4 else 0.0
    tours = []
    for t, L1 in lineups.groupby('tk'):
        rows = X[X.tk == t]
        fin = R[4][R[4].tk == t]
        tours.append(dict(contest=t, teams=int(len(L1)), fee=r2(L1.fee.median()), fees=r2(L1.fee.sum()),
                          r2=int((R[2].tk == t).sum()), r3=int((R[3].tk == t).sum()), r4=int(len(fin)),
                          cash=r2(rows.cash.sum()), net=r2(rows.cash.sum() - L1.fee.sum()),
                          best=(f'{int(fin.Place.min())} of {int(fin.Contest_Entries.iloc[0])} in the final' if len(fin) else None)))
    adv_rate = len(R[2]) / n if n else None
    out = dict(season=int(season), current=bool(current), teams=n, tournaments=len(tours), fees=r2(fees), cash=r2(cash),
               net=r2(cash - fees), roi=r2((cash - fees) / fees * 100) if fees else None, open_tickets=r2(open_tickets),
               r2=round_rows(R[2]), r3=round_rows(R[3]), r4=round_rows(R[4]),
               adv_rate=r2(adv_rate * 100) if adv_rate is not None else None, adv_even=r2(n * 2 / 12),
               weekly=dict(week=[int(w) for w in weekly.index], place=[r2(v) for v in weekly.place],
                           top2=[r2(v * 100) for v in weekly.top2], pts=[r2(v) for v in weekly.pts]),
               avg_week_place=r2(r1.Place.mean()), top2_weeks=r2((r1.Place <= 2).mean() * 100),
               avg_week_pts=r2(r1.Points.mean()), pod_size=r2(r1.Contest_Entries.mean()),
               tours=sorted(tours, key=lambda t: -t['fees']))
    print(f'  {season}: {n} teams, fees ${fees:,.2f}, cash ${cash:,.2f}, round 2 {len(R[2])}, round 3 {len(R[3])}, final {len(R[4])}')
    return out


# ------------------------------------------------------------------ hall of fame
def standings_roster(row):
    """The owner's lineup in a final, from its standings export (None if there is no export)."""
    f = os.path.join(STAND, f'contest-standings-{row.Contest_Key}.csv')
    if not os.path.exists(f):
        return None
    s = pd.read_csv(f, encoding='utf-8-sig', usecols=range(6)).dropna(subset=['Rank'])
    mine = s[s.EntryName.astype(str).str.lower().str.split(' ').str[0] == OWNER]
    if isinstance(row.suffix, str):
        mine = mine[mine.EntryName.str.contains(re.escape(f'({row.suffix})'))]
    if len(mine) != 1:
        print(f'  standings {os.path.basename(f)}: {len(mine)} rows of yours for {row.Entry}')
        return None
    return [(slot, name) for slot, name in SLOT_RE.findall(mine.Lineup.iloc[0])]


def score_roster(players, W, posmap):
    """weekly DraftKings best-ball points (weeks 1-17) and per-player points for a roster of (pos, name)"""
    keys = [norm_name(n) for _, n in players]
    pos = np.array([POS_CODE.get(p, -1) for p, _ in players])
    pts = np.zeros((17, len(keys)))
    for j, k in enumerate(keys):
        x = W.get(k)
        if x is not None:
            for wk, v in x.items():
                if 1 <= wk <= 17:
                    pts[wk - 1, j] = v
    tot, used = best_ball(pts, pos, 'dk', return_used=True)
    return keys, pts, tot, used


def other_positions(season):
    """positions from the other seasons' stats, for a player with no games in this one"""
    out = {}
    for f in sorted(glob.glob(os.path.join(NFLVERSE, 'stats_player_week_*.csv'))):
        y = int(re.search(r'(\d{4})', os.path.basename(f)).group(1))
        if y != season:
            w = pd.read_csv(f, usecols=['player_display_name', 'position'])
            out.update(w.assign(key=w.player_display_name.map(norm_name)).groupby('key').position
                       .agg(lambda s: s.mode().iat[0]).to_dict())
    # players with no NFL games in any season (Jarquez Hunter): DraftKings' own position from the roster exports
    lay = os.path.join(PROC, 'dk_layout.parquet')
    if os.path.exists(lay):
        L = pd.read_parquet(lay, columns=['player', 'pos']).dropna().drop_duplicates('player')
        for n, p in zip(L.player, L.pos):
            out.setdefault(norm_name(n), p)
    return {k: v for k, v in out.items() if v in POS_CODE}


def hall_of_fame(h):
    S = h[~h.playoff & (h.season >= FIRST)]
    fin = S[S['round'] == 4].sort_values(['season', 'Place'])
    stats = {}
    out = []
    for row in fin.itertuples():
        season = int(row.season)
        if season not in stats:
            w = load_weekly(season)
            stats[season] = (w.groupby(['key', 'week']).dk.sum().unstack().apply(lambda r: r.dropna().to_dict(), axis=1).to_dict(),
                             w.groupby('key').position.agg(lambda s: s.mode().iat[0]).to_dict())
        W, posmap = stats[season]
        posmap = {**other_positions(season), **posmap}
        entry = dict(season=season, contest=row.tk, entry=row.suffix.replace('/', ' of ') if isinstance(row.suffix, str) else '',
                     place=int(row.Place), size=int(row.Contest_Entries), pts=r2(row.Points), prize=r2(row.cash),
                     seat=r2(row.fee), pool=r2(row.pool), paid=int(row.Places_Paid) if pd.notna(row.Places_Paid) else None)
        players, label = None, None
        if season < SEASON:
            ros = standings_roster(row)
            if ros:
                players = [(slot if slot in POS_CODE else posmap.get(norm_name(n), ''), n) for slot, n in ros]
        else:
            # the current season: the owner's lineups still alive, from the roster exports, matched by week-17 points
            lay = pd.read_parquet(os.path.join(PROC, 'dk_layout.parquet'))
            r2t = pd.read_parquet(os.path.join(PROC, 'dk_round2.parquet'))
            for tid in r2t.team_id[r2t.advanced_w16]:
                t = lay[(lay.team_id == tid) & (lay.slot_order >= 0)]
                cand = [(p, n) for p, n in zip(t.pos, t.player)]
                _, _, tot, _ = score_roster(cand, W, posmap)
                if cents(tot[16]) == cents(row.Points):
                    players, label = cand, tid
        if players:
            unknown = [n for p, n in players if p not in POS_CODE]
            if unknown:
                print('  no position for', unknown)
            keys, pts, tot, used = score_roster(players, W, posmap)
            entry['team'] = label
            entry['weeks'] = [r2(v) for v in tot]
            entry['check_final'] = cents(tot[16]) == cents(row.Points)
            path = []
            X = S[S.season == season]
            for rnd in (1, 2, 3):
                if rnd == 1:
                    # a week's row: the owner's row with the same points to the cent. Two of the owner's lineups can
                    # score the same in a week; then the place is known only if their rows agree on it.
                    got, matched = [], 0
                    for wk in range(1, 15):
                        m = X[(X['round'] == 1) & (X.week == wk) & (X.Points.map(cents) == cents(tot[wk - 1]))]
                        if wk == 1:
                            m = m[m.tk == row.tk]
                        matched += len(m) > 0
                        got.append(int(m.Place.iloc[0]) if len(m) and m.Place.nunique() == 1 else None)
                        if wk == 1:
                            w1 = m.iloc[0] if len(m) and m.fee.nunique() == 1 else None
                    known = [p for p in got if p is not None]
                    path.append(dict(round=ROUND_NAME[1], pts=r2(tot[:14].sum()), weeks_found=matched, places=got,
                                     avg_place=r2(np.mean(known)) if known else None, top2=int(sum(p <= 2 for p in known)),
                                     fee=r2(w1.fee) if w1 is not None else None, cash=0.0))
                    entry['fee'] = r2(w1.fee) if w1 is not None else None
                else:
                    m = X[(X['round'] == rnd) & (X.tk == row.tk) & (X.Points.map(cents) == cents(tot[ROUND_WEEK[rnd] - 1]))]
                    if len(m) == 1:
                        g = m.iloc[0]
                        path.append(dict(round=ROUND_NAME[rnd], place=int(g.Place), size=int(g.Contest_Entries), pts=r2(g.Points),
                                         cash=r2(g.cash), ticket=r2(g.ticket)))
                    else:
                        path.append(dict(round=ROUND_NAME[rnd], missing=True, candidates=int(len(m))))
            path.append(dict(round=ROUND_NAME[4], place=int(row.Place), size=int(row.Contest_Entries), pts=r2(row.Points), cash=r2(row.cash)))
            entry['path'] = path
            entry['won'] = r2(sum((p.get('cash') or 0) for p in path))
            roster = []
            for j, (p, n) in enumerate(players):
                roster.append(dict(name=n, pos=p, season_pts=r2(pts[:14, j].sum()), r1_used=int(used[:14, j].sum()),
                                   w15=r2(pts[14, j]), w16=r2(pts[15, j]), w17=r2(pts[16, j]),
                                   c15=bool(used[14, j]), c16=bool(used[15, j]), c17=bool(used[16, j])))
            entry['roster'] = sorted(roster, key=lambda r: (-r['c17'], -(r['w17'] or 0)))
            print(f"  final {season} {row.tk} {entry['entry']}: place {row.Place} of {row.Contest_Entries}, ${row.cash:,.0f}; "
                  f"week 17 scored {tot[16]:.2f} vs DraftKings {row.Points:.2f}; rounds found: "
                  f"{[p.get('weeks_found', not p.get('missing')) for p in path]}")
        else:
            entry['won'] = r2(row.cash)
            print(f'  final {season} {row.tk} {entry["entry"]}: no roster (no standings export in {STAND})')
        out.append(entry)
    return out


def alive_now(h):
    """current-season lineups still playing: while a round is being played (its week not over), its rows; once it
    is over, the rows holding a ticket to the next round. Each with the round before's place and the seat's worth."""
    X = h[~h.playoff & (h.season == SEASON)]
    if X.empty:
        return []
    last = int(X['round'].max())
    label = {}
    for rnd in (2, 3, 4):
        f = os.path.join(PROC, f'dk_round{rnd}.parquet')
        if os.path.exists(f):
            R = pd.read_parquet(f).dropna(subset=['team_id'])
            label.update(dict(zip(R.entry_key.astype(str), R.team_id)))
    if last >= 2 and not week_complete(ROUND_WEEK[last]):
        prev = {label.get(r.Entry_Key): r for r in X[X['round'] == last - 1].itertuples() if label.get(r.Entry_Key)}
        out = []
        for r in X[X['round'] == last].itertuples():
            team = label.get(r.Entry_Key)
            p = prev.get(team)
            out.append(dict(team=team, contest=r.tk, round=ROUND_NAME[last], last_round=ROUND_NAME[last - 1],
                            ticket=r2(p.ticket) if p is not None else None,
                            last_place=int(p.Place) if p is not None else None, last_size=int(p.Contest_Entries) if p is not None else None,
                            last_pts=r2(p.Points) if p is not None else None))
        return out
    if last >= 4:
        return []
    T = X[(X['round'] == last) & (X.ticket > 0)]
    return [dict(team=label.get(r.Entry_Key), contest=r.tk, round=ROUND_NAME[last + 1], last_round=ROUND_NAME[last], ticket=r2(r.ticket),
                 last_place=int(r.Place), last_size=int(r.Contest_Entries), last_pts=r2(r.Points)) for r in T.itertuples()]


def playoff_contests(h):
    P = h[h.playoff & (h.season >= FIRST - 1)]
    out = []
    for s, X in P.groupby('season'):
        r1 = X[X['round'] == 1]
        out.append(dict(season=int(s), entries=int(len(r1)), contests=int(r1.tk.nunique()), fees=r2(r1.fee.sum()),
                        cash=r2(X.cash.sum()), net=r2(X.cash.sum() - r1.fee.sum()),
                        later=int((X['round'] > 1).sum()), months=sorted(set(X.date.dt.strftime('%b %Y')))))
    return out


def main():
    h = load()
    S = h[~h.playoff & (h.season >= FIRST)]
    print('season-long rows by season and round:', S.groupby(['season', 'round']).size().to_dict())
    seasons = [season_summary(s, X, s == SEASON) for s, X in S.groupby('season')]
    fame = hall_of_fame(h)
    alive = alive_now(h)
    J = dict(built=pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%dT%H:%M:%SZ'),
             history_through=S.day.max(), seasons=seasons, fame=fame, alive=alive, playoffs=playoff_contests(h))
    s = json.dumps(J, indent=1, default=str)
    assert not re.search(r'\d{9,}', s), 'a 9+ digit number (an entry or contest key?) in seasons.json'
    assert OWNER not in s.lower(), 'username in seasons.json'
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write(s)
    print('wrote', OUT, f'({len(seasons)} seasons, {len(fame)} finalists, {len(alive)} alive)')


if __name__ == '__main__':
    main()
