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

bbmdb is gone (2026-12-30: bbmdb.com forwards to udtracker.app, whose robots.txt shuts out scripts), so this preview IS
the Week 17 page: our own projection against the likely field from your draft rooms.

During the games: `--sweat --live` (build/live.py runs it each pass, after writing the live read
{dir}/w17_preview_live.json). Each player gets his points so far and his game's state, each finalist its best-ball
points now, the page the live block late_weeks writes (`live`, `live_updated`, the games still to play, the schedule's
scores), and the sweat is re-run on the games as they stand (finals_value.py --live). A player's line on the page is
the one from before his game started ({dir}/w17_preview_lines.json). The sweat from before the first kickoff is kept as
finals_sweat_w17_pre.json: its numbers go beside the live ones (`pre`). `--dir=DIR`: write and read there (a rehearsal).
"""
import collections
import json
import os
import shutil
import subprocess
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DOCS, POS_CODE, PROC, ROOT, best_ball, load_weekly_2026, norm_name  # noqa: E402
import late_weeks  # noqa: E402
import props_proj  # noqa: E402

WEEK = 17
DIR = next((a.split('=', 1)[1] for a in sys.argv if a.startswith('--dir=')), None)
LIVE = '--live' in sys.argv
OUT = os.path.join(DIR or os.path.join(DOCS, 'data'), f'week{WEEK}.json')
LIVE_DIR = DIR or os.path.join(ROOT, 'data', 'live')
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


SWEAT_F = os.path.join(DIR or PROC, f'finals_sweat_w{WEEK}.json')
SWEAT_PRE = os.path.join(DIR or PROC, f'finals_sweat_w{WEEK}_pre.json')       # the last sweat before the first kickoff
SWEAT_MIN = 5.0         # a field player with a smaller effect (dollars per +1 SD) is left off the page


def sweat_part(players, game_of, last_team, codes, live=None):
    """the sweat file for the page, or None: players keep the cards' spelling, with their game and kickoff. live: the
    live read; adds each player's points so far and state, and the pre-kickoff numbers (`pre`)"""
    if not os.path.exists(SWEAT_F):
        return None
    S = json.load(open(SWEAT_F, encoding='utf-8'))
    PRE = json.load(open(SWEAT_PRE, encoding='utf-8')) if live and os.path.exists(SWEAT_PRE) else None
    if PRE and set(PRE['teams']) != set(S['teams']):
        PRE = None
    eff_pre = {p['key']: p['eff'] for p in PRE['players']} if PRE else {}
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
        mp = players.get(k) or {}
        row = dict(name=mp.get('name', p['name']), pos=p['pos'], team=team, opp=opp, kick=g['kick'] if g else None,
                   line=round(p['m'], 1) if mp.get('line') is None else mp['line'], src=mp.get('src', p['src']), mine=p['mine'],
                   own={t: round(100 * v, 1) for t, v in p['own'].items()}, eff=p['eff'], by=p['by'])
        if live:
            row['state'], row['now'] = live_of(live, k, team)
            row['eff_pre'] = eff_pre.get(k)
        rows.append(row)
    def rd(x):          # the page's files carry no long numbers (late_weeks.write refuses 9+ digits: ids)
        if isinstance(x, float):
            return round(x, 6) if abs(x) < 1 else round(x, 2)
        if isinstance(x, dict):
            return {k: rd(v) for k, v in x.items()}
        return x
    out = dict(built=S['built'], props=S['props'], n_sim=S['n_sim'], teams=rd(S['teams']), total=rd(S['total']),
               hurt16=S.get('hurt16', []), players=rows)
    if PRE:
        out['pre'] = dict(built=PRE['built'], total=rd({k: PRE['total'][k] for k in ('ev', 'p_any_first', 'pct', 'p_over')}),
                          teams=rd({c: {k: t[k] for k in ('ev', 'p_first', 'p_top10', 'p_over_min', 'proj')} for c, t in PRE['teams'].items()}),
                          )
    return out


def live_of(L, k, team):
    """(state of his game: 'pre' | 'in' | 'final' | None, his Underdog points so far or None)"""
    g = L['state'].get(L['team'].get(k) or team)
    if g is None or g == 'pre':
        return g, None
    x = L['pts'].get(k)
    return g, round(x[1], 2) if x else 0.0


def read_live():
    """the live read build/live.py wrote for this pass, with `state` {team: game state}"""
    L = json.load(open(os.path.join(LIVE_DIR, 'w17_preview_live.json'), encoding='utf-8'))
    L['state'] = {}
    for g in L['games']:
        L['state'][g['away']] = L['state'][g['home']] = g['state']
    return L


def live_block(J, L):
    """the page's live fields, as late_weeks.live_fields writes them for the full page: live_updated, live (games),
    the games still to play, the schedule's scores"""
    G = sorted(L['games'], key=lambda x: (x.get('kickoff') or '', x['game']))
    order = {g['game']: i for i, g in enumerate(J['schedule'])}
    J['live_updated'] = L['updated']
    J['games'] = sorted((x['game'] for x in G if x['state'] != 'final'), key=lambda g: (order.get(g, len(order)), g))
    by_game = {x['game']: x for x in G}
    for sg in J['schedule']:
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
                                 clock=late_weeks._clock(x.get('clock')) if x['state'] == 'in' else None, detail=x.get('detail'),
                                 kickoff=x.get('kickoff'), left=x.get('left')) for x in G])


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

    L = read_live() if LIVE else None
    lines_f = os.path.join(LIVE_DIR, 'w17_preview_lines.json')
    held = json.load(open(lines_f, encoding='utf-8')) if L and os.path.exists(lines_f) else {}

    def line(k):
        """his week-17 line and where it comes from; live: the one held from before his game started"""
        if L:
            st, _ = live_of(L, k, last_team.get(k))
            if st in ('in', 'final') and k in held:
                return tuple(held[k])
            m_src = line0(k)
            if st in (None, 'pre'):
                held[k] = list(m_src)
            return m_src
        return line0(k)

    def line0(k):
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
            row = dict(name=name, pos=pos, pts16=p16, field=round(100 * sh[k], 1) if k in sh else None)
            if L:
                players[k]['state'], players[k]['now'] = row['state'], row['now'] = live_of(L, k, team)
            rows.append(row)
        if L:           # best-ball points now, and how many of its players have yet to finish
            v = np.array([r_.get('now') or 0.0 for r_ in rows])
            pc = np.array([POS_CODE.get(r_['pos'], -1) for r_ in rows])
            t['now'] = round(float(best_ball(v, pc, t['fmt'])), 2)
            t['left'] = sum(1 for r_ in rows if r_['state'] in ('pre', 'in') and players[norm_name(r_['name'])]['line'] > 0)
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
    if L:
        live_block(J, L)
        os.makedirs(LIVE_DIR, exist_ok=True)
        with open(lines_f, 'w', encoding='utf-8') as f:
            json.dump(held, f)
        started = any(g['state'] != 'pre' for g in L['games'])
        if started and not os.path.exists(SWEAT_PRE) and os.path.exists(SWEAT_F):
            first = min(pd.Timestamp(g['kickoff']) for g in L['games'] if g.get('kickoff'))
            if pd.Timestamp(json.load(open(SWEAT_F, encoding='utf-8'))['built']) < first:
                shutil.copy2(SWEAT_F, SWEAT_PRE)        # the updater started after kickoff: the last sweat from before it
    if '--sweat' in sys.argv:
        late_weeks.write(J, OUT)        # finals_value.py --sweat reads the finalists from it
        r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'finals_value.py'),
                            '--sweat'] + (['--no-fetch'] if '--no-fetch' in sys.argv else []) + (['--live'] if L else [])
                           + ([f'--dir={DIR}'] if DIR else []))
        if r.returncode:
            sys.exit('finals_value.py --sweat failed: the preview is written without a new sweat')
        if L and not any(g['state'] != 'pre' for g in L['games']):
            shutil.copy2(SWEAT_F, SWEAT_PRE)            # no game started yet: this is the "before kickoff" sweat
    sw = J['preview']['sweat'] = sweat_part(players, game_of, last_team, [t['code'] for t in teams], live=L)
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
