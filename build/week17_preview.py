"""Week 17 before bbmdb serves the finals: docs/data/week17.json with only your own finalists, so the Week 17 tab shows
from the end of week 16 on. Run by hand after week 16 (`py build/week17_preview.py`); late_weeks.build(17) writes the
full file over it once bbmdb serves the finals' pods (ud_real_s17.json), and this script then refuses to run.

For each Underdog team that reached week 17 (docs/data/week16.json, the final read):
  * the final: its seats, what the seat is worth (late_weeks' seat value from finals_value_w17.json), the finals
    model's projection, the field's average projection, its chance of first and of the top five (finals_value.py);
  * every player's week-17 game and kickoff, his half-PPR line from the sportsbook props (props_proj.py, FF Starters'
    method), or his 2026 line when the books have none yet, 0 when he hasn't played since week 13 or the owner's
    status file has him out for week 17;
  * how common he was in that tournament's week-16 field (bbmdb's week-16 player table: the share of the week-16 teams
    that had him), the stand-in for the finals' field until bbmdb serves it.
Then the players on two or more of your finalists and the games your finalists' players are in.
DraftKings: no lineup reached a final unless week16.json's DraftKings part says one won its group.

The sweat: `py build/week17_preview.py --sweat` writes the preview, runs `finals_value.py --sweat` on its finalists
(a minute or two) and writes the preview again with the result (data/processed/finals_sweat_w17.json): what the
finals are worth now with the books' lines, each final's chances, the spread of the total, and the players to root
for and against (each one's effect on the total in dollars per +1 SD of his week-17 points, his teammates held as
simulated). Without --sweat an existing sweat file is put in as it is, with its build time.
"""
import collections
import json
import os
import subprocess
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DOCS, PROC, ROOT, load_weekly_2026, norm_name  # noqa: E402
import late_weeks  # noqa: E402
import props_proj  # noqa: E402

WEEK = 17
OUT = os.path.join(DOCS, 'data', f'week{WEEK}.json')
STATUS = os.path.join(ROOT, 'data', 'external', 'player_status.csv')
LAST_OK = 13            # finals_value.py: no game since week 13 = not playing
UD_FMT = {'ud': 'QB, 2 RB, 3 WR, TE, FLEX', 'ud_sf': 'QB, 2 RB, 2 WR, TE, FLEX, SUPERFLEX'}


def week16_teams(J):
    """your Underdog teams through to week 17: code, contest, roster [(name, pos, week-16 points)], pod finish"""
    out = []
    for t in J['ud']['teams']:
        if not t.get('now'):
            continue
        pod = J['ud']['pods'][t['pod']]
        card = ([c for c in pod['cards'] if c.get('sel')] or [c for c in pod['cards'] if c.get('me')])[0]
        out.append(dict(code=t['code'], contest=t['t'], drafted=t.get('d'), pts16=t['pts'], place16=t['rank'],
                        pod16=t['size'], seat=t.get('seat'), seat_how=t.get('seat_how'),
                        fmt='ud_sf' if 'superflex' in t['t'].lower() else 'ud',
                        roster=[(x[0], x[1], x[2]) for x in card['p']]))
    return out


def field_share():
    """tournament -> {player key: share of its week-16 teams that had him} (bbmdb's week-16 player table)"""
    f = os.path.join(ROOT, 'data', 'external', 'bbmdb_players_s16.json')
    if not os.path.exists(f):
        return {}
    T = json.load(open(f, encoding='utf-8'))['tournaments']
    out = {}
    for name, x in T.items():
        n = (x.get('sum_rostered') or 0) / 18
        if n > 0:
            out[name] = {norm_name(r['player']): r['rostered_teams'] / n for r in x['rows']}
    return out


def owner_out():
    """(week-17 rows marked out: {key: note}, players the owner marked hurt in week 16)"""
    if not os.path.exists(STATUS):
        return {}, set()
    st = pd.read_csv(STATUS)
    s_ = st.status.str.strip().str.lower()
    out = st[(st.week == WEEK) & (s_ == 'out')]
    hurt = st[(st.week == WEEK - 1) & (s_ == 'done') & st.note.str.contains('hurt', case=False, na=False)]
    return {norm_name(p): n for p, n in zip(out.player, out.note)}, {norm_name(p) for p in hurt.player}


SWEAT_F = os.path.join(PROC, f'finals_sweat_w{WEEK}.json')
SWEAT_MIN = 5.0         # a field player with a smaller effect (dollars per +1 SD) is left off the page


def sweat_part(players, game_of, last_team, codes):
    """the sweat file for the page, or None: players keep the cards' spelling, with their game and kickoff"""
    if not os.path.exists(SWEAT_F):
        return None
    S = json.load(open(SWEAT_F, encoding='utf-8'))
    if set(S['teams']) != set(codes):
        print(f'{os.path.basename(SWEAT_F)} is for {sorted(S["teams"])}, not this week\'s finalists: left off')
        return None
    rows = []
    for p in S['players']:
        if not p['mine'] and abs(p['eff']) < SWEAT_MIN:
            continue
        k = p['key']
        team = (players.get(k) or {}).get('team') or p['team'] or last_team.get(k)
        g, opp = game_of.get(team, (None, 'no game'))
        rows.append(dict(name=players[k]['name'] if k in players else p['name'], pos=p['pos'], team=team, opp=opp,
                         kick=g['kick'] if g else None, line=round(p['m'], 1), src=p['src'], mine=p['mine'],
                         own={t: round(100 * v, 1) for t, v in p['own'].items()}, eff=p['eff'], by=p['by']))
    def rd(x):          # the page's files carry no long numbers (late_weeks.write refuses 9+ digits: ids)
        if isinstance(x, float):
            return round(x, 6) if abs(x) < 1 else round(x, 2)
        if isinstance(x, dict):
            return {k: rd(v) for k, v in x.items()}
        return x
    return dict(built=S['built'], props=S['props'], n_sim=S['n_sim'], teams=rd(S['teams']), total=rd(S['total']),
                hurt16=S.get('hurt16', []), players=rows)


def main():
    if os.path.exists(os.path.join(PROC, f'ud_real_s{WEEK}.json')):
        sys.exit(f'bbmdb serves week {WEEK}: build the full page instead (py build/late_weeks.py --week={WEEK})')
    J16 = json.load(open(os.path.join(DOCS, 'data', 'week16.json'), encoding='utf-8'))
    if J16.get('games'):
        sys.exit('week 16 is not over yet')
    teams = week16_teams(J16)
    FV = json.load(open(os.path.join(PROC, 'finals_value_w17.json'), encoding='utf-8'))
    share = field_share()
    out_note, hurt16 = owner_out()

    w = load_weekly_2026()
    last_week = w.groupby('key').week.max().to_dict()
    last_team = w.sort_values('week').groupby('key').team.last().to_dict()
    hist = {k: g.sort_values('week').ud.values for k, g in w.groupby('key')}
    # week 16 is in the live box scores (nflverse comes later): a player with a line there played week 16
    played16 = set()
    for f in os.listdir(os.path.join(ROOT, 'data', 'live')):
        if f.startswith('w16_') and f.endswith('.json') and f.count('_') == 2:
            for r in json.load(open(os.path.join(ROOT, 'data', 'live', f), encoding='utf-8')).get('rows', []):
                if r.get('key'):
                    played16.add(r['key'])
                    last_team.setdefault(r['key'], r.get('team'))
    for k in played16:
        last_week[k] = 16

    sched = late_weeks.schedule(WEEK)
    n_games, left = late_weeks.games(WEEK)
    odds = props_proj.load(fetch='--no-fetch' not in sys.argv)
    # nflverse lists a game whose time isn't set yet (Saturday games, flexes) at Sunday 1 pm: the books' kickoff wins
    kick = collections.Counter((p.get('matchup'), p.get('kickoffTime')) for p in (odds or {}).get('players', []) if p.get('kickoffTime'))
    feed_kick = {}
    for (mu, k_), _ in kick.most_common():
        feed_kick.setdefault(mu, k_)
    for g in sched:
        k_ = feed_kick.get(props_proj.matchup_code(g['away'], g['home']))
        if k_ and not g['final']:
            g['kick'] = pd.Timestamp(k_).tz_convert('UTC').strftime('%Y-%m-%dT%H:%M:%SZ')
    sched.sort(key=lambda g: (g['kick'], g['away']))
    game_of = {}
    for g in sched:
        game_of[g['away']] = (g, f"at {g['home']}")
        game_of[g['home']] = (g, f"vs {g['away']}")

    avg = w.assign(any_tds=w.rushing_tds.fillna(0) + w.receiving_tds.fillna(0)).groupby('key').agg(
        pass_yds=('passing_yards', 'mean'), pass_tds=('passing_tds', 'mean'), rush_yds=('rushing_yards', 'mean'),
        rec_yds=('receiving_yards', 'mean'), receptions=('receptions', 'mean'), any_tds=('any_tds', 'mean'))
    pos_of = {norm_name(n): p for t in teams for n, p, _ in t['roster']}
    codes = {props_proj.matchup_code(g['away'], g['home']) for g in sched}
    pp = props_proj.projections(odds, codes, avg.to_dict('index'), pos_of) if odds else {}

    def line(k):
        lw = last_week.get(k)
        if k in out_note:
            return 0.0, 'out (your note)'
        if k in pp:                      # a prop posted: the books expect him to play
            return round(pp[k]['m_ud'], 1), 'props'
        if lw is None or lw <= LAST_OK:
            return 0.0, f'has not played since week {lw}' if lw else 'no 2026 games'
        x = hist.get(k)
        if x is None or not len(x):
            return 0.0, 'no 2026 games'
        why = 'hurt in week 16; ' if k in hurt16 else ''
        return round(0.5 * x.mean() + 0.5 * x[-6:].mean(), 1), f'season ({why}no line yet)'

    players, on = {}, collections.defaultdict(list)
    for t in teams:
        fv = FV['teams'].get(t['code'], {})
        t.update(seats=fv.get('seats'), proj=fv.get('proj'), field_proj=fv.get('field_proj'),
                 p_first=fv.get('p_first_fair'), p_top5=fv.get('p_top5_raw'), lineup=UD_FMT[t['fmt']])
        sh = share.get(t['contest'], {})
        rows = []
        for name, pos, p16 in t['roster']:
            k = norm_name(name)
            on[k].append(t['code'])
            m, src = line(k)
            team = last_team.get(k)
            g, opp = game_of.get(team, (None, 'no game'))
            players[k] = dict(name=name, pos=pos, team=team, opp=opp, game=g['game'] if g else None,
                              kick=g['kick'] if g else None, line=m, src=src)
            rows.append(dict(name=name, pos=pos, pts16=p16, field=round(100 * sh[k], 1) if k in sh else None))
        t['players'] = rows
        live = [r for r in rows if players[norm_name(r['name'])]['line'] > 0]
        fs = [r['field'] for r in live if r['field'] is not None]
        t['field_avg'] = round(sum(fs) / len(fs), 1) if fs else None
        t['dead'] = [r['name'] for r in rows if players[norm_name(r['name'])]['line'] == 0]
        del t['roster']
    shared = sorted(([players[k]['name'], v] for k, v in on.items() if len(v) > 1),
                    key=lambda x: (-len(x[1]), -players[norm_name(x[0])]['line']))
    by_game = collections.defaultdict(list)
    for k, codes_ in on.items():
        p = players[k]
        if p['game'] and p['line'] > 0:
            by_game[p['game']].append([p['name'], len(codes_)])
    games_ = [dict(game=g['game'], kick=g['kick'], spots=sum(n for _, n in by_game[g['game']]),
                   players=sorted(by_game[g['game']], key=lambda x: (-x[1], x[0]))) for g in sched if by_game.get(g['game'])]
    dk_won = [t['code'] for t in (J16.get('dk') or {}).get('teams', []) if (t.get('res') or {}).get('adv')]
    J = dict(built=pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%dT%H:%M:%SZ'), week=WEEK, final_round=True,
             n_games=n_games, games=left, schedule=sched, ud=None, dk=None, players=[],
             preview=dict(teams=teams, players={v['name']: v for v in players.values()}, shared=shared, games=games_, dk_finalists=dk_won,
                          props=(odds or {}).get('lastUpdated'), finals_built=FV.get('built'),
                          field_from='bbmdb week-16 field'))
    if '--sweat' in sys.argv:
        late_weeks.write(J, OUT)        # finals_value.py --sweat reads the finalists from it
        r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'finals_value.py'),
                            '--sweat'] + (['--no-fetch'] if '--no-fetch' in sys.argv else []))
        if r.returncode:
            sys.exit('finals_value.py --sweat failed: the preview is written without a new sweat')
    sw = J['preview']['sweat'] = sweat_part(players, game_of, last_team, [t['code'] for t in teams])
    if sw:      # one set of numbers on the tab: the teams' projections and chances from the sweat (the books' lines)
        for t in teams:
            s_ = sw['teams'][t['code']]
            t.update(proj=s_['proj'], field_proj=s_['field_proj'], p_first=s_['p_first'], p_top5=s_['p_top5'])
        J['preview']['team_from'] = 'sweat'
    late_weeks.write(J, OUT)
    if sw:
        print(f"sweat (built {sw['built']}): expected ${sw['total']['ev']:,.2f}, {len(sw['players'])} players on the page")
    print(f'wrote {OUT}: preview, {len(teams)} Underdog finalists, {len(shared)} shared players, {len(games_)} games, '
          f'{sum(p["src"] == "props" for p in players.values())} of {len(players)} players on props')


if __name__ == '__main__':
    main()
