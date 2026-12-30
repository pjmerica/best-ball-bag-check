"""Gameday refresh for the Week 16 / Week 17 tab: live stats from ESPN, the chances re-simulated on what is left.

    py build/live.py                 # one pass (about a minute): ESPN -> sweat -> docs/data/week16.json, then a summary
    py build/live.py --every 10      # a pass every 10 minutes until the week's last game is final
    py build/live.py --every 10 --push    # ... and commit and push docs/data/week16.json alone after a pass that changed it
    py build/live.py --dry-run       # writes to the scratch folder (--out DIR), prints what --push would commit
    py build/live.py --rehearse      # a dry run on week-15 box scores: the first 4 games final, the 5th at halftime
                                     # (--scenario 16,0: every game final)

Each pass:
  1. ESPN's public scoreboard (one request for the week) gives every game's state: not started, in progress (quarter,
     clock) or final. Box scores (`summary?event=`) are read for the games that have started and that nflverse's weekly
     stats file does not have yet; a final game's box score is kept in data/live/ (private) once it has been final for
     half an hour. No key, and nothing about the owner is sent.
  2. Each player's line becomes nflverse's columns (passing/rushing/receiving yards and TDs, interceptions, receptions,
     fumbles lost, kick and punt return TDs; two-point conversions from the scoring plays) and is scored with
     common.dk_points / common.ud_points, the functions that score nflverse. Players are matched by common.norm_name,
     and by team when two share a name.
  3. sweat.py re-runs on what is left (sweat.main(live=...)): a final game's points are fixed, a player in a game in
     progress has his points so far plus his projection times the share of the game left (its spread times the square
     root of that share), a game not started is simulated as before. Every Underdog card and DraftKings card is
     re-scored; the effects (who you're sweating) are on what is left.
  4. late_weeks.py writes docs/data/week16.json with the live fields (late_weeks.live_fields): `live_updated`, `live`
     (every game's score and status, every rostered player's points so far), each card's and team's points now.
  5. A one-screen summary: each team's chance now against before kickoff, the biggest swings.

nflverse stays the source for a game once its stats are in data/nflverse (run_all.py downloads them); ESPN fills the
gap until then. Never contacts DraftKings.

Week 17 without bbmdb (bbmdb.com forwards to udtracker.app since 2026-12-30, which shuts out scripts): when week17.json is
week17_preview.py's page and no ud_real_s17.json exists, a pass (run_preview_pass) reads ESPN the same way, writes the
live read to data/live/w17_preview_live.json and runs `week17_preview.py --sweat --live`: the finals simulation on the
games as they stand, against the likely field from your draft rooms. `--week 17` or no --week picks it.
"""
import argparse
import gzip
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DOCS, NFLVERSE, ROOT, SEASON, dk_points, norm_name, ud_points  # noqa: E402
import final_sweat  # noqa: E402

UA = 'bestball-portfolio-analysis/1.0 (personal research; low volume)'      # the same as run_all.py
API = 'https://site.api.espn.com/apis/site/v2/sports/football/nfl'
ESPN_TEAM = {'WSH': 'WAS', 'LAR': 'LA'}          # ESPN's codes that nflverse spells differently
CACHE = os.path.join(ROOT, 'data', 'live')       # private (data/ is gitignored)
FINAL_SETTLE_MIN = 30                            # a final box score is re-read for this long, then kept
PAUSE = 0.4                                      # seconds between ESPN requests

# ESPN box-score category / key -> nflverse column
BOX = {
    ('passing', 'passingYards'): 'passing_yards',
    ('passing', 'passingTouchdowns'): 'passing_tds',
    ('passing', 'interceptions'): 'passing_interceptions',
    ('rushing', 'rushingYards'): 'rushing_yards',
    ('rushing', 'rushingTouchdowns'): 'rushing_tds',
    ('receiving', 'receptions'): 'receptions',
    ('receiving', 'receivingYards'): 'receiving_yards',
    ('receiving', 'receivingTouchdowns'): 'receiving_tds',
    ('fumbles', 'fumblesLost'): 'fumbles_lost_total',
    ('kickReturns', 'kickReturnTouchdowns'): 'special_teams_tds',
    ('puntReturns', 'puntReturnTouchdowns'): 'special_teams_tds',
}
STATS = sorted(set(BOX.values()) | {'passing_2pt_conversions', 'rushing_2pt_conversions', 'receiving_2pt_conversions',
                                    'fumble_recovery_tds'})
OFFENSE = ('passing', 'rushing', 'receiving')
PASS_2PT = re.compile(r'\(([^()]+?) Pass to ([^()]+?) for Two-Point Conversion\)', re.I)
RUN_2PT = re.compile(r'\(([^()]+?) (?:Run|Rush) for Two-Point Conversion\)', re.I)
SCORER = re.compile(r'^(.+?) \d+ Yd\b')


def team_code(abbr):
    return ESPN_TEAM.get(abbr, abbr)


# ---------------------------------------------------------------- ESPN
def get_json(url, tries=3):
    """one public ESPN request (a generic User-Agent, nothing else); retries twice on a network error or a 5xx/429"""
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Encoding': 'gzip'})
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read()
                if r.headers.get('Content-Encoding') == 'gzip':
                    data = gzip.decompress(data)
            return json.loads(data.decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or i == tries - 1:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if i == tries - 1:
                raise
        time.sleep(5 * (i + 1))


def parse_scoreboard(d):
    """ESPN's scoreboard -> one dict per game: away/home (nflverse codes), score, state ('pre' | 'in' | 'final'),
    quarter, seconds left in it, ESPN's short status, kickoff (UTC), share of the game left"""
    out = []
    for e in d.get('events', []):
        c = e['competitions'][0]
        side = {x['homeAway']: x for x in c['competitors']}
        st = e.get('status') or c.get('status') or {}
        ty = st.get('type') or {}
        state = {'pre': 'pre', 'in': 'in', 'post': 'final' if ty.get('completed') else 'pre'}.get(ty.get('state'), 'pre')
        g = dict(eid=str(e['id']), away=team_code(side['away']['team']['abbreviation']),
                 home=team_code(side['home']['team']['abbreviation']),
                 a_score=_int(side['away'].get('score')), h_score=_int(side['home'].get('score')),
                 state=state, period=_int(st.get('period')), clock=float(st.get('clock') or 0.0),
                 detail=ty.get('shortDetail') or ty.get('detail') or '', kickoff=e.get('date'),
                 status=ty.get('name'))
        if ty.get('state') == 'post' and not ty.get('completed'):
            g['detail'] = (g['detail'] or 'postponed') + ' (not played: simulated as still to play)'
        g['game'] = f"{g['away']} at {g['home']}"
        g['left'] = share_left(g)
        out.append(g)
    return out


def _int(x):
    try:
        return int(x)
    except (TypeError, ValueError):
        return None


def share_left(g):
    """share of the game still to play: 1 before kickoff, 0 once final; in a game, the regulation minutes left over
    60 (halftime 0.5; overtime counts its own clock, at most 10 of 60 minutes)"""
    if g['state'] != 'in':
        return 1.0 if g['state'] == 'pre' else 0.0
    p, clock = g.get('period') or 1, max(float(g.get('clock') or 0.0), 0.0)
    if p <= 4:
        left = ((4 - p) * 900 + min(clock, 900)) / 3600
    else:
        left = min(clock, 600) / 3600
    return round(min(max(left, 0.0), 1.0), 4)


def parse_box(summary):
    """ESPN's box score of one game -> DataFrame, one row per player with a line: name, key, team, nflverse's
    stat columns, dk and ud points (common.dk_points / ud_points, as nflverse is scored)"""
    rows = {}

    def row(name, team):
        k = (norm_name(name), team)
        if k not in rows:
            rows[k] = dict(name=name, key=k[0], team=team, offense=False, **{s: 0.0 for s in STATS})
        return rows[k]

    for t in (summary.get('boxscore') or {}).get('players', []):
        team = team_code(t['team']['abbreviation'])
        for cat in t.get('statistics', []):
            keys = cat.get('keys') or []
            for a in cat.get('athletes', []):
                vals = dict(zip(keys, a.get('stats', [])))
                cols = {BOX[(cat['name'], k)]: _num(v) for k, v in vals.items() if (cat['name'], k) in BOX}
                if cat['name'] not in OFFENSE and not any(cols.values()):
                    continue        # a defender's tackle line, a fumble recovered: nothing either site counts
                r = row(a['athlete']['displayName'], team)
                r['offense'] |= cat['name'] in OFFENSE
                for c, v in cols.items():
                    r[c] += v
    # two-point conversions, fumble-return and blocked-kick touchdowns are only in the scoring plays (nflverse books
    # them as fumble_recovery_tds / special_teams_tds; kick and punt return TDs are in the box score)
    for sp in summary.get('scoringPlays', []):
        team = team_code(((sp.get('team') or {}).get('abbreviation')) or '')
        text = sp.get('text') or ''
        kind = ((sp.get('type') or {}).get('text') or '').lower()
        m = PASS_2PT.search(text)
        if m:
            row(m.group(1).strip(), team)['passing_2pt_conversions'] += 1
            row(m.group(2).strip(), team)['receiving_2pt_conversions'] += 1
        m = RUN_2PT.search(text)
        if m:
            row(m.group(1).strip(), team)['rushing_2pt_conversions'] += 1
        m = SCORER.match(text)
        if m and 'touchdown' in kind:
            if 'fumble' in kind:
                row(m.group(1).strip(), team)['fumble_recovery_tds'] += 1
            elif 'blocked' in kind or 'missed field goal' in kind:
                row(m.group(1).strip(), team)['special_teams_tds'] += 1
    df = pd.DataFrame(list(rows.values()), columns=['name', 'key', 'team', 'offense'] + STATS)
    df['dk'] = dk_points(df).round(2)
    df['ud'] = ud_points(df).round(2)
    return df


def _num(v):
    try:
        return float(str(v).split('/')[0])
    except ValueError:
        return 0.0


def scoreboard(week, season=SEASON):
    return parse_scoreboard(get_json(f'{API}/scoreboard?seasontype=2&week={week}&dates={season}'))


def box_scores(games, week, skip_games=(), log=print):
    """{game: DataFrame} for every game that has started and is not in skip_games (nflverse has its stats). A final
    game's box score is kept in data/live/ once it has been final for FINAL_SETTLE_MIN minutes, and not read again."""
    os.makedirs(CACHE, exist_ok=True)
    out, n_req = {}, 0
    now = pd.Timestamp.now(tz='UTC')
    for g in games:
        if g['state'] == 'pre' or g['game'] in skip_games:
            continue
        f = os.path.join(CACHE, f"w{week}_{g['away']}_{g['home']}.json")
        c = json.load(open(f, encoding='utf-8')) if os.path.exists(f) else None
        if (c and g['state'] == 'final' and c.get('final_since')
                and pd.Timestamp(c['fetched']) - pd.Timestamp(c['final_since']) >= pd.Timedelta(minutes=FINAL_SETTLE_MIN)):
            out[g['game']] = pd.DataFrame(c['rows'])
            continue
        if n_req:
            time.sleep(PAUSE)
        try:
            df = parse_box(get_json(f"{API}/summary?event={g['eid']}"))
        except Exception as e:              # keep the last copy if ESPN fails this time
            log(f"  {g['game']}: box score not read ({e.__class__.__name__}: {e})" + ('; using the last copy' if c else ''))
            if c:
                out[g['game']] = pd.DataFrame(c['rows'])
            continue
        n_req += 1
        final_since = (c or {}).get('final_since') if g['state'] == 'final' else None
        if g['state'] == 'final' and not final_since:
            final_since = now.isoformat()
        json.dump(dict(game=g['game'], state=g['state'], fetched=now.isoformat(), final_since=final_since,
                       rows=df.to_dict('records')), open(f, 'w', encoding='utf-8'))
        out[g['game']] = df
    return out, n_req


# ---------------------------------------------------------------- matching ESPN's names to the project's keys
def resolve(df, known):
    """Each ESPN row's project key. known: {key: team} (nflverse's latest team for every 2026 player). The row's own
    name when known; else the one known player of the same team with the same last name and first initial (ESPN's
    "Matt Hibner" is nflverse's "Matthew Hibner"); else its own name. Returns the keys and the renamings."""
    by_team = {}
    for k, t in known.items():
        by_team.setdefault(t, []).append(k)
    own = set(df.key)
    keys, renamed = [], []
    for name, key, team in zip(df.name, df.key, df.team):
        if key in known or not key:
            keys.append(key)
            continue
        last, first = key.split()[-1], key[:1]
        cand = [k for k in by_team.get(team, []) if k.split()[-1] == last and k[:1] == first and k not in own]
        if len(cand) == 1:
            keys.append(cand[0])
            renamed.append(f'{name} ({team}) = {cand[0]}')
        else:
            keys.append(key)
    return keys, renamed


def points_by_key(rows, known, yds=None):
    """{key: (dk, ud, team)}: one line per player; two players with one name keep the one on his nflverse team.
    yds: a dict to fill with key -> [passing, rushing, receiving yards] from the same line (sweat.live_dk_bonus)"""
    out, clash = {}, []
    for k, grp in rows.groupby('key', sort=False):
        if len(grp) > 1:
            pick = grp[grp.team == known.get(k)]
            grp = pick if len(pick) else grp.iloc[:1]
            clash.append(k)
        x = grp.iloc[0]
        out[k] = (float(x.dk), float(x.ud), x.team)
        if yds is not None:
            yds[k] = [float(x.get(c, 0) or 0) if pd.notna(x.get(c, 0)) else 0.0 for c in ('passing_yards', 'rushing_yards', 'receiving_yards')]
    return out, clash


# ---------------------------------------------------------------- a rehearsal: week-15 box scores on week 16's games
def rehearsal_games(week, n_final=4, n_half=1):
    """week's games from nflverse's schedule, in kickoff order: the first n_final final, the next n_half at halftime"""
    g = pd.read_csv(os.path.join(NFLVERSE, 'games.csv'))
    g = g[(g.season == SEASON) & (g.week == week) & (g.game_type == 'REG')].copy()
    g['kick'] = pd.to_datetime(g.gameday + ' ' + g.gametime).dt.tz_localize('America/New_York').dt.tz_convert('UTC')
    out = []
    for i, x in enumerate(g.sort_values(['kick', 'game_id']).itertuples()):
        state = 'final' if i < n_final else 'in' if i < n_final + n_half else 'pre'
        d = dict(eid=None, away=x.away_team, home=x.home_team, a_score=None, h_score=None, state=state,
                 period=2 if state == 'in' else (4 if state == 'final' else 0), clock=0.0,
                 detail={'final': 'Final', 'in': 'Halftime'}.get(state, x.kick.strftime('%a %H:%M UTC')) + ' (rehearsal)',
                 kickoff=x.kick.strftime('%Y-%m-%dT%H:%MZ'), status=None)
        d['game'] = f"{d['away']} at {d['home']}"
        d['left'] = share_left(d)
        out.append(d)
    return out


def rehearsal_rows(games, src_week, log=print):
    """each started game's teams get their src_week ESPN lines (halved at halftime: every stat times 0.5, re-scored)"""
    src = scoreboard(src_week)
    score = {x['away']: x['a_score'] or 0 for x in src} | {x['home']: x['h_score'] or 0 for x in src}
    boxes, n = box_scores(src, src_week, log=log)
    lines = pd.concat(boxes.values(), ignore_index=True) if boxes else pd.DataFrame(columns=['team'])
    out = []
    for g in games:
        if g['state'] == 'pre':
            continue
        x = lines[lines.team.isin([g['away'], g['home']])].copy()
        if g['state'] == 'in':
            x[STATS] = x[STATS] * 0.5
            x['dk'], x['ud'] = dk_points(x).round(2), ud_points(x).round(2)
        half = 0.5 if g['state'] == 'in' else 1.0       # the score: each team's src_week score
        g['a_score'], g['h_score'] = (int(score.get(g['away'], 0) * half), int(score.get(g['home'], 0) * half))
        out.append(x)
    return (pd.concat(out, ignore_index=True) if out else lines.iloc[:0]), n


# ---------------------------------------------------------------- one pass
def frozen_path(out_dir, week):
    return os.path.join(out_dir or CACHE, f'w{week}_frozen.json')


def load_frozen(path, pre_file):
    """projections held for games that have started: the last pass's, else the before-kickoff run's"""
    if os.path.exists(path):
        return json.load(open(path, encoding='utf-8'))
    if os.path.exists(pre_file):
        pre = json.load(open(pre_file, encoding='utf-8'))
        return {norm_name(p['name']): dict(m_ud=p['m_ud'], s_ud=p['s_ud'], m_dk=p['m_dk'], s_dk=p['s_dk'], src=p['src'],
                                           out=bool(p['out'])) for p in pre.get('players', [])}
    return {}


PROC = os.path.join(ROOT, 'data', 'processed')
BUILD = os.path.dirname(os.path.abspath(__file__))


def preview_mode(args):
    """week 17 is week17_preview.py's page (no bbmdb finals): True when --week is 17 or not given, week 16 is over
    and there is no ud_real_s17.json"""
    if args.week not in (None, 17) or os.path.exists(os.path.join(PROC, 'ud_real_s17.json')):
        return False
    f = os.path.join(DOCS, 'data', 'week17.json')
    if not os.path.exists(f) or 'preview' not in json.load(open(f, encoding='utf-8')):
        return False
    J16 = json.load(open(os.path.join(DOCS, 'data', 'week16.json'), encoding='utf-8'))
    return args.week == 17 or not J16.get('games')


def run_preview_pass(args):
    """one Week 17 pass without bbmdb: ESPN -> data/live/w17_preview_live.json -> week17_preview.py --sweat --live"""
    t0 = time.time()
    week = 17
    from common import load_weekly_2026
    w = load_weekly_2026()
    known = w.sort_values('week').groupby('key').team.last().to_dict()
    log = io.StringIO()
    if args.rehearse:
        games = rehearsal_games(week, *[int(x) for x in args.scenario.split(',')])
        rows, n_req = rehearsal_rows(games, args.rehearse, log=lambda s_: print(s_, file=log))
        n_req += 1
        have = set()
    else:
        games = scoreboard(week)
        have = set(w.team[w.week == week])      # nflverse has these games' stats: it stays the source for them
        boxes, n_req = box_scores(games, week, skip_games={g['game'] for g in games if g['home'] in have},
                                  log=lambda s_: print(s_, file=log))
        n_req += 1
        for g in games:     # started, but no box score read yet and none kept: simulated as not started (not as 0 points)
            if g['state'] != 'pre' and g['game'] not in boxes and g['home'] not in have:
                g.update(state='pre', left=1.0, detail=f"{g['detail']} (no box score yet: simulated as not started)")
        rows = pd.concat(boxes.values(), ignore_index=True) if boxes else pd.DataFrame(columns=['name', 'key', 'team', 'dk', 'ud'])
    rows = rows.copy()
    rows['key'], renamed = resolve(rows, known) if len(rows) else ([], [])
    pts, clash = points_by_key(rows, known) if len(rows) else ({}, [])
    P = {k: [round(v[0], 2), round(v[1], 2)] for k, v in pts.items()}
    T = {k: v[2] for k, v in pts.items()}
    for x in w[(w.week == week) & w.team.isin(have)].itertuples():       # games nflverse has: its points
        P[x.key], T[x.key] = [round(float(x.dk), 2), round(float(x.ud), 2)], x.team
    d = args.out or CACHE
    os.makedirs(d, exist_ok=True)
    live = dict(updated=pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%dT%H:%M:%SZ'), source='ESPN' + (' (rehearsal)' if args.rehearse else ''),
                games=games, pts=P, team=T)
    tmp = os.path.join(d, 'w17_preview_live.json.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(live, f, default=str)
    os.replace(tmp, os.path.join(d, 'w17_preview_live.json'))
    cmd = ([sys.executable, os.path.join(BUILD, 'week17_preview.py'), '--sweat', '--live'] + (['--no-fetch'] if args.no_fetch else [])
           + ([f'--dir={args.out}'] if args.out else []))
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', cwd=ROOT)
    log.write(r.stdout + r.stderr)
    with open(os.path.join(d, f'w{week}_last_pass.log'), 'w', encoding='utf-8') as f:
        f.write(log.getvalue())
    if r.returncode:
        raise RuntimeError('week17_preview.py failed: ' + (r.stdout + r.stderr)[-800:])
    page = os.path.join(args.out or os.path.join(DOCS, 'data'), f'week{week}.json')
    J = json.load(open(page, encoding='utf-8'))
    st = {x['away']: x for x in games} | {x['home']: x for x in games}
    no_line = sorted(f"{p['name']} ({p['team']})" for p in J['preview']['players'].values()
                     if p.get('line', 0) > 3 and (st.get(p.get('team')) or {}).get('state') == 'final'
                     and norm_name(p['name']) not in P)
    info = dict(week=week, games=games, n_req=n_req, secs=time.time() - t0, renamed=renamed, clash=clash, no_line=no_line,
                page=page, preview=True)
    return J, info


def summary_preview(J, info):
    """the one-screen summary of a Week 17 pass without bbmdb"""
    G = J['live']['games']
    lines = [f"Week 17 live, {J['live']['source']} {J['live_updated'].replace('T', ' ').replace('Z', ' UTC')}: "
             f"{J['live']['final']} final, {J['live']['in_progress']} in progress, {J['live']['to_play']} to play "
             f"({info['secs']:.0f} s, {info['n_req']} ESPN requests)"]
    started = [x for x in G if x['state'] != 'pre']
    bits = [f"{x['away']} {x['a_score']}-{x['h_score']} {x['home']} " + ('F' if x['state'] == 'final' else f"Q{x['quarter']} {x['clock']}")
            for x in started]
    for i in range(0, len(bits), 4):
        lines.append('  ' + ' | '.join(bits[i:i + 4]))
    nxt = next((x for x in G if x['state'] == 'pre'), None)
    if nxt and nxt.get('kickoff'):
        et = pd.Timestamp(nxt['kickoff']).tz_convert('America/New_York')
        lines.append(f"  next: {nxt['game']}, {et:%a %b %d %I:%M %p} ET")
    P = J['preview']
    S = P.get('sweat') or {}
    pre = S.get('pre') or {}
    if S:
        lines.append(f"Expected from the finals: ${S['total']['ev']:,.0f}" + (f" (before kickoff ${pre['total']['ev']:,.0f})" if pre else '')
                     + f"; chance one wins {100 * S['total']['p_any_first']:.2f}%")
        lines.append(f"{'team':6}{'final':26}{'pts now':>8}{'left':>6}{'worth':>8}{'before':>8}{'first':>8}{'before':>8}")
        for t in P['teams']:
            x, b = S['teams'].get(t['code'], {}), (pre.get('teams') or {}).get(t['code'], {})
            lines.append(f"{t['code']:6}{t['contest'][:25]:26}{(t.get('now') or 0):8.1f}{t.get('left', 0):6d}"
                         f"{x.get('ev', 0):8.0f}{b.get('ev', 0):8.0f}{100 * x.get('p_first', 0):7.2f}%{100 * b.get('p_first', 0):7.2f}%")
        lines.append('Biggest swings (dollars per +1 SD of what is left):')
        for p in S['players'][:8]:
            where = {'in': 'playing', 'final': 'final'}.get(p.get('state'), 'to play')
            lines.append(f"  {p['name']} ({p['team']}, {where}, {p.get('now') or 0:.1f} so far): {p['eff']:+.0f}")
    if info['renamed']:
        lines.append('Matched by team and last name: ' + '; '.join(info['renamed'][:6]))
    if info['no_line']:
        lines.append('Projected to play, game final, no ESPN line (inactive, or a name to check): ' + ', '.join(info['no_line'][:10]))
    lines.append(f"wrote {info['page']}")
    print('\n'.join(lines))


def last_game(args, sweat, live, J, res):
    """build/final_sweat.py's section: a count-only run of sweat.py with more simulations, every run kept"""
    saved = sweat.N_SIM, sweat.EFFECTS, sweat.KEEP
    tmp = os.path.join(args.out or CACHE, f'sweat_w{sweat.WEEK}_last_game.json')
    try:
        sweat.N_SIM, sweat.EFFECTS, sweat.KEEP = final_sweat.FS_N, False, {}
        sweat.main(live=live, out=tmp)
        keep = sweat.KEEP
    finally:
        sweat.N_SIM, sweat.EFFECTS, sweat.KEEP = saved
    return final_sweat.build(J, res, keep, final_sweat.FS_N)


def run_pass(args, sweat, late_weeks):
    import contextlib
    import io
    t0 = time.time()
    week = sweat.WEEK
    from common import load_weekly_2026
    w = load_weekly_2026()
    known = w.sort_values('week').groupby('key').team.last().to_dict()
    log = io.StringIO()
    if args.rehearse:
        games = rehearsal_games(week, *[int(x) for x in args.scenario.split(',')])
        rows, n_req = rehearsal_rows(games, args.rehearse, log=lambda s: print(s, file=log))
        n_req += 1
    else:
        games = scoreboard(week)
        have = set(w.team[w.week == week])      # nflverse has these games' stats: it stays the source for them
        boxes, n_req = box_scores(games, week, skip_games={g['game'] for g in games if g['home'] in have},
                                  log=lambda s: print(s, file=log))
        n_req += 1
        for g in games:     # started, but no box score read yet and none kept: simulated as not started (not as 0 points)
            if g['state'] != 'pre' and g['game'] not in boxes and g['home'] not in have:
                g.update(state='pre', left=1.0, detail=f"{g['detail']} (no box score yet: simulated as not started)")
        rows = pd.concat(boxes.values(), ignore_index=True) if boxes else pd.DataFrame(columns=['name', 'key', 'team', 'dk', 'ud'])
    rows = rows.copy()
    rows['key'], renamed = resolve(rows, known) if len(rows) else ([], [])
    yds = {}
    pts, clash = points_by_key(rows, known, yds) if len(rows) else ({}, [])
    fpath = frozen_path(args.out, week)
    frozen = load_frozen(fpath, sweat.PRE)
    live = dict(updated=pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%dT%H:%M:%SZ'), source='ESPN' + (' (rehearsal)' if args.rehearse else ''),
                games=games, pts=pts, frozen=frozen, yds=yds)
    sweat_out = os.path.join(args.out, f'sweat_w{week}.json') if args.out else None
    page_out = os.path.join(args.out, f'week{week}.json') if args.out else None
    with contextlib.redirect_stdout(log):
        res = sweat.main(live=live, out=sweat_out)
        J = late_weeks.build(week, S=res, out=page_out)
        if J is not None and final_sweat.applies(J):     # only the week's last game(s) left: the final sweat section
            try:
                J['final_sweat'] = last_game(args, sweat, live, J, res)
                late_weeks.write(J, page_out or os.path.join(DOCS, 'data', f'week{week}.json'))
            except Exception as e:      # the section is extra: the pass goes on without it
                print(f'final sweat failed: {e.__class__.__name__}: {e}')
    os.makedirs(os.path.dirname(fpath), exist_ok=True)
    held = {k: v for k, v in frozen.items() if k not in res['frozen']}
    json.dump(dict(held, **res['frozen']), open(fpath, 'w', encoding='utf-8'))
    with open(os.path.join(args.out or CACHE, f'w{week}_last_pass.log'), 'w', encoding='utf-8') as f:
        f.write(log.getvalue())
    # rostered players expected to play, in a final game, with no line: inactive, or a name ESPN spells differently
    st = {x['away']: x for x in games} | {x['home']: x for x in games}
    team = (res.get('live') or {}).get('team', {})
    no_line = sorted(f"{k} ({team[k]})" for k, f in frozen.items()
                     if f.get('m_dk', 0) > 3 and k in team and (st.get(team[k]) or {}).get('state') == 'final' and k not in pts
                     and team[k] not in set(w.team[w.week == week]))
    info = dict(week=week, games=games, n_req=n_req, secs=time.time() - t0, renamed=renamed, clash=clash, no_line=no_line,
                page=page_out or os.path.join(DOCS, 'data', f'week{week}.json'))
    return J, info


# ---------------------------------------------------------------- the one-screen summary
def pct(v):
    return '  -  ' if v is None else f'{100 * v:4.0f}%'


def summary(J, info):
    G = J['live']['games']
    lines = [f"Week {info['week']} live, {J['live']['source']} {J['live_updated'].replace('T', ' ').replace('Z', ' UTC')}: "
             f"{J['live']['final']} final, {J['live']['in_progress']} in progress, {J['live']['to_play']} to play "
             f"({info['secs']:.0f} s, {info['n_req']} ESPN requests)"]
    started = [x for x in G if x['state'] != 'pre']
    if started:
        bits = [f"{x['away']} {x['a_score']}-{x['h_score']} {x['home']} "
                + ('F' if x['state'] == 'final' else 'Half' if 'Halftime' in (x['detail'] or '') else f"Q{x['quarter']} {x['clock']}")
                for x in started]
        for i in range(0, len(bits), 4):
            lines.append('  ' + ' | '.join(bits[i:i + 4]))
    nxt = next((x for x in G if x['state'] == 'pre'), None)
    if nxt and nxt.get('kickoff'):
        et = pd.Timestamp(nxt['kickoff']).tz_convert('America/New_York')
        lines.append(f"  next: {nxt['game']}, {et:%a %b %d %I:%M %p} ET")
    U, K = J.get('ud'), J.get('dk')
    head = []
    if U:
        head.append(f"Underdog expected to reach week {info['week'] + 1}: {U['head']['sim']} (before kickoff {U['head']['pre']})")
    if K:
        head.append(f"DraftKings expected group wins: {K['head']['exp']} (before kickoff {K['head']['pre']})")
    lines.append(' | '.join(head))
    rows = []
    for t in (U or {}).get('teams', []):
        rows.append(('UD', t['code'], t['t'], t['pts'], f"{t['rank']} of {t['size']}" if started else '', t.get('p_sim'), t.get('p_pre')))
    for t in (K or {}).get('teams', []):
        cards = t.get('group') or []
        place = (f"{1 + sum((c['now'] or 0) > (t.get('now') or 0) for c in cards if not c['me'])} of {len(cards)}" if cards and started else '')
        rows.append(('DK', t['code'], t['contest'], t.get('now'), place, t.get('p_win'), t.get('p_pre')))
    rows.sort(key=lambda x: -abs((x[5] or 0) - (x[6] or 0)))
    lines.append(f"{'':3}{'team':9}{'contest':34}{'pts now':>8}{'place':>9}{'chance':>8}{'before':>8}{'change':>8}")
    for s, code, c, p, pl, now, pre in rows:
        ch = '' if now is None or pre is None else f'{100 * (now - pre):+7.0f}'
        lines.append(f"{s:3}{code:9}{c[:33]:34}{(p or 0):8.1f}{pl:>9}{pct(now):>8}{pct(pre):>8}{ch:>8}")
    pl = J.get('players') or []
    if pl:
        lines.append('Biggest swings left (per +1 SD of what is left; Underdog advances + DraftKings group wins):')
        for p in pl[:8]:
            where = {'in': 'playing', 'final': 'final'}.get(p.get('state'), 'to play')
            so_far = f", {p.get('now_dk', 0):.1f} DK pts so far" if p.get('state') == 'in' else ''
            lines.append(f"  {p['name']} ({p['team']}, {where}{so_far}): {p['total']:+.3f}")
    if info['renamed']:
        lines.append('Matched by team and last name: ' + '; '.join(info['renamed'][:6]))
    if info['clash']:
        lines.append('Two ESPN players share a name (kept the one on his nflverse team): ' + ', '.join(info['clash'][:6]))
    if info['no_line']:
        lines.append('Projected to play, game final, no ESPN line (inactive, or a name to check): ' + ', '.join(info['no_line'][:10]))
    lines.append(f"wrote {info['page']}")
    print('\n'.join(lines))


# ---------------------------------------------------------------- publishing
def strip_times(J):
    J = json.loads(json.dumps(J, default=str))
    for k in ('built', 'live_updated', 'sweat_built'):
        J.pop(k, None)
    if isinstance(J.get('live'), dict):
        J['live'].pop('updated', None)
    P = J.get('preview') or {}          # week 17 on our own projection: its sweat's build times
    for x in (P.get('sweat'), (P.get('sweat') or {}).get('pre')):
        if isinstance(x, dict):
            x.pop('built', None)
    return J


def git(*a, check=False):
    return subprocess.run(['git', '-C', ROOT, *a], capture_output=True, text=True, encoding='utf-8', errors='replace', check=check)


def publish(J, info, dry):
    """commit and push docs/data/week{N}.json when it changed (timestamps aside), with its snapshot added to
    docs/data/week{N}_history.json (build/live_history.py)"""
    rel = f'docs/data/week{info["week"]}.json'
    head = git('show', f'HEAD:{rel}')
    old = json.loads(head.stdout) if head.returncode == 0 else None
    if old is not None and strip_times(old) == strip_times(J):
        print(f'{rel}: nothing new since the last commit')
        return
    L = J['live']
    msg = (f"Week {info['week']} live: {L['final']} of {len(L['games'])} games final, {L['in_progress']} in progress "
           f"(ESPN {J['live_updated'][11:16]} UTC)")
    steps = [['node', 'tests/smoke.js', 'docs'], ['git', 'commit', '-m', msg, '--', rel, rel.replace('.json', '_history.json')], ['git', 'push']]
    if dry:
        print('would run: ' + ' ; '.join(' '.join(f'"{x}"' if ' ' in x else x for x in s) for s in steps))
        return
    branch = git('rev-parse', '--abbrev-ref', 'HEAD').stdout.strip()
    if branch != 'master':
        print(f'not pushing: this checkout is on {branch}, not master')
        return
    smoke = subprocess.run(steps[0], cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if smoke.returncode:
        print('not pushing: the page smoke test failed\n' + (smoke.stdout + smoke.stderr)[-1500:])
        return
    import live_history                 # the week's chances and expected winnings over time, committed with the page
    hist = live_history.record(info['week'], J)
    files = [rel] + ([os.path.relpath(hist, ROOT).replace(os.sep, '/')] if hist else [])
    git('add', '--', *files)            # a week's first history file is new: commit -- <path> takes only tracked files
    c = git('commit', '-m', msg, '--', *files)
    if c.returncode:
        print('commit failed: ' + (c.stdout + c.stderr)[-500:])
        return
    p = git('push')
    if p.returncode:        # someone pushed first: replay this commit on top and try once more
        r = git('pull', '--rebase')
        if r.returncode:
            git('rebase', '--abort')
            print('push refused and the rebase failed: pushed nothing (the commit is local)\n' + (r.stdout + r.stderr)[-500:])
            return
        p = git('push')
    print(('pushed: ' + msg) if p.returncode == 0 else 'push failed: ' + (p.stdout + p.stderr)[-500:])


# ---------------------------------------------------------------- main
def keep_awake(on):
    """Windows: while a game is on, keep the laptop and its screen from going to sleep on idle (on battery it sleeps
    after 3 minutes, which stops the updater and its network); let it sleep again between games. Closing the lid or
    pressing the power button still puts it to sleep. The request ends with the process."""
    if os.name != 'nt':
        return
    try:
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED, ES_DISPLAY_REQUIRED = 0x80000000, 0x00000001, 0x00000002
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ((ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED) if on else 0))
    except Exception:
        pass


def nap_until(t_end):
    """Sleep until t_end (UTC) by the clock, in short naps: time.sleep does not count time the laptop spent asleep, so
    one long sleep could run a pass long after it was due once the laptop wakes."""
    while True:
        left = (t_end - pd.Timestamp.now(tz='UTC')).total_seconds()
        if left <= 0:
            return
        time.sleep(min(left, 30))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--every', type=float, help='minutes between passes; stops after the week\'s last game is final')
    ap.add_argument('--push', action='store_true', help='commit and push docs/data/week{N}.json after a pass that changed it')
    ap.add_argument('--dry-run', action='store_true', help='write to --out (default data/live/dry) and print what --push would commit')
    ap.add_argument('--out', help='folder for the sweat result and week{N}.json instead of data/processed and docs/data')
    ap.add_argument('--rehearse', type=int, nargs='?', const=15, metavar='WEEK',
                    help='a dry run on that week\'s (default 15) box scores: the first 4 games final, the 5th at halftime')
    ap.add_argument('--scenario', default='4,1', metavar='FINAL,HALF',
                    help='with --rehearse: how many games are final and how many at halftime (in kickoff order)')
    ap.add_argument('--week', type=int, help='the week (default: the round bbmdb serves)')
    ap.add_argument('--no-fetch', action='store_true', help='don\'t git fetch the props feed')
    ap.add_argument('--let-sleep', action='store_true', help='with --every: don\'t keep the laptop awake while a game is on')
    args = ap.parse_args()
    sys.stdout.reconfigure(errors='replace')
    if args.rehearse:
        args.dry_run = True
    if args.dry_run and not args.out:
        args.out = os.path.join(CACHE, 'dry')
    if args.out:
        os.makedirs(args.out, exist_ok=True)
    prev = preview_mode(args)
    if prev:
        print('Week 17 on our own projection (week17_preview.py: no bbmdb finals)')
        sweat = late_weeks = None
    else:
        # sweat.py reads its week and --no-fetch from the command line when imported
        sys.argv = [sys.argv[0]] + ([f'--week={args.week}'] if args.week else []) + (['--no-fetch'] if args.no_fetch else [])
        import sweat
        import late_weeks
    awake = args.every and not args.let_sleep and not args.rehearse
    on_last = True                  # a pass that fails keeps the laptop awake only if a game was on at the last good one
    while True:
        if awake:
            keep_awake(True)        # a pass and its publish take a few minutes: don't let the laptop sleep in the middle
        try:
            if prev:
                J, info = run_preview_pass(args)
                summary_preview(J, info)
            else:
                J, info = run_pass(args, sweat, late_weeks)
                summary(J, info)
            if args.push or args.dry_run:
                publish(J, info, dry=args.dry_run or not args.push)
        except Exception as e:      # a failed pass (network, ESPN) is reported and tried again next time
            if not args.every:
                raise
            print(f'pass failed: {e.__class__.__name__}: {e}')
            J, info = None, None
        if not args.every or args.rehearse:
            return
        G = (J or {}).get('live', {}).get('games') or []
        if G and all(x['state'] == 'final' for x in G) and info['n_req'] <= 1:
            print('every game is final and its box score settled: done')
            return
        wait = args.every * 60
        now = pd.Timestamp.now(tz='UTC')
        nxt = min((pd.Timestamp(x['kickoff']) for x in G if x['state'] == 'pre' and x.get('kickoff')), default=None)
        playing = any(x['state'] == 'in' for x in G) if G else on_last
        on_last = playing
        if G and not playing and nxt is not None:           # nothing on: sleep until just before the next kickoff
            wait = max(wait, min((nxt - now).total_seconds() - 120, 3600))
        # also stay awake when the next kickoff is under an hour away or already past (ESPN can say "pre" a few
        # minutes after the scheduled kickoff): a laptop asleep on battery would miss the start of the game
        on = playing or (nxt is not None and (nxt - now).total_seconds() < 3600)
        if awake:
            keep_awake(on)
        t_next = pd.Timestamp.now(tz='UTC') + pd.Timedelta(seconds=wait)
        why = ' while the game is on' if playing else ' until the next kickoff'
        print(f"next pass {t_next:%H:%M} UTC" + (f' (keeping the laptop awake{why})' if awake and on else '') + '\n')
        nap_until(t_next)


if __name__ == '__main__':
    main()
