"""Week 16 (round 3): the "Week 16" tab. Writes docs/data/week16.json.

  * Underdog: bbmdb's week-16 pods (ud_real_s16.json, ud_bbmdb.py), opponents anonymous, each of your teams with
    bbmdb's chance and the simulation's (sweat_w16.json).
  * DraftKings: your lineups still alive (the week-15 group winners, week15.json), each with its roster and, where
    the owner has given it, its real group (dk_groups_w16.json, dk_groups.py); otherwise the simulation measures
    it against a stand-in field.
  * Who you're sweating: sweat_w16.json (sweat.py).

Once every week-16 game is final and bbmdb was read after the last one, the read is frozen as
data/processed/ud_week16_final.json, so ud_freeze.py can record who reached week 17 (bbmdb then moves on).
Refuses to write a user name or an id.
"""
import json
import os
import re
import shutil
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DOCS, NFLVERSE, PROC, SEASON, load_weekly_2026, norm_name  # noqa: E402

WEEK = 16
OUT = os.path.join(DOCS, 'data', 'week16.json')
LIVE = os.path.join(PROC, f'ud_real_s{WEEK}.json')
FINAL = os.path.join(PROC, f'ud_week{WEEK}_final.json')


def r(x, n=2):
    return None if x is None or (isinstance(x, float) and pd.isna(x)) else round(float(x), n)


def week_over_at():
    """when the week's last game ended (UTC), or None while a game has no final score"""
    g = pd.read_csv(os.path.join(NFLVERSE, 'games.csv'), usecols=['season', 'week', 'game_type', 'gameday', 'gametime', 'away_score'])
    g = g[(g.season == SEASON) & (g.week == WEEK) & (g.game_type == 'REG')]
    if g.empty or g.away_score.isna().any():
        return None
    kick = pd.to_datetime(g.gameday + ' ' + g.gametime).max().tz_localize('America/New_York')
    return (kick + pd.Timedelta(hours=4.5)).tz_convert('UTC')


def freeze(R):
    over = week_over_at()
    if over is not None and pd.Timestamp(R['fetched_at']) >= over:
        shutil.copy2(LIVE, FINAL)
        print(f'froze the final week-{WEEK} read (bbmdb {R["fetched_at"]}, last game ended ~{over:%Y-%m-%d %H:%M} UTC)')
        return True
    return os.path.exists(FINAL)


def main():
    if not os.path.exists(LIVE):
        print(f'bbmdb has not served week {WEEK} yet: nothing to write')
        return
    R = json.load(open(LIVE, encoding='utf-8'))
    final = freeze(R)
    sf = os.path.join(PROC, f'sweat_w{WEEK}.json')
    S = json.load(open(sf, encoding='utf-8')) if os.path.exists(sf) else {}
    W15 = json.load(open(os.path.join(DOCS, 'data', 'week15.json'), encoding='utf-8'))
    w15_ud = {t['team']: t for t in W15['ud']['teams']}
    proj = {norm_name(p['name']): p for p in S.get('players', [])}

    # ------------------------------------------------ Underdog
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
                          p_sim=sp.get('p_adv'), sweat=sp.get('sweat', []),
                          left=sum(1 for p in me['p'] if p[5] not in ('final', 'nogame') and not p[4])))
    pods = []
    for pod in R['pods']:
        cards = []
        for c in pod['cards']:
            cards.append(dict(me=c['me'], sel=c['sel'], label=c['label'], pts=c['pts'], exp=c['exp'], adv=c['adv'],
                              p=[[nm, pos, pts, used, out, st, r((proj.get(norm_name(nm)) or {}).get('m_ud'), 1)]
                                 for nm, pos, pts, used, out, st in c['p']]))
        pods.append(dict(t=pod['t'], cards=cards))
    summ = R.get('summary') or {}
    ud = dict(fetched=R['fetched_at'], final=final, teams=teams, pods=pods,
              head=dict(alive=len(teams), now=sum(t['now'] for t in teams), slots=sum(t['slots'] or 0 for t in teams),
                        even=r(sum((t['slots'] or 0) / t['size'] for t in teams if t['size']), 2),
                        bbmdb_exp=summ.get('expected_teams_count-portfolio'), bbmdb_base=summ.get('baseline_teams_count-portfolio'),
                        sim=S.get('ud_expected'), p10=r(S.get('ud_p10'), 1), p90=r(S.get('ud_p90'), 1)))

    # ------------------------------------------------ DraftKings
    lay = pd.read_parquet(os.path.join(PROC, 'dk_layout.parquet'))
    w = load_weekly_2026()
    done = w[w.week == WEEK].groupby('key').dk.sum()
    gf = os.path.join(PROC, f'dk_groups_w{WEEK}.json')
    G = json.load(open(gf, encoding='utf-8'))['groups'] if os.path.exists(gf) else {}
    dk_teams = []
    for x in S.get('dk_teams', []):
        t = lay[(lay.team_id == x['code']) & (lay.slot_order >= 0)].sort_values('slot_order')
        roster = [[p.player, p.pos, p.team, r(done.get(p.key), 2), r((proj.get(p.key) or {}).get('m_dk'), 1)] for p in t.itertuples()]
        g = G.get(x['code'])
        group = None
        if g:
            group = [dict(me=c['me'], label=c['label'],
                          p=[[n, pos, r(done.get(norm_name(n)), 2), r((proj.get(norm_name(n)) or {}).get('m_dk'), 1)] for n, pos in c['p']])
                     for c in g['cards']]
        dk_teams.append(dict(x, roster=roster, group=group))
    dk = dict(teams=dk_teams, head=dict(alive=len(dk_teams), groups=len(G), exp=S.get('dk_expected'), p10=r(S.get('dk_p10'), 2), p90=r(S.get('dk_p90'), 2),
                                        even=r(sum(x['k'] / x['size'] for x in dk_teams), 2)))

    J = dict(built=pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%dT%H:%M:%SZ'), week=WEEK, games=S.get('games', []),
             props=(S.get('props') or {}).get('updated'), n_sim=S.get('n_sim'), sweat_built=S.get('built'),
             ud=ud, dk=dk, players=S.get('players', []))
    s = json.dumps(J, indent=1, default=str)
    assert not re.search(r'\d{9,}', s), 'a 9+ digit number (an id?) in week16.json'
    assert not re.search(r'[0-9a-f]{8}-[0-9a-f]{4}-', s), 'an id in week16.json'
    assert 'pjmerica' not in s.lower(), 'a user name in week16.json'
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write(s)
    print(f'wrote {OUT}: Underdog {len(teams)} teams ({ud["head"]["now"]} advancing now), DraftKings {len(dk_teams)} lineups '
          f'({len(G)} real groups on file), {len(J["players"])} players to sweat')


if __name__ == '__main__':
    main()
