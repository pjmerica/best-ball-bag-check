"""Field-wide Underdog player advance rates from bbmdb.com (public Dash app).

bbmdb has no API: this calls the same callback its Players page calls, once per
tournament, 2 s apart, with an honest User-Agent and no user information (the
username filter is left empty). Output: data/external/bbmdb_players.json.
bbmdb covers Underdog only and serves each tournament's CURRENT round (stage).
"""
import json
import os
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(__file__))
from common import ROOT  # noqa: E402

BASE = 'https://bbmdb.com/_dash-update-component'
UA = 'bestball-portfolio-analysis/1.0 (personal research; low volume)'
TOURNAMENTS = ['Best Ball Mania VII', 'The Little Dalmatian 2', 'The Little Dalmatian 4',
               'The Little Dalmatian 3', 'The Little Dalmatian', 'The Mini Schnauzer']
OUT = os.path.join(ROOT, 'data', 'external', 'bbmdb_players.json')


def fetch(tournament):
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
    req = urllib.request.Request(BASE, data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json', 'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read().decode('utf-8'))['response']['nfl-players-store']['data']


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    out = {'fetched_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'source': 'https://bbmdb.com/players',
           'tournaments': {}}
    for t in TOURNAMENTS:
        try:
            d = fetch(t)
            out['tournaments'][t] = {'stage': d.get('stage'), 'mode': d.get('mode'), 'rows': d.get('rows', [])}
            print(t, 'stage', d.get('stage'), len(d.get('rows', [])), 'players')
        except Exception as e:  # keep going; record the failure
            out['tournaments'][t] = {'error': str(e)}
            print(t, 'FAILED', e)
        time.sleep(2)
    json.dump(out, open(OUT, 'w', encoding='utf-8'))


if __name__ == '__main__':
    main()
