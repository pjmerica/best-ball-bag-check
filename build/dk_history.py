"""DraftKings' own record of every entry: the "contest entry history" CSV the owner downloads
from DraftKings (data/raw/dk_entry_history/; nothing here contacts DraftKings).

DraftKings runs each best-ball pod as a new contest every week, so the file has one row per
lineup per week: that week's best-ball points and the lineup's place in its pod that week. In
round 2 (week 15) it has one row per lineup that reached it: points, place in its 12-team group,
prize, and a ticket for the lineups that went on to week 16. The rows carry no lineup id, so:

  * weeks 1-14: every row is matched to a lineup whose best-ball score that week is the same to
    the cent and whose place in its pod that week is the same (week 9 also by contest key: the
    Milly Metrics book's contests are the week-9 ones). A check of the scoring, and each
    lineup's tournament from the contest names (the roster exports miss 26 lineups).
  * round 2: each row is matched to a lineup that finished top 2 in its pod (then 3rd: wildcard
    spots), by week-15 points to the cent and tournament. If a stat correction moved a score,
    the nearest unmatched advancer in the same tournament within 5 points is taken ('approx').
  * round 3 (week 16) and the final (week 17): each row is matched to a lineup that won a ticket in the round
    before (link_round): by the contest's standings export when one is on file (its EntryId is the row's
    Entry_Key, its lineup names the players), else by tournament when only one such lineup played it, else by
    that week's points to the cent once every game of the week has stats. A row none of these settles stays
    'unresolved' (three Play-Action lineups mid-week, say) and is reported.

Writes (private: they hold entry and contest keys)
  data/processed/dk_hist_weeks.parquet   every 2026 round-1 row with its lineup where it is certain
  data/processed/dk_round2.parquet       every round-2 row with its lineup, place, prize, ticket
  data/processed/dk_round3.parquet       every round-3 row (week 16), the same columns plus `settled`
  data/processed/dk_round4.parquet       every final row (week 17)
and dk_pods_enriched.parquet: enrich_dk.py's pods (dk_pods_enriched_base.parquet) with `contest` / `contest_short` /
`entry_fee` filled for the pods the roster exports did not label (contest_src = 'dk_history'). It reads the base
file, never its own output, so running it again gives the same result.
Other seasons in the file are counted and left alone (to-do in HANDOFF.md).
"""
import glob
import os
import re
import shutil
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import NFLVERSE, PROC, RAW, ROUND_WEEK, SEASON, dk_week_points, load_weekly_2026, norm_name, week_complete  # noqa: E402
from dk_groups import parse_lineup  # noqa: E402

SRC_DIR = os.path.join(RAW, 'dk_entry_history')
OUT_WEEKS = os.path.join(PROC, 'dk_hist_weeks.parquet')
OUT_R2 = os.path.join(PROC, 'dk_round2.parquet')
OUT_LATE = {3: os.path.join(PROC, 'dk_round3.parquet'), 4: os.path.join(PROC, 'dk_round4.parquet')}
PODS_IN = os.path.join(PROC, 'dk_pods_enriched_base.parquet')     # enrich_dk.py
PODS_OUT = os.path.join(PROC, 'dk_pods_enriched.parquet')         # what the later steps read
STAND = os.path.join(RAW, 'dk_standings')
APPROX_PTS = 5.0
MIN_OVERLAP = 0.85


def newest_history():
    files = sorted(glob.glob(os.path.join(SRC_DIR, 'draftkings-contest-entry-history*.csv')), key=os.path.getmtime)
    return files[-1] if files else None


def tkey(s):
    """Tournament key from a DraftKings contest name: '$20M Millionaire', '$100K Minicamp', ...
    None for the generic 'Weekly Contest' name."""
    if not isinstance(s, str):
        return None
    s = s.replace('NFL Best Ball ', '')
    s = re.sub(r'\((?:Early Bird )?Tournament\)|\(Round \d\)|\(\d+/\d+\)', '', s)
    s = re.sub(r'\[[^\]]*\]', '', s)
    s = re.sub(r'\bRound \d\b|\bWeek \d+\b', '', s)
    s = s.replace('Play Action', 'Play-Action')
    s = re.sub(r'\s+', ' ', s).strip()
    return None if s.startswith('Weekly Contest') else s


def money(s):
    return s.astype(str).str.replace(r'[$,]', '', regex=True).astype(float)


def nfl_week(dates):
    """NFL week of each contest date: the first week with a game on or after it."""
    g = pd.read_csv(os.path.join(NFLVERSE, 'games.csv'), usecols=['season', 'week', 'gameday', 'game_type'])
    g = g[(g.season == SEASON) & (g.game_type == 'REG')]
    last = g.groupby('week').gameday.max().sort_index()
    out = []
    for d in pd.to_datetime(dates).dt.strftime('%Y-%m-%d'):
        later = last[last >= d]
        out.append(int(later.index[0]) if len(later) else None)
    return out


def standings_lineups(entry_keys):
    """{Entry_Key: set of player keys} for the owner's entries found in any standings export on file
    (data/raw/dk_standings/contest-standings-{Contest_Key}.csv; its EntryId is the history's Entry_Key)"""
    want, out = set(entry_keys), {}
    for f in sorted(glob.glob(os.path.join(STAND, 'contest-standings-*.csv'))):
        try:
            x = pd.read_csv(f, usecols=lambda c: c in ('EntryId', 'Lineup'), dtype=str)
        except (ValueError, KeyError):
            continue
        if 'EntryId' not in x:
            continue
        for r in x[x.EntryId.isin(want) & x.Lineup.notna()].itertuples():
            out[r.EntryId] = {norm_name(n) for n, _ in parse_lineup(r.Lineup, {})}
    return out


def link_round(rnd, R, pool, tk_of, w):
    """Give each history row of round `rnd` (3: week 16, 4: the final) one of the lineups in `pool` (those holding
    a ticket to it). In order: the contest's standings export ('standings export'); the only lineup of the pool in
    that tournament ('tournament'); that week's points to the cent once the week's stats are complete ('exact');
    the nearest within APPROX_PTS ('approx'). Returns {row index: (team_id, how)} and the week's points."""
    week = ROUND_WEEK[rnd]
    done = week_complete(week)
    pts = dk_week_points(pool, week, w) if done else {}
    lay = pd.read_parquet(os.path.join(PROC, 'dk_layout.parquet'))
    keys = {t: set(lay.key[(lay.team_id == t) & (lay.slot_order >= 0)]) for t in pool}
    std = standings_lineups(R.Entry_Key)
    assign = {}

    def free(r):
        taken = {t for t, _ in assign.values()}
        return [t for t in pool if t not in taken and (pd.isna(tk_of.get(t)) or tk_of.get(t) == r.tk)]

    for r in R.itertuples():
        got = std.get(r.Entry_Key)
        if got:
            hit = [t for t in pool if keys[t] and len(got & keys[t]) / len(keys[t]) >= MIN_OVERLAP]
            if len(hit) == 1:
                assign[r.Index] = (hit[0], 'standings export')
    changed = True
    while changed:
        changed = False
        for r in R.itertuples():
            if r.Index in assign:
                continue
            c = free(r)
            if len(c) == 1:
                assign[r.Index], changed = (c[0], 'tournament'), True
            elif pts:
                c = [t for t in c if round(pts.get(t, -1) * 100) == round(r.Points * 100)]
                if len(c) == 1:
                    assign[r.Index], changed = (c[0], 'exact'), True
    if pts:
        for r in R.itertuples():
            if r.Index in assign:
                continue
            d = {t: abs(pts[t] - r.Points) for t in free(r) if t in pts}
            if d and min(d.values()) <= APPROX_PTS:
                t = min(d, key=d.get)
                assign[r.Index] = (t, f'approx ({pts[t] - r.Points:+.2f})')
    return assign, pts, done


def late_round(rnd, h, pool, tk_of, w):
    """round 3 or the final: the rows, their lineups and results, written to OUT_LATE[rnd]. Returns the table."""
    R = h[h['round'] == rnd].copy()
    if R.empty:
        print(f'round {rnd} (week {ROUND_WEEK[rnd]}): no rows in this history yet'
              + (f'; {len(pool)} lineups hold a ticket to it' if pool else ''))
        return None
    assign, pts, done = link_round(rnd, R, pool, tk_of, w)
    R['team_id'] = pd.Series({i: t for i, (t, _) in assign.items()}, dtype=object)
    R['match'] = pd.Series({i: m for i, (_, m) in assign.items()}, dtype=object).reindex(R.index).fillna('unresolved')
    R['our_points'] = R.team_id.map(pts)
    R['cash'] = money(R.Winnings_Non_Ticket)
    R['ticket'] = money(R.Winnings_Ticket)
    R['advanced'] = R.ticket > 0
    R['fee'] = money(R.Entry_Fee)
    R['settled'] = done or bool((R.cash > 0).any() or R.advanced.any())
    lost = sorted(set(pool) - set(R.team_id.dropna()))
    print(f'round {rnd} (week {ROUND_WEEK[rnd]}): {len(R)} entries; {R.match.value_counts().to_dict()}; '
          f'{"settled" if R.settled.iat[0] else "not settled yet (live places)"}; '
          f'places {R.Place.value_counts().sort_index().to_dict()}; cash ${R.cash.sum():,.2f}, tickets ${R.ticket.sum():,.2f}'
          + (f'; ticket holders without a row: {lost}' if lost else ''))
    if (R.match == 'unresolved').any():
        print('  unresolved:', R.loc[R.match == 'unresolved', 'tk'].value_counts().to_dict(),
              '(several of your lineups in one tournament: settled by points once the week has stats, or by a standings export)')
    assert R.team_id.dropna().is_unique, f'a lineup matched two round-{rnd} rows'
    keep = ['team_id', 'tk', 'Entry', 'Entry_Key', 'Contest_Key', 'Contest_Date_EST', 'Points', 'our_points', 'match',
            'Place', 'Contest_Entries', 'cash', 'ticket', 'advanced', 'fee', 'settled']
    out = R[keep].rename(columns={'tk': 'tournament', 'Entry': 'contest_name', 'Entry_Key': 'entry_key',
                                  'Contest_Key': 'contest_key', 'Contest_Date_EST': 'contest_date', 'Points': 'points',
                                  'Place': 'place', 'Contest_Entries': 'group_size'})
    out.to_parquet(OUT_LATE[rnd], index=False)
    return out


def main():
    if not os.path.exists(PODS_IN):
        raise SystemExit(f'{os.path.relpath(PODS_IN, PROC)} is missing: run enrich_dk.py first')
    src = newest_history()
    if not src:
        print('no DraftKings entry history in', SRC_DIR, '(download it from DraftKings > My Contests > History)')
        shutil.copyfile(PODS_IN, PODS_OUT)
        return
    h = pd.read_csv(src, dtype={'Entry_Key': str, 'Contest_Key': str})
    print('DraftKings entry history:', os.path.basename(src), len(h), 'rows')
    h['year'] = pd.to_datetime(h.Contest_Date_EST).dt.year
    bb = h[(h.Sport == 'NFL') & (h.Game_Type == 'Best Ball')]
    other = bb[(bb.Contest_Date_EST < f'{SEASON}-08-01') | (bb.Contest_Date_EST >= f'{SEASON + 1}-03-01')]
    print('other best-ball seasons in the file (left for later):', other.groupby('year').size().to_dict())
    h = bb[(bb.Contest_Date_EST >= f'{SEASON}-08-01') & (bb.Contest_Date_EST < f'{SEASON + 1}-03-01')].copy()
    h['round'] = np.where(h.Entry.str.contains(r'\(Round \d\)'), h.Entry.str.extract(r'\(Round (\d)\)')[0].fillna(1), 1).astype(int)
    h['week'] = nfl_week(h.Contest_Date_EST)
    for rnd, wk in ROUND_WEEK.items():
        h.loc[h['round'] == rnd, 'week'] = wk
    h['tk'] = h.Entry.map(tkey)

    tw = np.load(os.path.join(PROC, 'dk_team_weeks.npy'))
    teams = pd.read_parquet(os.path.join(PROC, 'dk_teams.parquet'))
    pods = pd.read_parquet(PODS_IN)
    teams['ti'] = np.arange(len(teams))
    n_w = tw.shape[1]
    wrank = np.stack([pd.DataFrame({'p': teams.pod_id, 's': tw[:, k]}).groupby('p').s.rank(ascending=False, method='min').values
                      for k in range(n_w)], 1)
    me = teams[teams.is_me].merge(pods[['pod_id', 'contest', 'contest_short', 'contest_key']], on='pod_id', how='left')
    me['tk_export'] = me.contest.where(~me.contest.fillna('').str.contains('not in roster export')).map(tkey)
    cents = np.round(tw * 100).astype(np.int64)

    # ------------------------------------------------------------ round 1: weeks 1-14
    r1 = h[h['round'] == 1].copy()
    r1['fee'] = money(r1.Entry_Fee)      # the real entry fee, on each lineup's week-1 row only
    ck_pod = dict(zip(pods.contest_key.astype(str), pods.pod_id))
    links, any_match = [], 0
    for w, R in r1.groupby('week'):
        col, rk = cents[me.ti, w - 1], wrank[me.ti, w - 1]
        for r in R.itertuples():
            v = int(round(r.Points * 100))
            any_match += bool((col == v).any())
            c = np.flatnonzero((col == v) & (rk == r.Place))
            if r.Contest_Key in ck_pod:          # the book's contests: certain
                c = np.flatnonzero(me.pod_id.values == ck_pod[r.Contest_Key])
            if len(c) == 1:
                links.append(dict(week=w, team_id=me.team_id.iat[c[0]], entry_key=r.Entry_Key, contest_key=r.Contest_Key,
                                  points=r.Points, place=r.Place, entry=r.Entry, tk=r.tk, fee=r.fee))
    L = pd.DataFrame(links)
    print(f'round 1: {len(r1)} weekly rows; {any_match} have one of your lineups scoring the same that week to the cent; '
          f'{len(L)} linked to exactly one lineup (points + weekly place)')
    names = L.dropna(subset=['tk']).groupby('team_id').tk.agg(lambda s: sorted(set(s)))
    me['tk_hist'] = me.team_id.map(lambda t: names[t][0] if t in names.index and len(names[t]) == 1 else None)
    both = me.dropna(subset=['tk_hist', 'tk_export'])
    print(f'tournament from the history: {me.tk_hist.notna().sum()} lineups; agrees with the roster export for '
          f'{(both.tk_hist == both.tk_export).sum()} of {len(both)}')
    assert (both.tk_hist == both.tk_export).all(), 'history and roster export disagree on a tournament'
    me['tk'] = me.tk_export.fillna(me.tk_hist)

    # ------------------------------------------------------------ round 2: week 15
    r2 = h[h['round'] == 2].copy()
    c15 = cents[me.ti, 14]
    top2 = me.advanced.values
    third = (me['rank'] == 3).values
    assign, how = {}, {}
    for tier, pool in (('exact', top2), ('exact wildcard', third)):
        changed = True
        while changed:
            changed = False
            for r in r2.itertuples():
                if r.Index in assign:
                    continue
                ok = pool & (c15 == int(round(r.Points * 100))) & (me.tk.isna() | (me.tk == r.tk)).values
                ok &= ~me.team_id.isin(assign.values()).values
                c = np.flatnonzero(ok)
                if len(c) == 1:
                    assign[r.Index], how[r.Index] = me.team_id.iat[c[0]], tier
                    changed = True
    for r in r2.itertuples():                    # stat corrections: nearest advancer in the tournament
        if r.Index in assign:
            continue
        ok = top2 & (me.tk.isna() | (me.tk == r.tk)).values & ~me.team_id.isin(assign.values()).values
        d = np.where(ok, np.abs(c15 / 100 - r.Points), np.inf)
        if d.min() <= APPROX_PTS:
            assign[r.Index], how[r.Index] = me.team_id.iat[int(d.argmin())], f'approx ({d.min():+.2f})'
    r2['team_id'] = pd.Series(assign)
    r2['match'] = pd.Series(how)
    mi = me.set_index('team_id')
    r2['r1_rank'] = r2.team_id.map(mi['rank'])
    r2['wildcard'] = r2.r1_rank > 2
    r2['our_points'] = r2.team_id.map(dict(zip(me.team_id, c15 / 100)))
    r2['cash'] = money(r2.Winnings_Non_Ticket)
    r2['ticket'] = money(r2.Winnings_Ticket)
    r2['advanced_w16'] = r2.ticket > 0
    r2['tournament'] = r2.tk
    r2['fee_r2'] = money(r2.Entry_Fee)
    miss = r2.team_id.isna().sum()
    adv_ids = set(me.team_id[me.advanced])
    lost = sorted(adv_ids - set(r2.team_id.dropna()))
    print(f'round 2: {len(r2)} entries; matched {len(r2) - miss} ({r2.match.value_counts().to_dict()}); '
          f'wildcards {r2.team_id[r2.wildcard].tolist()}; top-2 advancers without a round-2 row: {lost}')
    print(f'  week 16 tickets {int(r2.advanced_w16.sum())}; places {r2.Place.value_counts().sort_index().to_dict()}; '
          f'cash ${r2.cash.sum():,.2f}, tickets ${r2.ticket.sum():,.2f}')
    assert miss == 0, f'{miss} round-2 rows not matched to a lineup'
    assert r2.team_id.is_unique, 'a lineup matched two round-2 rows'

    # ------------------------------------------------------------ round 3 (week 16) and the final (week 17)
    w = load_weekly_2026()
    tk_of = dict(zip(me.team_id, me.tk))
    pool = sorted(r2.team_id[r2.advanced_w16])
    r3 = late_round(3, h, pool, tk_of, w)
    if r3 is not None:
        pool4 = sorted(r3.team_id[r3.advanced].dropna())
        if (r3.advanced & r3.team_id.isna()).any():      # a ticket on a row not linked yet: any of its candidates
            pool4 = sorted(set(pool4) | set(pool) - set(r3.team_id.dropna()))
        late_round(4, h, pool4, tk_of, w)

    # ------------------------------------------------------------ labels for the unlabelled pods
    full = L.dropna(subset=['tk']).groupby('team_id').entry.first()
    lab = me[me.contest.fillna('').str.contains('not in roster export') | me.contest.isna()].copy()
    tk_r2 = dict(zip(r2.team_id, r2.tk))
    lab['tk_new'] = lab.tk_hist.fillna(lab.team_id.map(tk_r2))
    # a lineup whose week-1 row tied with another of yours stays unlabelled; by elimination, when the week-1 rows of
    # exactly one tournament outnumber the lineups labelled with it by the number still unlabelled (P464-10: Millionaire)
    w1n = r1[r1.week == 1].tk.value_counts()
    lab_tk = me.set_index('team_id').tk.copy()
    lab_tk.update(lab.set_index('team_id').tk_new.dropna())
    left = lab[lab.tk_new.isna()]
    gap = w1n - lab_tk.value_counts().reindex(w1n.index).fillna(0)
    gap = gap[gap > 0]
    if len(left) and len(gap) == 1 and gap.iat[0] == len(left):
        lab.loc[left.index, 'tk_new'] = gap.index[0]
        print(f'labelled by elimination (week-1 rows per tournament): {left.team_id.tolist()} -> {gap.index[0]}')
    elif len(left):
        print(f'still unlabelled: {left.team_id.tolist()}; week-1 rows over labelled lineups: {gap.to_dict()}')
    known = pods.dropna(subset=['contest']).copy()
    known = known[~known.contest.str.contains('not in roster export')]
    known['tk'] = known.contest.map(tkey)
    by_tk = known.groupby('tk').agg(contest=('contest', lambda s: s.value_counts().index[0]),
                                    entry_fee=('entry_fee', lambda s: s.dropna().value_counts().index[0] if s.notna().any() else np.nan))
    pods['contest_src'] = np.where(pods.contest.fillna('').str.contains('not in roster export'), 'weekly name', 'roster export')
    n_fix = 0
    for x in lab.dropna(subset=['tk_new']).itertuples():
        i = pods.index[pods.pod_id == x.pod_id][0]
        if x.tk_new in by_tk.index:
            pods.at[i, 'contest'] = by_tk.at[x.tk_new, 'contest']
            pods.at[i, 'entry_fee'] = by_tk.at[x.tk_new, 'entry_fee']
        else:
            nm = full.get(x.team_id) or x.tk_new
            pods.at[i, 'contest'] = re.sub(r'\s*Week \d+', '', nm)
        pods.at[i, 'contest_src'] = 'dk_history'
        n_fix += 1
    pods['contest_short'] = (pods.contest.str.replace('NFL Best Ball ', '', regex=False)
                             .str.replace(r'\s*\((Early Bird )?Tournament\)', '', regex=True)
                             .str.replace(r'\s*\[[^\]]*\]', '', regex=True).str.strip())
    print(f'labelled {n_fix} pods the roster exports missed:', lab.tk_new.value_counts(dropna=False).to_dict())

    # entry fees the roster exports lack: the lineup's week-1 row, else its tournament's usual fee
    w1fee = L[(L.week == 1) & (L.fee > 0)].groupby('team_id').fee.first()
    my_pod = dict(zip(me.team_id, me.pod_id))
    pf = pods.set_index('pod_id')
    chk = [(pf.at[my_pod[t], 'entry_fee'], f) for t, f in w1fee.items() if pd.notna(pf.at[my_pod[t], 'entry_fee'])]
    print(f'entry fee on the week-1 row agrees with the roster export for {sum(a == b for a, b in chk)} of {len(chk)} lineups')
    pods['fee_src'] = np.where(pods.entry_fee.notna(), 'roster export', None)
    t_of_pod = dict(zip(me.pod_id, me.team_id))
    for i in pods.index[pods.entry_fee.isna()]:
        t = t_of_pod.get(pods.at[i, 'pod_id'])
        if t in w1fee.index:
            pods.at[i, 'entry_fee'], pods.at[i, 'fee_src'] = w1fee[t], 'dk_history week 1'
    by_short = pods.dropna(subset=['entry_fee']).groupby('contest_short').entry_fee.agg(lambda s: s.value_counts().index[0])
    for i in pods.index[pods.entry_fee.isna()]:
        c = pods.at[i, 'contest_short']
        if c in by_short.index and 'not in roster export' not in str(pods.at[i, 'contest']):
            pods.at[i, 'entry_fee'], pods.at[i, 'fee_src'] = by_short[c], 'tournament'
    print('entry fees:', pods.fee_src.value_counts(dropna=False).to_dict(), f'total ${pods.entry_fee.sum():,.0f}')
    pods.to_parquet(PODS_OUT, index=False)

    L.to_parquet(OUT_WEEKS, index=False)
    keep = ['team_id', 'tournament', 'Entry', 'Entry_Key', 'Contest_Key', 'Contest_Date_EST', 'Points', 'our_points', 'match',
            'Place', 'Contest_Entries', 'cash', 'ticket', 'advanced_w16', 'fee_r2', 'r1_rank', 'wildcard']
    r2[keep].rename(columns={'Entry': 'contest_name', 'Entry_Key': 'entry_key', 'Contest_Key': 'contest_key',
                             'Contest_Date_EST': 'contest_date', 'Points': 'points', 'Place': 'place',
                             'Contest_Entries': 'group_size'}).to_parquet(OUT_R2, index=False)
    print('wrote', os.path.relpath(OUT_WEEKS, PROC), 'and', os.path.relpath(OUT_R2, PROC))


if __name__ == '__main__':
    main()
