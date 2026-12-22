"""Week 15 (round 2) as it finished: the record of what happened, both sites.

DraftKings: data/processed/dk_round2.parquet (dk_history.py: DraftKings' own place, points and
prize for every round-2 entry, each matched to its lineup), with each lineup's week-15 best ball
from the nflverse stats (dk_layout + dk_row_weeks / dk_row_used).
Underdog: bbmdb's week-15 pods once every game is final. The first all-final stage-15 copy of
ud_real.json is frozen as data/processed/ud_week15_final.json (refreshed while bbmdb still
serves stage 15, for stat corrections), so the record survives bbmdb moving to week 16.

Writes
  docs/data/week15.json        the Week 15 results section (no ids, no usernames)
  data/week15_results.csv      private: every team with its result and its ids
"""
import json
import os
import shutil
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import NFLVERSE, PROC, ROOT, SEASON, norm_name  # noqa: E402

DOCS = os.path.join(ROOT, 'docs', 'data')
OUT = os.path.join(DOCS, 'week15.json')
PRIVATE = os.path.join(ROOT, 'data', 'week15_results.csv')
UD_LIVE = os.path.join(PROC, 'ud_real.json')
UD_FINAL = os.path.join(PROC, 'ud_week15_final.json')
WEEK = 15


def r(x, n=2):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), n)


def week_over_at():
    """When the week's last game ended (UTC), or None while a game has no final score (nfldata games.csv; kickoff in ET)."""
    g = pd.read_csv(os.path.join(NFLVERSE, 'games.csv'), usecols=['season', 'week', 'game_type', 'gameday', 'gametime', 'away_score'])
    g = g[(g.season == SEASON) & (g.week == WEEK) & (g.game_type == 'REG')]
    if g.empty or g.away_score.isna().any():
        return None
    kick = pd.to_datetime(g.gameday + ' ' + g.gametime).max().tz_localize('America/New_York')
    return (kick + pd.Timedelta(hours=4.5)).tz_convert('UTC')


def ud_source():
    """The final week-15 Underdog copy: freeze ud_real.json when it is stage 15 and was read after the last game ended.
    (bbmdb leaves a player's game status blank when he did not play, so 'pending' rows alone don't mean a live game.)"""
    if os.path.exists(UD_LIVE):
        live = json.load(open(UD_LIVE, encoding='utf-8'))
        over = week_over_at()
        read = pd.Timestamp(live['fetched_at'])
        if str(live.get('stage')) == str(WEEK) and over is not None and read >= over:
            shutil.copy2(UD_LIVE, UD_FINAL)
            print(f"Underdog: froze the final week-15 copy (bbmdb read {live['fetched_at']}, last game ended ~{over:%Y-%m-%d %H:%M} UTC)")
        elif str(live.get('stage')) == str(WEEK):
            print(f"Underdog: bbmdb copy {live['fetched_at']} was read before week {WEEK} ended; not frozen")
    if os.path.exists(UD_FINAL):
        return json.load(open(UD_FINAL, encoding='utf-8'))
    return None


def dk_part():
    r2 = pd.read_parquet(os.path.join(PROC, 'dk_round2.parquet'))
    teams = pd.read_parquet(os.path.join(PROC, 'dk_teams.parquet'))
    pods = pd.read_parquet(os.path.join(PROC, 'dk_pods_enriched.parquet'))
    lay = pd.read_parquet(os.path.join(PROC, 'dk_layout.parquet'))
    rw = np.load(os.path.join(PROC, 'dk_row_weeks.npy'))[:, WEEK - 1]
    ru = np.load(os.path.join(PROC, 'dk_row_used.npy'))[:, WEEK - 1]
    lay = lay.assign(pts=rw, used=ru)
    t = r2.merge(teams[['team_id', 'pod_id', 'rank', 'total', 'margin']], on='team_id')
    t = t.merge(pods[['pod_id', 'contest_short', 'entry_fee']], on='pod_id', how='left')
    ex = t.match.str.startswith('exact')
    assert (np.abs(t.points[ex] - t.our_points[ex]) < 0.005).all(), 'an exact match whose points differ'

    rows = []
    for x in t.sort_values(['advanced_w16', 'place', 'points'], ascending=[False, True, False]).itertuples():
        pl = lay[(lay.team_id == x.team_id) & (lay.slot_order >= 0)]
        used = pl[pl.used].sort_values('pts', ascending=False)
        bench = pl[~pl.used].sort_values('pts', ascending=False)
        rows.append(dict(
            team=x.team_id, pod=x.pod_id, contest=x.contest_short, r1=('wildcard' if x.wildcard else f'{int(x.r1_rank)}'),
            r1_pts=r(x.total), pts=r(x.points), place=int(x.place), size=int(x.group_size), cash=r(x.cash), ticket=r(x.ticket),
            adv=bool(x.advanced_w16), match=x.match,
            lineup=[[p.player, p.pos, r(p.pts, 2)] for p in used.itertuples()],
            bench=[[p.player, p.pos, r(p.pts, 2)] for p in bench.head(4).itertuples()]))

    by_t = (t.groupby('contest_short')
            .agg(n=('team_id', 'size'), wins=('place', lambda s: int((s == 1).sum())), seconds=('place', lambda s: int((s == 2).sum())),
                 adv=('advanced_w16', 'sum'), avg_place=('place', 'mean'), avg_pts=('points', 'mean'),
                 cash=('cash', 'sum'), ticket=('ticket', 'sum'), wildcards=('wildcard', 'sum'))
            .reset_index().sort_values(['n', 'contest_short'], ascending=[False, True]))
    tours = [dict(contest=x.contest_short, n=int(x.n), wins=int(x.wins), seconds=int(x.seconds), adv=int(x.adv),
                  avg_place=r(x.avg_place, 1), avg_pts=r(x.avg_pts, 1), cash=r(x.cash), ticket=r(x.ticket), wildcards=int(x.wildcards))
             for x in by_t.itertuples()]

    # players on your round-2 teams
    pl = lay[lay.team_id.isin(t.team_id) & (lay.slot_order >= 0)].merge(
        t[['team_id', 'place', 'advanced_w16']], on='team_id')
    players = (pl.groupby('key').agg(name=('player', 'first'), pos=('pos', 'first'), pts=('pts', 'first'), n=('team_id', 'size'),
                                     used=('used', 'sum'), adv=('advanced_w16', 'sum'), avg_place=('place', 'mean'))
               .reset_index().sort_values(['n', 'pts'], ascending=False))
    players = [dict(key=x.key, name=x.name, pos=x.pos, pts=r(x.pts), n=int(x.n), used=int(x.used), adv=int(x.adv),
                    avg_place=r(x.avg_place, 1)) for x in players.itertuples()]

    places = t.place.value_counts().reindex(range(1, 13), fill_value=0).tolist()
    mill = t[t.contest_short == '$20M Millionaire']
    head = dict(n=int(len(t)), n_top2=int((~t.wildcard).sum()), n_wild=int(t.wildcard.sum()),
                wild_teams=t.team_id[t.wildcard].tolist(), adv=int(t.advanced_w16.sum()), wins=int((t.place == 1).sum()),
                adv_second=int((t.advanced_w16 & (t.place == 2)).sum()), seconds=int((t.place == 2).sum()),
                cash=r(t.cash.sum()), ticket=r(t.ticket.sum()), avg_pts=r(t.points.mean(), 1), avg_place=r(t.place.mean(), 2),
                places=places, second_ticket=sorted(t.contest_short[t.advanced_w16 & (t.place > 1)].unique().tolist()),
                mill_n=int(len(mill)), mill_wins=int((mill.place == 1).sum()), mill_seconds=int((mill.place == 2).sum()),
                mill_places=mill.place.value_counts().reindex(range(1, 13), fill_value=0).tolist(),
                best=dict(team=t.loc[t.points.idxmax(), 'team_id'], pts=r(t.points.max()), place=int(t.loc[t.points.idxmax(), 'place'])),
                best_no_win=(lambda s: dict(team=s.team_id, pts=r(s.points), place=int(s.place), contest=s.contest_short))(
                    t[t.place > 1].sort_values('points').iloc[-1]))
    return dict(head=head, tournaments=tours, teams=rows, players=players), t


def ud_part(R):
    if not R:
        return None, []
    up = pd.read_parquet(os.path.join(PROC, 'ud_pods.parquet'))
    book_entry = dict(zip(up.pod_id, up.entry))       # the Milly Metrics book's draft entry id, for every pod
    rows, out = [], []
    for i, x in enumerate(R['teams']):
        pod = R['pods'][x['pod']] if x.get('pod') is not None else None
        if not pod:
            continue
        cards = pod['cards']
        me = [c for c in cards if c['sel']] or [c for c in cards if c['me']]
        me = me[0]
        adv_c = [c for c in cards if (c['adv'] or 0) >= 50]
        out_c = [c for c in cards if (c['adv'] or 0) < 50]
        k = len(adv_c)
        mine_adv = bool(x['now'])
        if mine_adv:
            line = max((c['pts'] or 0) for c in out_c) if out_c else None
        else:
            line = min((c['pts'] or 0) for c in adv_c) if adv_c else None
        margin = None if line is None else (me['pts'] or 0) - line
        used = sorted([p for p in me['p'] if p[3]], key=lambda p: -(p[2] or 0))
        rank = 1 + sorted(range(len(cards)), key=lambda j: -(cards[j]['pts'] or 0)).index(cards.index(me))
        rows.append(dict(team=x.get('milly_pod'), contest=x['t'], drafted=x.get('d'), pts=r(x['pts']), rank=rank, size=len(cards),
                         k=k, adv=mine_adv, margin=r(margin), lineup=[[p[0], p[1], r(p[2])] for p in used]))
        out.append(dict(site='Underdog', code=x.get('milly_pod'), contest=x['t'], week15_pts=x['pts'],
                        week15_place=f'{rank} of {len(cards)}', week15_prize='', week15_result='advanced to week 16' if mine_adv else 'out',
                        margin=r(margin), round2_entry_key='', round2_contest_key='', draft_entry_id=book_entry.get(x.get('milly_pod')) or x.get('entry') or ''))
    df = pd.DataFrame(rows)
    by_t = (df.groupby('contest').agg(n=('team', 'size'), adv=('adv', 'sum'), k=('k', 'first'), size=('size', 'first'),
                                      avg_pts=('pts', 'mean'), close=('margin', lambda s: int((s.abs() < 5).sum())))
            .reset_index().sort_values(['n', 'contest'], ascending=[False, True]))
    tours = [dict(contest=x.contest, n=int(x.n), adv=int(x.adv), k=int(x.k), size=int(x.size), avg_pts=r(x.avg_pts, 1), close=int(x.close))
             for x in by_t.itertuples()]
    # every rostered player, not only the ones that counted
    allp = []
    for x in R['teams']:
        pod = R['pods'][x['pod']]
        me = ([c for c in pod['cards'] if c['sel']] or [c for c in pod['cards'] if c['me']])[0]
        allp += [(norm_name(p[0]), p[0], p[1], p[2], bool(x['now']), bool(p[3])) for p in me['p']]
    P = pd.DataFrame(allp, columns=['key', 'name', 'pos', 'pts', 'adv', 'used'])
    players = (P.groupby('key').agg(name=('name', 'first'), pos=('pos', 'first'), pts=('pts', 'max'), n=('name', 'size'),
                                    used=('used', 'sum'), adv=('adv', 'sum')).reset_index().sort_values(['n', 'pts'], ascending=False))
    players = [dict(key=p.key, name=p.name, pos=p.pos, pts=r(p.pts), n=int(p.n), used=int(p.used), adv=int(p.adv)) for p in players.itertuples()]
    close = df[df.margin.abs() < 5].sort_values('margin')
    head = dict(n=int(len(df)), adv=int(df.adv.sum()), fetched=R.get('fetched_at'), avg_pts=r(df.pts.mean(), 1),
                close_in=int(((df.margin >= 0) & (df.margin < 5)).sum()), close_out=int(((df.margin < 0) & (df.margin > -5)).sum()),
                summary={k.replace('-portfolio', ''): v for k, v in (R.get('summary') or {}).items()},
                nearest_miss=(lambda s: dict(team=s.team, contest=s.contest, margin=r(s.margin)))(df[~df.adv].sort_values('margin').iloc[-1])
                if (~df.adv).any() else None)
    return dict(head=head, tournaments=tours, teams=sorted(rows, key=lambda z: (not z['adv'], -(z['margin'] or 0))), players=players), out


def main():
    dk, t = dk_part()
    R = ud_source()
    ud, ud_rows = ud_part(R)

    # both sites' players side by side
    kd = {p['key']: p for p in dk['players']}
    ku = {p['key']: p for p in (ud['players'] if ud else [])}
    both = []
    for k in set(kd) | set(ku):
        a, b = kd.get(k, {}), ku.get(k, {})
        both.append(dict(name=a.get('name') or b.get('name'), pos=a.get('pos') or b.get('pos'),
                         dk_n=a.get('n', 0), dk_pts=a.get('pts'), dk_adv=a.get('adv', 0), dk_place=a.get('avg_place'),
                         ud_n=b.get('n', 0), ud_pts=b.get('pts'), ud_adv=b.get('adv', 0)))
    both.sort(key=lambda z: -(z['dk_n'] + z['ud_n']))

    h, u = dk['head'], (ud['head'] if ud else None)
    story = [
        f"DraftKings: {h['n']} of your lineups played week 15 ({h['n_top2']} finished top 2 in their pods, plus {h['n_wild']} "
        f"$100K Minicamp wildcard{'s' if h['n_wild'] != 1 else ''} that finished 3rd). {h['adv']} went on to week 16: {h['wins']} won "
        f"their 12-team group and {h['adv_second']} finished 2nd in a tournament that also sends 2nd place.",
        f"{h['seconds']} finished 2nd in their group; {h['seconds'] - h['adv_second']} of those got cash only.",
        f"$20M Millionaire: {h['mill_wins']} of {h['mill_n']} won their group ({h['mill_seconds']} finished 2nd), so no Millionaire team is alive in week 16."
        if h['mill_wins'] == 0 else f"$20M Millionaire: {h['mill_wins']} of {h['mill_n']} won their group.",
        f"Prizes for week 15: ${h['cash']:,.2f} in cash and ${h['ticket']:,.2f} in week-16 tickets. Your round-2 teams averaged "
        f"{h['avg_pts']} points and place {h['avg_place']} of 12.",
        f"Best score: {h['best']['team']} with {h['best']['pts']} (place {h['best']['place']}). Highest score that did not win its group: "
        f"{h['best_no_win']['team']} ({h['best_no_win']['contest']}) with {h['best_no_win']['pts']}, place {h['best_no_win']['place']}.",
    ]
    if u:
        story.append(f"Underdog: {u['adv']} of {u['n']} week-15 teams advanced to week 16 (bbmdb's final read, {u['fetched'][:16].replace('T', ' ')} UTC). "
                     f"{u['close_in']} got through by less than 5 points and {u['close_out']} missed by less than 5.")
    out = dict(built=pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%dT%H:%MZ'), story=story, dk=dk, ud=ud, players=both[:400])
    s = json.dumps(out, separators=(',', ':'), default=float)
    for bad in ('entry_key', 'contest_key', 'draft_entry', 'Entry_Key', 'Contest_Key'):
        assert bad not in s, f'{bad} would be published'
    open(OUT, 'w', encoding='utf-8').write(s)

    # the private record, with ids
    rec = [dict(site='DraftKings', code=x.team_id, contest=x.contest_short, week15_pts=x.points,
                week15_place=f'{int(x.place)} of {int(x.group_size)}', week15_prize=f'${x.cash:,.2f}' + (f' + ${x.ticket:,.2f} ticket' if x.ticket else ''),
                week15_result='advanced to week 16' if x.advanced_w16 else 'out', margin='',
                round2_entry_key=x.entry_key, round2_contest_key=x.contest_key, draft_entry_id='') for x in t.itertuples()]
    pd.DataFrame(rec + ud_rows).to_csv(PRIVATE, index=False)
    print(f"week 15: DraftKings {h['adv']} of {h['n']} to week 16 ({h['wins']} wins, {h['seconds']} seconds), "
          f"${h['cash']:,.2f} cash + ${h['ticket']:,.2f} tickets" + (f"; Underdog {u['adv']} of {u['n']}" if u else '; Underdog: no final copy yet'))
    for line in story:
        print(' ', line)


if __name__ == '__main__':
    main()
