"""py tests/test_live.py -- the gameday refresh's ESPN parsing (build/live.py), offline.

  * Two saved week-15 box scores (tests/fixtures/espn_box_w15.json: SF at LAC has a two-point pass and a blocked
    field goal returned for a touchdown, CHI at BUF a two-point run): every player's DraftKings and Underdog points
    equal nflverse's weekly stats scored by the project, to the cent.
  * The scoreboard: ESPN's team codes, not started / in progress / final, a postponed game, the share of a game left.
  * A name ESPN spells differently, found by team and last name.
  * late_weeks.live_fields: the live fields' shape, and nothing changed on the cards before the first kickoff.
No network, no private data."""
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'build'))
import pandas as pd  # noqa: E402
import late_weeks  # noqa: E402
import live  # noqa: E402

F = json.load(open(os.path.join(HERE, 'fixtures', 'espn_box_w15.json'), encoding='utf-8'))

# ---------------------------------------------------------------- box scores to the cent
for game, g in F['games'].items():
    df = live.parse_box(g['summary'])
    got = {n: (dk, ud) for n, dk, ud in zip(df.name, df.dk, df.ud)}
    exp = g['nflverse']
    by_key = {live.norm_name(n): v for n, v in got.items()}
    for name, (dk, ud) in exp.items():
        mine = got.get(name) or by_key.get(live.norm_name(name))
        assert mine is not None, f'{game}: {name} has points in nflverse but no ESPN line'
        assert abs(mine[0] - dk) < 0.005 and abs(mine[1] - ud) < 0.005, f'{game}: {name} {mine} vs nflverse {(dk, ud)}'
    extra = [n for n, v in got.items() if (abs(v[0]) > 0 or abs(v[1]) > 0) and live.norm_name(n) not in {live.norm_name(x) for x in exp}]
    assert not extra, f'{game}: ESPN gives points nflverse does not: {extra}'
    assert set(df.team) <= set(game.split(' at ')), f'{game}: team codes {set(df.team)}'

lac = live.parse_box(F['games']['SF at LAC']['summary']).set_index('name')
assert lac.loc['Justin Herbert', 'passing_2pt_conversions'] == 1 and lac.loc['David Njoku', 'receiving_2pt_conversions'] == 1
assert lac.loc['Donte Jackson', 'special_teams_tds'] == 1          # the blocked field goal returned for a touchdown
buf = live.parse_box(F['games']['CHI at BUF']['summary']).set_index('name')
assert buf.loc['Josh Allen', 'rushing_2pt_conversions'] == 1

# ---------------------------------------------------------------- the scoreboard


def ev(eid, away, home, state, completed=False, period=0, clock=0.0, a=None, h=None, detail=''):
    return dict(id=eid, date='2026-12-27T18:00Z', status=dict(period=period, clock=clock, type=dict(state=state, completed=completed, shortDetail=detail)),
                competitions=[dict(competitors=[dict(homeAway='away', team=dict(abbreviation=away), score=a),
                                                dict(homeAway='home', team=dict(abbreviation=home), score=h)])])


sb = live.parse_scoreboard(dict(events=[
    ev('1', 'WSH', 'LAR', 'pre', detail='12/27 - 1:00 PM EST'),
    ev('2', 'NE', 'NYJ', 'in', period=3, clock=263.0, a='14', h='10', detail='4:23 - 3rd'),
    ev('3', 'TB', 'ATL', 'post', completed=True, period=4, a='27', h='24', detail='Final'),
    ev('4', 'CLE', 'BAL', 'post', completed=False, detail='Postponed'),
    ev('5', 'CAR', 'PIT', 'in', period=2, clock=0.0, a='7', h='3', detail='Halftime'),
    ev('6', 'SF', 'KC', 'in', period=5, clock=420.0, a='20', h='20', detail='7:00 - OT'),
]))
g = {x['eid']: x for x in sb}
assert (g['1']['away'], g['1']['home'], g['1']['game']) == ('WAS', 'LA', 'WAS at LA'), 'ESPN WSH / LAR are nflverse WAS / LA'
assert [g[i]['state'] for i in '123456'] == ['pre', 'in', 'final', 'pre', 'in', 'in']
assert g['1']['left'] == 1.0 and g['3']['left'] == 0.0
assert abs(g['2']['left'] - (900 + 263) / 3600) < 1e-3, g['2']['left']
assert g['5']['left'] == 0.5, 'halftime is half the game left'
assert abs(g['6']['left'] - 420 / 3600) < 1e-3, 'overtime: its own clock'
assert (g['2']['a_score'], g['2']['h_score']) == (14, 10)
assert 'not played' in g['4']['detail']

# ---------------------------------------------------------------- names
df = pd.DataFrame(dict(name=['Matt Hibner', 'Josh Allen', 'Nobody Known'], key=['matt hibner', 'josh allen', 'nobody known'],
                       team=['BAL', 'BUF', 'BUF']))
keys, renamed = live.resolve(df, {'matthew hibner': 'BAL', 'josh allen': 'BUF', 'mark andrews': 'BAL'})
assert keys == ['matthew hibner', 'josh allen', 'nobody known'], keys
assert renamed == ['Matt Hibner (BAL) = matthew hibner']

# ---------------------------------------------------------------- late_weeks.live_fields
games = [dict(game='NE at NYJ', away='NE', home='NYJ', a_score=14, h_score=10, state='in', period=3, clock=263.0, left=0.32,
              detail='4:23 - 3rd', kickoff='2026-12-27T18:00Z'),
         dict(game='TB at ATL', away='TB', home='ATL', a_score=None, h_score=None, state='pre', period=0, clock=0.0, left=1.0,
              detail='', kickoff='2026-12-27T21:25Z')]
card = lambda me, ps: dict(me=me, sel=me, label='You' if me else 'Opponent 1', pts=0.0, exp=100.0, adv=50.0, p=ps)  # noqa: E731
J = dict(games=['NE at NYJ', 'TB at ATL'], players=[],
         ud=dict(head=dict(now=1), teams=[dict(code='U001', pod=0, slots=1, size=2, pts=0.0, rank=1, now=True, behind=0.0, left=2)],
                 pods=[dict(t='Test', cards=[card(True, [['Drake Maye', 'QB', 0.0, 1, 0, 'pending', 18.0], ['Bucky Irving', 'RB', 0.0, 1, 0, 'pending', 12.0]]),
                                             card(False, [['Breece Hall', 'RB', 0.0, 1, 0, 'pending', 14.0], ['Bijan Robinson', 'RB', 0.0, 1, 0, 'pending', 19.0]])])]),
         dk=None)
S = dict(players=[dict(name='Drake Maye')], ud_pods=[dict(pod=0, fmt='ud', cards=[dict(now=12.5, proj=40.0, p_adv=0.6), dict(now=9.0, proj=38.0, p_adv=0.4)])],
         live=dict(updated='2026-12-27T19:00:00Z', source='ESPN', games=games,
                   pts={'drake maye': [13.1, 12.5], 'breece hall': [10.5, 9.0]},
                   team={'drake maye': 'NE', 'bucky irving': 'TB', 'breece hall': 'NYJ', 'bijan robinson': 'ATL'}))
J0 = copy.deepcopy(J)
late_weeks.live_fields(J0, dict(S, live=dict(S['live'], games=[dict(x, state='pre') for x in games])))
assert J0['ud'] == J['ud'], 'before the first kickoff the cards keep bbmdb\'s lineups and places'
late_weeks.live_fields(J, S)
assert J['live_updated'] == '2026-12-27T19:00:00Z' and J['live']['in_progress'] == 1 and J['live']['to_play'] == 1
assert J['live']['games'][0]['clock'] == '4:23' and J['live']['games'][0]['quarter'] == 3
assert J['live']['players'] == {'Breece Hall': [10.5, 9.0, 'NE at NYJ', 'in'], 'Drake Maye': [13.1, 12.5, 'NE at NYJ', 'in']}
me, opp = J['ud']['pods'][0]['cards']
assert me['now'] == me['pts'] == 12.5 and opp['now'] == 9.0 and me['p_live'] == 0.6
assert me['p'][0][2] == 12.5 and me['p'][0][5] == 'live' and me['p'][1][5] == 'pending'
t = J['ud']['teams'][0]
assert (t['pts'], t['rank'], t['now'], t['behind'], t['left']) == (12.5, 1, True, -3.5, 2), t
assert J['games'] == ['NE at NYJ', 'TB at ATL']
s = json.dumps(J)
assert 'eid' not in s

# ---------------------------------------------------------------- DraftKings' yardage bonuses in a game in progress
# (sweat.live_dk_bonus): a receiver projected 70 receiving yards, a quarter left, at 95 / 101 / 20 yards; one at kickoff
sys.argv = [sys.argv[0], '--week=16']
import numpy as np  # noqa: E402
from statistics import NormalDist  # noqa: E402
import sweat  # noqa: E402
line, sd = 70.0, 12.1 + 0.454 * 70
pre = 3 * (1 - NormalDist(line, sd).cdf(100))
Pb = pd.DataFrame(dict(m_dk=[18.0] * 4, s_dk=[8.0] * 4, bonus=[pre] * 4), index=list('abcd'))
Pb['yd'] = pd.Series([{'rec_yds': [line, sd]}] * 4, index=Pb.index, dtype=object)
left = np.array([0.25, 0.25, 0.25, 1.0])
Zb = np.random.default_rng(1).standard_normal((20000, 4))
Db = {'dk': np.maximum(0, Pb.m_dk.values * left + Pb.s_dk.values * left ** sweat.SPREAD_EXP * Zb)}
before = Db['dk'].copy()
adj = sweat.live_dk_bonus(Pb, left, Zb, Db, {'a': [0, 0, 95], 'b': [0, 0, 101], 'c': [0, 0, 20], 'd': [0, 0, 0]})
assert adj[3] == 0 and (Db['dk'][:, 3] == before[:, 3]).all(), 'at kickoff the line is unchanged'
assert 1.8 < adj[0] < 2.2, f'95 yards with a quarter left: about a 70% chance of +3 ({adj[0]:.2f})'
assert -0.25 < adj[1] < -0.1 and -0.25 < adj[2] < -0.1, 'past the mark (already in his points) or far from it: the bonus share comes out'
bon = Db['dk'][:, 0] - np.maximum(0, (18 - pre) * 0.25 + 8 * 0.5 * Zb[:, 0])
assert (np.isclose(bon, 0) | np.isclose(bon, 3)).all(), 'the bonus is all or nothing'
print('live ok')
