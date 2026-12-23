"""Playoff best ball (the January contests drafted for the NFL playoffs): the "Playoffs" tab.

DraftKings, from the contest entry history (seasons.load): every playoff lineup since January 2024. Two formats:
  * "(Playoff Tournament)": starts in the wild-card round in groups of 6, then the divisional round (groups of 6),
    the conference round (groups of 6) and a Super Bowl final. One lineup per group goes on.
  * "(Divisional-Super Bowl Tournament)": starts in the divisional round in groups of 4, then the conference
    round (groups of 8) and a Super Bowl final.
Round 1 is paid with the entry fee; each later round is entered with the ticket the group win paid, so the fees
are round 1's. Every place in round 2 and later pays some cash. The NFL round of a row comes from its date
(nflverse games.csv), and a lineup's format from the round it started in.

Rosters: DraftKings' exposure exports (data/raw/dk_exposure_past/) hold the playoff drafts made before the export
was taken: 12 of January 2026's 57 lineups (the export of Dec 10, 2025). Each is scored with DraftKings' playoff
lineup, QB, RB, 2 WR, TE and FLEX (all 12 equal DraftKings' wild-card points to the cent with it), from the
nflverse postseason stats, and found in the history by points to the cent.

Underdog: the teams in the owner's old exposure exports come from ud_seasons.json (build/ud_seasons.py; the page
reads that file itself). The teams found in Underdog's public files by username (fetch_ud_public.py user:...) are
read here (ud_public): every round's place in the group, a chance from the points against the real groups, and
each player's Underdog points by round.

Writes docs/data/playoffs.json: no entry or contest keys, no draft ids, no usernames.
"""
import glob
import json
import os
import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DOCS, LINEUPS, NFLVERSE, POS_CODE, RAW, ROOT, best_ball, dk_points, norm_name, ud_points  # noqa: E402
from seasons import load, r2  # noqa: E402

OUT = os.path.join(DOCS, 'data', 'playoffs.json')
EXPORTS = os.path.join(RAW, 'dk_exposure_past')
LINEUPS['dk_po'] = {'QB': 1, 'RB': 1, 'WR': 2, 'TE': 1, 'FLEX': 1, 'SFLEX': 0}
STAGES = ['WC', 'DIV', 'CON', 'SB']
STAGE_NAME = {'WC': 'Wild card', 'DIV': 'Divisional', 'CON': 'Conference', 'SB': 'Super Bowl'}
START_NAME = {'WC': 'Wild card start (groups of 6)', 'DIV': 'Divisional start (groups of 4)'}
DK_POS = {1: 'QB', 2: 'RB', 3: 'WR', 4: 'TE'}


def tour(entry):
    """Tournament name without the round, entry limits and format: '$50K Nickel', '$3M Playoff Millionaire'."""
    s = entry.replace('NFL Best Ball ', '')
    s = re.sub(r'\((?:Playoff Tournament|Divisional-Super Bowl Tournament|Round \d)\)', '', s)
    s = re.sub(r'\[[^\]]*\]', '', s)
    s = re.sub(r'\bRound \d\b', '', s).replace('Play Action', 'Play-Action')
    return re.sub(r'\s+', ' ', s).strip()


def playoff_calendar():
    """{season: [(stage, first gameday, nflverse week)]} for every season with postseason games."""
    g = pd.read_csv(os.path.join(NFLVERSE, 'games.csv'), usecols=['season', 'week', 'gameday', 'game_type'])
    g = g[g.game_type.isin(STAGES)]
    out = {}
    for s, x in g.groupby('season'):
        out[int(s)] = [(st, x[x.game_type == st].gameday.min(), int(x[x.game_type == st].week.min()))
                       for st in STAGES if (x.game_type == st).any()]
    return out


def team_runs():
    """{season: {team: index of its last postseason round (0 WC .. 3 SB), won the Super Bowl}}"""
    g = pd.read_csv(os.path.join(NFLVERSE, 'games.csv'),
                    usecols=['season', 'game_type', 'away_team', 'home_team', 'away_score', 'home_score'])
    g = g[g.game_type.isin(STAGES) & g.home_score.notna()]
    out = {}
    for s, x in g.groupby('season'):
        d = {}
        for r in x.itertuples():
            i = STAGES.index(r.game_type)
            for t in (r.away_team, r.home_team):
                d[t] = max(d.get(t, (-1, False))[0], i), False
            if r.game_type == 'SB':
                w = r.home_team if r.home_score > r.away_score else r.away_team
                d[w] = (3, True)
        out[int(s)] = d
    return out


def label(h):
    P = h[h.playoff].copy()
    cal = playoff_calendar()
    stage = []
    for s, d in zip(P.season, P.day):
        c = cal.get(int(s), [])
        hit = [i for i, (_, first, _) in enumerate(c) if first <= d]
        stage.append(hit[-1] if hit else None)
    P['stage'] = stage
    bad = P[P.stage.isna()]
    if len(bad):
        print('  playoff rows with no NFL round:', bad[['day', 'Entry']].values.tolist())
    P = P[P.stage.notna()].copy()
    P['stage'] = P.stage.astype(int)
    P['start'] = P.stage - (P['round'] - 1)
    odd = P[~P.start.isin([0, 1])]
    if len(odd):
        print('  playoff rows whose start is neither wild card nor divisional:', odd[['day', 'Entry', 'round']].values.tolist())
    P = P[P.start.isin([0, 1])].copy()
    P['tour'] = P.Entry.map(tour)
    r1 = P[P['round'] == 1]
    fmt_named = np.where(r1.Entry.str.contains('Divisional-Super Bowl'), 1, np.where(r1.Entry.str.contains(r'\(Playoff Tournament\)'), 0, -1))
    clash = r1[(fmt_named >= 0) & (fmt_named != r1.start)]
    if len(clash):
        print('  round-1 rows whose name and date disagree on the start:', clash[['day', 'Entry']].values.tolist())
    return P


def group_row(X):
    """how a set of rows did: groups won (the next round's ticket), equal-odds expectation, money"""
    final = X.stage == 3
    return dict(n=int(len(X)), wins=int(((X.ticket > 0) & ~final).sum()), exp=r2((1 / X.Contest_Entries)[~final].sum()),
                cash=r2(X.cash.sum()), pts=r2(X.Points.mean()) if len(X) else None)


def season_rows(P):
    out = []
    for s, X in P.groupby('season'):
        r1 = X[X['round'] == 1]
        fees, cash = float(r1.fee.sum()), float(X.cash.sum())
        later = X[(X['round'] > 1) & (X.stage < 3)]
        fin = X[X.stage == 3]
        rounds = []
        for (st, rd), Y in X.groupby(['start', 'round']):
            stg = int(st) + int(rd) - 1
            rounds.append(dict(start=STAGES[int(st)], round=int(rd), stage=STAGES[stg], **group_row(Y),
                               sizes=sorted({int(v) for v in Y.Contest_Entries})))
        out.append(dict(
            season=int(s), label='Jan ' + str(int(s) + 1), months=sorted(set(X.date.dt.strftime('%b %Y'))),
            lineups=int(len(r1)), wc=int((r1.start == 0).sum()), div=int((r1.start == 1).sum()), contests=int(r1.tour.nunique()),
            fees=r2(fees), cash=r2(cash), net=r2(cash - fees), roi=r2((cash - fees) / fees * 100) if fees else None,
            r1=group_row(r1), later=group_row(later), finals=int(len(fin)),
            best_final=(dict(place=int(fin.Place.min()), size=int(fin.Contest_Entries.max()), cash=r2(fin.cash.sum()))
                        if len(fin) else None),
            rounds=rounds))
    return out


def contest_rows(P):
    out = []
    for (s, st, t), X in P.groupby(['season', 'start', 'tour']):
        r1 = X[X['round'] == 1]
        if not len(r1):
            print(f'  {s} {t}: later rounds with no round-1 row')
            continue
        R = {r: X[X['round'] == r] for r in (2, 3, 4)}
        fees = float(r1.fee.sum())
        fin = X[X.stage == 3]
        out.append(dict(season=int(s), label='Jan ' + str(int(s) + 1), tournament=t, start=STAGES[int(st)],
                        fee=r2(r1.fee.median()), lineups=int(len(r1)), group=int(r1.Contest_Entries.max()),
                        wins=int((r1.ticket > 0).sum()), exp=r2((1 / r1.Contest_Entries).sum()),
                        r2=int(len(R[2])), r3=int(len(R[3])), r4=int(len(R[4])),
                        final=(f'{int(fin.Place.min())} of {int(fin.Contest_Entries.max())}' if len(fin) else None),
                        best_pts=r2(r1.Points.max()), fees=r2(fees), cash=r2(X.cash.sum()), net=r2(X.cash.sum() - fees)))
    return out


def runs(P):
    """every lineup that won its first group: its later rounds. A lineup's rows are linked round to round when one
    row of the round before won its group and one row is in the next (true for every run so far)."""
    out = []
    for (s, st, t), X in P.groupby(['season', 'start', 'tour']):
        R = {r: X[X['round'] == r].sort_values('Place') for r in (1, 2, 3, 4)}
        for r2row in R[2].itertuples():
            path = [dict(stage=STAGES[int(st)], won=True, place=1)]
            cur, rd = r2row, 2
            while cur is not None:
                path.append(dict(stage=STAGES[int(cur.stage)], place=int(cur.Place), size=int(cur.Contest_Entries),
                                 pts=r2(cur.Points), cash=r2(cur.cash), ticket=r2(cur.ticket)))
                nxt = None
                if cur.ticket > 0 and rd < 4:
                    winners = R[rd][R[rd].ticket > 0]
                    following = R[rd + 1]
                    if len(winners) == 1 and len(following) == 1:
                        nxt = next(following.itertuples())
                    elif len(following):
                        print(f'  {s} {t}: {len(winners)} round-{rd} winners, {len(following)} round-{rd + 1} rows: not linked')
                cur, rd = nxt, rd + 1
            out.append(dict(season=int(s), label='Jan ' + str(int(s) + 1), tournament=t, start=STAGES[int(st)],
                            path=path, cash=r2(sum(p.get('cash') or 0 for p in path)),
                            depth=len(path), last=path[-1]['stage']))
    out.sort(key=lambda r: (-r['depth'], -(r['cash'] or 0)))
    return out


def post_stats(season):
    f = os.path.join(NFLVERSE, f'stats_player_week_{season}.csv')
    if not os.path.exists(f):
        return None, None
    w = pd.read_csv(f, low_memory=False)
    w = w[w.season_type == 'POST'].copy()
    w['key'] = w.player_display_name.map(norm_name)
    w['dk'] = dk_points(w)
    pts = w.groupby(['key', 'week']).dk.sum().unstack()
    team = w.groupby('key').team.last().to_dict()
    reg = pd.read_csv(f, usecols=['player_display_name', 'team', 'season_type', 'week'], low_memory=False)
    reg = reg[reg.season_type == 'REG'].sort_values('week')
    for k, t in zip(reg.player_display_name.map(norm_name), reg.team):
        team.setdefault(k, t)
    return pts, team


def rosters(P):
    """the playoff drafts in DraftKings' exposure exports (newest copy per draft), scored and matched"""
    parts = []
    for f in sorted(glob.glob(os.path.join(EXPORTS, '*.csv'))):
        x = pd.read_csv(f, dtype={'draftId': str})
        parts.append(x[x.contestName.str.contains(r'\((?:Playoff|Divisional-Super Bowl) Tournament\)')].assign(file=os.path.basename(f)))
    if not parts:
        return [], {}
    x = pd.concat(parts, ignore_index=True)
    x = x[x.file == x.groupby('draftId').file.transform('max')]
    x['drafted'] = pd.to_datetime(x.groupby('draftId').timestamp.transform('min').str[:19])
    x['season'] = np.where(x.drafted.dt.month >= 3, x.drafted.dt.year, x.drafted.dt.year - 1)
    cal = playoff_calendar()
    exits = team_runs()
    out, stats_used = [], {}
    order = x.groupby('draftId').drafted.min().sort_values()
    for n, d in enumerate(order.index, 1):
        g = x[x.draftId == d].sort_values('pick')
        s = int(g.season.iat[0])
        pts, team = post_stats(s)
        if pts is None:
            print(f'  {s} playoff roster: no nflverse stats for that season yet')
            continue
        stages = [c[0] for c in cal.get(s, [])] or STAGES
        weeks = [wk for _, _, wk in cal[s]] if s in cal else [19, 20, 21, 22]     # 17-game seasons: wild card = week 19
        names = (g['first'].fillna('') + ' ' + g['last'].fillna('')).str.strip().tolist()
        keys = [norm_name(v) for v in names]
        pos = [DK_POS.get(int(p)) for p in g.positionId]
        M = np.array([[float(pts.at[k, wk]) if k in pts.index and wk in pts.columns and pd.notna(pts.at[k, wk]) else 0.0
                       for k in keys] for wk in weeks])
        tot, used = best_ball(M, np.array([POS_CODE.get(p, -1) for p in pos]), 'dk_po', return_used=True)
        contest = g.contestName.iat[0]
        start = 1 if 'Divisional-Super Bowl' in contest else 0
        t = tour(contest)
        X = P[(P.season == s) & (P.tour == t) & (P.start == start)]
        played = bool((P.season == s).any())        # False before the January contests start
        path, matched = [], (True if played else None)
        for rd in (1, 2, 3, 4):
            stg = start + rd - 1
            if stg > 3:
                break
            cand = X[(X['round'] == rd) & ((X.Points - tot[stg]).abs() < 0.005)]
            if rd == 1:
                cand = cand[cand.Entry == contest]
            if len(cand) == 0:
                if rd == 1 and played:
                    matched = False
                break
            row = cand.iloc[0]
            same = cand[(cand.Place != row.Place)]
            path.append(dict(stage=STAGES[stg], place=int(row.Place), size=int(row.Contest_Entries), pts=r2(row.Points),
                             cash=r2(cand.cash.mean()), ticket=r2(cand.ticket.mean()), tie=int(len(cand)) if len(cand) > 1 else None,
                             places_differ=bool(len(same))))
            if not (row.ticket > 0):
                break
        players = []
        for j, (nm, k, p) in enumerate(zip(names, keys, pos)):
            tm = team.get(k)
            ex = exits.get(s, {}).get(tm)
            players.append(dict(name=nm, pos=p, pick=int(g.pick.iat[j]), team=tm,
                                out=(STAGE_NAME[STAGES[ex[0]]] if ex else None), champ=bool(ex and ex[1]),
                                pts=[r2(v) for v in M[:, j]], used=[bool(v) for v in used[:, j]],
                                total=r2(M[:, j].sum()), counted=r2((M[:, j] * used[:, j]).sum())))
        code = f'D{str(s)[2:]}P-{n:02d}'
        out.append(dict(code=code, season=s, label='Jan ' + str(s + 1), tournament=t, start=STAGES[start],
                        drafted=str(g.drafted.iat[0].date()), fee=r2(g.fee.iat[0]), matched=matched,
                        weeks=[r2(v) for v in tot] if played else None, stages=stages, path=path, players=players,
                        cash=r2(sum((p.get('cash') or 0) for p in path))))
        stats_used[s] = True
        print(f'  {code} {t}: {" / ".join(f"{STAGES[i]} {v:.2f}" for i, v in enumerate(tot))}; '
              + (' -> '.join(f"{q['stage']} {q['place']} of {q['size']}" for q in path) if matched
                 else 'not played yet' if matched is None else 'NOT FOUND in the history'))
    return out, stats_used


def player_rows(R):
    """players across the matched rosters: how many, how far their teams went, points counted"""
    rows = {}
    for r in R:
        adv = len(r['path']) > 1
        for p in r['players']:
            q = rows.setdefault((p['name'], p['pos']), dict(name=p['name'], pos=p['pos'], team=p['team'], out=p['out'], champ=p['champ'],
                                                            rosters=0, adv=0, picks=[], counted=0.0, total=r2(p['total'])))
            q['rosters'] += 1
            q['adv'] += int(adv)
            q['picks'].append(p['pick'])
            q['counted'] += p['counted'] or 0
    out = []
    for q in rows.values():
        q['avg_pick'] = r2(np.mean(q.pop('picks')))
        q['counted'] = r2(q['counted'])
        out.append(q)
    return sorted(out, key=lambda q: (-q['rosters'], q['avg_pick']))


# Underdog: the owner's playoff teams found in Underdog's public pick-by-pick files by username (owner's OK,
# 2026-12-23), written by `fetch_ud_public.py user:{key}` to data/external/ud_public/user_{key}.*. Every round's
# place in the group is Underdog's own (the files carry each team's points and group per round; a team that
# advanced is in the next round's file). Fees and prizes are not in the files.
UD_PUBLIC = os.path.join(ROOT, 'data', 'external', 'ud_public')
UD_KEYS = {'wtewc24': 'W', 'mitten24': 'M', 'bigmitten24': 'B', 'biggermitten24': 'X', 'gauntlet24': 'G',
           'mitten25': 'M', 'gauntlet25': 'G'}
UD_POS = {'QB', 'RB', 'WR', 'TE'}


def ud_post_stats(season):
    """Underdog points per player and postseason week (half PPR), keyed by the name with spaces removed"""
    f = os.path.join(NFLVERSE, f'stats_player_week_{season}.csv')
    if not os.path.exists(f):
        return None, None
    w = pd.read_csv(f, low_memory=False)
    team = {}
    for k, t in zip(w.sort_values(['season_type', 'week']).player_display_name.map(norm_name), w.sort_values(['season_type', 'week']).team):
        team[k.replace(' ', '')] = t
    w = w[w.season_type == 'POST'].copy()
    w['key'] = w.player_display_name.map(norm_name).str.replace(' ', '')
    w['ud'] = ud_points(w)
    return w.groupby(['key', 'week']).ud.sum().unstack(), team


def ud_chance(G, pts, k):
    """how often these points finish top k when they take a random team's place in one of the real groups G
    (groups x size, each row sorted high to low)"""
    n = G.shape[1]
    return float(np.mean((k / n) * (pts > G[:, k]) + ((n - k) / n) * (pts > G[:, k - 1])))


def ud_public():
    seen = {}
    f = os.path.join(DOCS, 'data', 'ud_seasons.json')
    if os.path.exists(f):                       # the export teams already on the page keep their codes
        for t in json.load(open(f, encoding='utf-8'))['teams']:
            if t['playoff']:
                seen[(t['season'], t['tournament'], round(t['pts'], 2))] = t['code']
    cal, exits = playoff_calendar(), team_runs()
    contests, teams, checks = [], [], []
    for key, letter in UD_KEYS.items():
        fj = os.path.join(UD_PUBLIC, f'user_{key}.json')
        if not os.path.exists(fj):
            continue
        J = json.load(open(fj, encoding='utf-8'))
        s, name, field = J['season'], J['contest'], J['field']
        f1 = field[0]
        n, k = f1['group_size'], int(round(f1['advance_per_group'] or 1))
        fld = pd.read_csv(os.path.join(UD_PUBLIC, f'user_{key}_field.csv'))
        grp = fld.groupby('draft_id').roster_points.apply(lambda v: sorted(v, reverse=True))
        G = np.array([v for v in grp if len(v) == n])
        allpts = np.sort(fld.roster_points.values)
        picks = pd.read_csv(os.path.join(UD_PUBLIC, f'user_{key}.csv'), dtype=str)
        pts_tab, team = ud_post_stats(s)
        weeks = [wk for _, _, wk in cal.get(s, [])] or [19, 20, 21, 22]
        mine = []
        for tid, path in J['teams'].items():
            x = picks[picks.tournament_entry_id == tid]
            x1 = x[x.file_round == '1'].copy()
            x1['tp'] = x1.team_pick_number.astype(int)
            x1 = x1.sort_values('tp')
            r1 = path[0]
            players = []
            for row in x1.itertuples():
                kk = norm_name(row.player_name).replace(' ', '')
                tm = (team or {}).get(kk)
                ex = exits.get(s, {}).get(tm)
                filepts = []
                for p in path:
                    y = x[(x.file_round == str(p['round'])) & (x.player_name == row.player_name)]
                    filepts.append(float(y.pick_points.iat[0]) if len(y) else None)
                nfl = [float(pts_tab.at[kk, wk]) if pts_tab is not None and kk in pts_tab.index and wk in pts_tab.columns
                       and pd.notna(pts_tab.at[kk, wk]) else 0.0 for wk in weeks]
                for i, v in enumerate(filepts):
                    if v:                                       # counted: Underdog's points vs nflverse's
                        checks.append(abs(v - nfl[i]) < 0.01)
                players.append(dict(pick=int(row.tp), overall=int(row.overall_pick_number), name=row.player_name,
                                    pos=row.position_name, team=tm, out=(STAGE_NAME[STAGES[ex[0]]] if ex else None),
                                    champ=bool(ex and ex[1]), adp=r2(float(row.projection_adp)) if row.projection_adp not in ('', 'nan') else None,
                                    pts=[r2(v) for v in nfl], counted=[bool(v) for v in filepts] + [False] * (len(weeks) - len(filepts)),
                                    total=r2(sum(nfl))))
            steps = []
            for p in path:
                fr = field[p['round'] - 1]
                steps.append(dict(stage=STAGES[p['round'] - 1], place=p['place'], size=p['size'], pts=r2(p['pts']),
                                  best=r2(p['best']), last_in=r2(p['last_in']) if p['last_in'] is not None else None,
                                  first_out=r2(p['first_out']) if p['first_out'] is not None else None,
                                  advanced=p['advanced'], ties=p['ties'],
                                  k=int(round(fr['advance_per_group'])) if fr['advance_per_group'] else None))
            drafted = str(x1.draft_completed_time.iat[0])[:10] if len(x1) else None
            mine.append(dict(season=s, label='Jan ' + str(s + 1), tournament=name, drafted=drafted, src='underdog_files',
                             path=steps, pts=r2(r1['pts']), chance=round(ud_chance(G, r1['pts'], k), 4), even=round(k / n, 4),
                             pctile=round(float(np.searchsorted(allpts, r1['pts'], side='left') / len(allpts)), 4),
                             margin=r2(r1['pts'] - (r1['last_in'] if not r1['advanced'] else r1['first_out'])),
                             stages=STAGES[:len(weeks)], players=players))
        mine.sort(key=lambda t: (t['drafted'] or '', t['pts']))
        for i, t in enumerate(mine, 1):
            t['code'] = seen.get((s, name, t['pts'])) or f'U{str(s)[2:]}{letter}-{i:02d}'
            t['in_exports'] = (s, name, t['pts']) in seen
        rounds = []
        for j, fr in enumerate(field):
            alive = [t for t in mine if len(t['path']) > j]
            kk = int(round(fr['advance_per_group'])) if fr['advance_per_group'] else None
            rounds.append(dict(stage=STAGES[j], teams=fr['teams'], groups=fr['groups'], size=fr['group_size'], k=kk,
                               yours=len(alive), adv=sum(1 for t in alive if t['path'][j]['advanced']),
                               even=round(len(alive) * kk / fr['group_size'], 2) if kk else None))
        contests.append(dict(season=s, label='Jan ' + str(s + 1), contest=name, key=key, entries=f1['teams'], yours=len(mine),
                             chance=round(sum(t['chance'] for t in mine), 2), rounds=rounds,
                             deepest=max((len(t['path']) for t in mine), default=0)))
        teams += mine
        print(f'  Underdog {name} {s}: {len(mine)} of yours of {f1["teams"]:,}; round 1: {rounds[0]["adv"]} on '
              f'(equal odds {rounds[0]["even"]}, from points {contests[-1]["chance"]})')
    if checks:
        print(f'  Underdog playoff points: {sum(checks)} of {len(checks)} counted players equal nflverse half PPR in their round')
    return dict(contests=contests, teams=teams, points_check=[int(sum(checks)), len(checks)])


def upcoming(h, R):
    """the January after the newest season-long season: entered yet? (DraftKings lists a contest once it starts)"""
    s = int(h[~h.playoff].season.max())
    have = h[h.playoff & (h.season == s)]
    return dict(season=s, label='Jan ' + str(s + 1), lineups=int((have['round'] == 1).sum()),
                rosters=sum(1 for r in R if r['season'] == s))


def main():
    h = load()
    P = label(h)
    print('playoff rows by season, start and round:', P.groupby(['season', 'start', 'round']).size().to_dict())
    seasons = season_rows(P)
    for s in seasons:
        print(f"  {s['label']}: {s['lineups']} lineups ({s['wc']} wild card, {s['div']} divisional), fees {s['fees']}, "
              f"cash {s['cash']}, net {s['net']}; round 1 groups won {s['r1']['wins']} (equal odds {s['r1']['exp']}), "
              f"later {s['later']['wins']} of {s['later']['n']} (equal odds {s['later']['exp']}), finals {s['finals']}")
    R, _ = rosters(P)
    J = dict(built=pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%dT%H:%M:%SZ'), history_through=h.day.max(),
             stage_names=STAGE_NAME, start_names=START_NAME, seasons=seasons, contests=contest_rows(P), runs=runs(P),
             rosters=R, players=player_rows([r for r in R if r['matched']]), upcoming=upcoming(h, R),
             underdog=ud_public())
    s = json.dumps(J, indent=1, default=str)
    assert not re.search(r'\d{9,}', s), 'a 9+ digit number (an entry, contest or draft key?) in playoffs.json'
    assert not re.search(r'[0-9a-f]{8}-[0-9a-f]{4}-', s), 'an id in playoffs.json'
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write(s)
    tot = dict(fees=sum(x['fees'] for x in seasons), cash=sum(x['cash'] for x in seasons))
    print(f"wrote {OUT}: {len(seasons)} Januaries, {len(J['contests'])} contests, {len(J['runs'])} runs past round 1, "
          f"{len(R)} rosters; all: fees {tot['fees']:.2f}, cash {tot['cash']:.2f}, net {tot['cash'] - tot['fees']:.2f}")


if __name__ == '__main__':
    main()
