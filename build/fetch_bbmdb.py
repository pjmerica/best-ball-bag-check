"""Underdog data from bbmdb.com (a public Plotly Dash app with no API). CLOSED since 2026-12-30: see CLOSED below.

Two parts, both written under data/external/ (gitignored: they hold other users' names):

1. bbmdb_players.json: field-wide player tables per tournament (no username), as bbmdb served them in week 15.
   ud.py takes each tournament's advancing spots from them and analyze.py the field tables, so a later round
   never overwrites it: week 16 on goes to bbmdb_players_s{stage}.json. (The week-15 file was rebuilt on
   2026-12-23 from the outputs built with it, after the first week-16 fetch had overwritten it.)
2. bbmdb_portfolio.json: the owner's own portfolio. The owner approved using
   their username here on 2026-12-21. It holds:
   - the per-tournament summary;
   - every team still alive in the current round, with bbmdb's advance chance;
   - the owner's exposures against their current-round opponents;
   - every current-round pod as bbmdb sends it (parse_pod reads each team's
     points, expected points, advance chance and roster).

Run with --resume to reuse pods fetched in the last 6 hours (after an interruption),
or --players-only to refresh just the field tables.

It calls the same callbacks the site's own pages call, with an honest
User-Agent and 2 s between requests. bbmdb covers Underdog only and serves each
tournament's current round ("stage").
"""
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT  # noqa: E402

BASE = 'https://bbmdb.com/_dash-update-component'
UA = 'bestball-portfolio-analysis/1.0 (personal research; low volume)'
USERNAME = os.environ.get('BBMDB_USERNAME', 'pjmerica')
PAUSE = 2.0
TOURNAMENTS = ['Best Ball Mania VII', 'The Little Dalmatian 2', 'The Little Dalmatian 4',
               'The Little Dalmatian 3', 'The Little Dalmatian', 'The Mini Schnauzer']
EXT = os.path.join(ROOT, 'data', 'external')
OUT_PLAYERS = os.path.join(EXT, 'bbmdb_players.json')
OUT_PORTFOLIO = os.path.join(EXT, 'bbmdb_portfolio.json')


def post(body, timeout=180, tries=3):
    data = json.dumps(body).encode()
    for k in range(tries):
        req = urllib.request.Request(BASE, data=data, headers={'Content-Type': 'application/json', 'User-Agent': UA})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                txt = r.read().decode('utf-8')
            time.sleep(PAUSE)
            return json.loads(txt)['response'] if txt else {}
        except (urllib.error.URLError, TimeoutError) as e:
            if k == tries - 1:
                raise
            print('  retry after', e)
            time.sleep(10 * (k + 1))


def outs(*pairs):
    return [{'id': i, 'property': p} for i, p in pairs]


def joined(o):
    return '..' + '...'.join(f"{x['id']}.{x['property']}" for x in o) + '..'


# ------------------------------------------------------------------ field tables (no username)
def fetch_players(tournament):
    body = {
        'output': 'nfl-players-store.data',
        'outputs': {'id': 'nfl-players-store', 'property': 'data'},
        'inputs': [{'id': 'nfl-players-search', 'property': 'n_clicks', 'value': 1}],
        'changedPropIds': ['nfl-players-search.n_clicks'],
        'state': [{'id': 'nfl-players-contests', 'property': 'value', 'value': [tournament]},
                  {'id': 'nfl-players-include', 'property': 'value', 'value': []},
                  {'id': 'nfl-players-exclude', 'property': 'value', 'value': []},
                  {'id': 'nfl-players-username', 'property': 'value', 'value': None}],
    }
    return post(body, timeout=90)['nfl-players-store']['data']


# ------------------------------------------------------------------ the owner's portfolio
def contests_for_user():
    o = outs(('pf-contest-filter', 'options'), ('pf-contest-filter', 'value'), ('pf-contest-toggle', 'disabled'))
    r = post({'output': joined(o), 'outputs': o,
              'inputs': [{'id': 'user_input-portfolio', 'property': 'value', 'value': USERNAME}],
              'changedPropIds': ['user_input-portfolio.value'], 'state': []})
    return r['pf-contest-filter']['options'], r['pf-contest-filter']['value']


def portfolio_summary(opts, val):
    ids = ['portfolio-status', 'portfolio-summary-username', 'total_teams_count-portfolio', 'total_entry_fees-portfolio',
           'advancing_teams_count-portfolio', 'advancing_teams_pct-portfolio', 'expected_teams_count-portfolio',
           'expected_teams_pct-portfolio', 'baseline_teams_count-portfolio', 'baseline_teams_pct-portfolio',
           'portfolio-target-comparison']
    o = outs(*[(i, 'children') for i in ids], ('pf-contest-data', 'data'), ('portfolio-weekly-data', 'data'),
             ('portfolio-filters', 'data'))
    st = [('user_input-portfolio', 'value', USERNAME), ('pf-contest-filter', 'value', val), ('pf-contest-filter', 'options', opts),
          ('player_dropdown-portfolio', 'value', []), ('excluded_player_dropdown-portfolio', 'value', []),
          ('pf-opponent-players', 'value', []), ('pf-safe-players', 'value', [])]
    r = post({'output': joined(o), 'outputs': o,
              'inputs': [{'id': 'refresh_portfolio_btn', 'property': 'n_clicks', 'value': 1}],
              'changedPropIds': ['refresh_portfolio_btn.n_clicks'],
              'state': [{'id': i, 'property': p, 'value': v} for i, p, v in st]})
    head = {i: r[i]['children'] for i in ids[2:10]}
    return head, r['pf-contest-data']['data'], r['portfolio-filters']['data']


def text(n):
    if n is None:
        return ''
    if isinstance(n, (str, int, float)):
        return str(n)
    if isinstance(n, list):
        return ' '.join(t for t in (text(x) for x in n) if t)
    if isinstance(n, dict):
        return text(n.get('props', {}).get('children'))
    return ''


def find_all(n, pred, acc=None):
    acc = [] if acc is None else acc
    if isinstance(n, list):
        for x in n:
            find_all(x, pred, acc)
    elif isinstance(n, dict):
        if pred(n):
            acc.append(n)
        else:
            find_all(n.get('props', {}).get('children'), pred, acc)
    return acc


def cls(n):
    return (n.get('props', {}).get('className') or '') if isinstance(n, dict) else ''


def portfolio_teams(filters):
    o = outs(('portfolio-teams-display', 'children'), ('portfolio-teams-state', 'data'),
             ('portfolio-teams-page-first', 'disabled'), ('portfolio-teams-page-prev', 'disabled'),
             ('portfolio-teams-page-next', 'disabled'), ('portfolio-teams-page-last', 'disabled'),
             ('portfolio-teams-page-status', 'children'))
    teams, state, page = [], None, 0
    while True:
        inputs = [{'id': 'portfolio-filters', 'property': 'data', 'value': filters},
                  {'id': 'portfolio-view-mode', 'property': 'value', 'value': 'teams'},
                  {'id': 'portfolio-teams-page-first', 'property': 'n_clicks', 'value': None},
                  {'id': 'portfolio-teams-page-prev', 'property': 'n_clicks', 'value': None},
                  {'id': 'portfolio-teams-page-next', 'property': 'n_clicks', 'value': page or None},
                  {'id': 'portfolio-teams-page-last', 'property': 'n_clicks', 'value': None},
                  []]
        r = post({'output': joined(o), 'outputs': o, 'inputs': inputs,
                  'changedPropIds': ['portfolio-teams-page-next.n_clicks' if page else 'portfolio-view-mode.value'],
                  'state': [{'id': 'portfolio-teams-state', 'property': 'data', 'value': state}]})
        state = r['portfolio-teams-state']['data']
        for tr in find_all(r['portfolio-teams-display']['children'], lambda n: n.get('type') == 'Tr'):
            tds = tr['props']['children']
            btn = find_all(tds, lambda n: isinstance(n.get('props', {}).get('id'), dict)
                           and n['props']['id'].get('type') == 'leaderboard-row')
            if not btn:
                continue  # header row
            cells = [td.get('props', {}) for td in tds]
            score = cells[2].get('title') or text(cells[2].get('children')).split()[0]
            teams.append({'entry_id': btn[0]['props']['id']['index'], 'tournament': text(cells[0].get('children')),
                          'drafted': text(cells[1].get('children')), 'pts': float(score),
                          'adv': text(cells[3].get('children')), 'exp_pts': text(cells[4].get('children')),
                          'ev': text(cells[5].get('children')), 'behind': cells[6].get('title') or text(cells[6].get('children')),
                          'advancing_now': 'leaderboard-advancing-row' in cls(tr)})
        st = r['portfolio-teams-page-status']['children']
        print('  teams', st)
        if r['portfolio-teams-page-next']['disabled'] or page > 50:
            break
        page += 1
    return teams


def has_cls(n, c):
    return c in cls(n).split()


def pod_raw(entry_id):
    """The pod view's component tree, as bbmdb sends it (kept raw; parse_pod reads it)."""
    o = outs(('leaderboard-pod-view', 'is_open'), ('leaderboard-pod-view-content', 'children'))
    r = post({'output': joined(o), 'outputs': o,
              'inputs': [{'id': 'leaderboard-pod-view-open', 'property': 'n_clicks', 'value': 1}],
              'changedPropIds': ['leaderboard-pod-view-open.n_clicks'],
              'state': [{'id': 'tournament_entry_id', 'property': 'data', 'value': entry_id}]})
    return r['leaderboard-pod-view-content']['children']


def parse_pod(raw):
    """One card per team in the pod: user, points now, expected points, advance chance, roster rows."""
    out = []
    for c in find_all(raw, lambda n: has_cls(n, 'nfl-pod-roster-card')):
        def one(k, c=c):
            return text(find_all(c, lambda n: has_cls(n, k)))
        rows = []
        for row in find_all(c, lambda n: has_cls(n, 'nfl-pod-roster-row')):
            st = find_all(row, lambda n: has_cls(n, 'account-roster-status'))
            rows.append({'name': text(find_all(row, lambda n: has_cls(n, 'nfl-pod-roster-name'))),
                         'pts': text(find_all(row, lambda n: has_cls(n, 'nfl-pod-roster-points'))),
                         'used': has_cls(row, 'nfl-pod-roster-used'), 'out': has_cls(row, 'account-roster-player-out'),
                         'status': text(st), 'status_class': cls(st[0]) if st else '',
                         'color': (row['props'].get('style') or {}).get('borderLeftColor')})
        out.append({'user': one('nfl-pod-roster-user'), 'selected': has_cls(c, 'nfl-pod-roster-selected'),
                    'pts': one('nfl-pod-roster-points-now'), 'exp_pts': one('nfl-pod-roster-points-exp'),
                    'adv': one('nfl-pod-roster-adv'), 'rows': rows})
    return out


def exposures(contests):
    r = post({'output': 'nfl-exposures-store.data', 'outputs': {'id': 'nfl-exposures-store', 'property': 'data'},
              'inputs': [{'id': 'nfl-exposures-search', 'property': 'n_clicks', 'value': 1}],
              'changedPropIds': ['nfl-exposures-search.n_clicks'],
              'state': [{'id': 'nfl-exposures-contests', 'property': 'value', 'value': contests},
                        {'id': 'nfl-exposures-username', 'property': 'value', 'value': USERNAME}]})
    return r['nfl-exposures-store']['data']


CLOSED = ('bbmdb.com is gone: since 2026-12-30 it forwards every request to udtracker.app (UD Tracker), whose robots.txt '
          'disallows ClaudeBot from the whole site and every agent from /best-ball/mine and /api/, behind a cookie check '
          'that turns scripts away. Nothing is fetched; the last reads stay in data/external/ (bbmdb_*.json and archive/).')


def main():
    print(CLOSED)           # no request goes out: one to bbmdb.com would be redirected to udtracker.app
    return
    os.makedirs(EXT, exist_ok=True)  # noqa: the fetch as it was, kept for the record
    now = lambda: time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())  # noqa: E731

    opts, val = contests_for_user()
    out = {'fetched_at': now(), 'source': 'https://bbmdb.com/players', 'tournaments': {}}
    # every tournament the owner is in: the field tables also tell how many teams per pod advanced
    for t in list(dict.fromkeys(TOURNAMENTS + [o['value'] for o in opts])):
        try:
            d = fetch_players(t)
            rows = d.get('rows', [])
            out['tournaments'][t] = {'stage': d.get('stage'), 'mode': d.get('mode'), 'rows': rows,
                                     'sum_rostered': sum(r.get('rostered_teams') or 0 for r in rows)}
            print(t, 'stage', d.get('stage'), len(rows), 'players')
        except Exception as e:  # keep going; record the failure
            out['tournaments'][t] = {'error': str(e)}
            print(t, 'FAILED', e)
    stages = {str(v.get('stage')) for v in out['tournaments'].values() if 'stage' in v}
    stage = max((int(x) for x in stages if x.isdigit()), default=15)
    dest = OUT_PLAYERS if stage == 15 else OUT_PLAYERS.replace('.json', f'_s{stage}.json')
    json.dump(out, open(dest, 'w', encoding='utf-8'))
    arch = os.path.join(EXT, 'archive')
    os.makedirs(arch, exist_ok=True)
    shutil.copy2(dest, os.path.join(arch, f"bbmdb_players_stage{stage}_{out['fetched_at'][:16].replace(':', '')}.json"))
    print(f'field tables (stage {stage}) -> {os.path.basename(dest)}')

    if '--players-only' in sys.argv:
        return
    pf = {'fetched_at': now(), 'source': 'https://bbmdb.com/portfolio', 'username': USERNAME}
    pf['contests'] = [o['value'] for o in opts]
    print(f'{USERNAME}: {len(opts)} tournaments')
    pf['summary'], pf['by_tournament'], filters = portfolio_summary(opts, val)
    pf['stage'] = filters.get('stage')
    print('  summary', pf['summary'], 'stage', pf['stage'])
    pf['teams'] = portfolio_teams(filters)
    pf['exposures'] = exposures(pf['contests'])
    old = {}
    if os.path.exists(OUT_PORTFOLIO):  # earlier pods: reused on --resume, kept if a fetch fails
        try:
            old = {p['entry_id']: p for p in json.load(open(OUT_PORTFOLIO, encoding='utf-8')).get('pods', []) if 'raw' in p}
        except (ValueError, KeyError):
            old = {}
    resume = '--resume' in sys.argv
    fresh_after = time.time() - 6 * 3600
    pf['pods'] = []
    for i, t in enumerate(pf['teams']):
        prev = old.get(t['entry_id'])
        if resume and prev and time.mktime(time.strptime(prev['fetched_at'], '%Y-%m-%dT%H:%M:%SZ')) - time.timezone > fresh_after:
            pf['pods'].append(prev)
            continue
        try:
            pf['pods'].append({'entry_id': t['entry_id'], 'fetched_at': now(), 'raw': pod_raw(t['entry_id'])})
        except Exception as e:  # noqa: BLE001
            print('  pod FAILED', t['tournament'], e)
            if prev:
                pf['pods'].append(prev)
        if (i + 1) % 10 == 0:
            print(f'  pods {i + 1}/{len(pf["teams"])}', flush=True)
            json.dump(pf, open(OUT_PORTFOLIO, 'w', encoding='utf-8'))  # progress, so --resume can pick up
    json.dump(pf, open(OUT_PORTFOLIO, 'w', encoding='utf-8'))
    # bbmdb serves only the current round: keep a copy per round so a later run can't lose it
    # (named to the minute: two runs in one round, before and after Monday night, both stay)
    arch = os.path.join(EXT, 'archive')
    os.makedirs(arch, exist_ok=True)
    stamp = pf['fetched_at'][:16].replace(':', '')
    shutil.copy2(OUT_PORTFOLIO, os.path.join(arch, f"bbmdb_portfolio_stage{pf.get('stage')}_{stamp}.json"))
    print(f'portfolio: {len(pf["teams"])} teams, {len(pf["pods"])} pods')


if __name__ == '__main__':
    main()
