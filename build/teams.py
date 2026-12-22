"""The real DraftKings / Underdog ids of every team that advanced, next to the site's own team codes.

Private: writes data/advancing_teams_ids.csv (data/ is gitignored, never published). The site itself
shows only its own codes (P012-03, U045), so a row here links a team page to the team in the
DraftKings or Underdog app. Rows are kept from earlier runs too (a team stays listed once it has
advanced, even after the books move on), keyed by site, code and id.

Columns: site, code (the site's team code), contest, entry_fee, drafted, seat, pts_1_14, margin,
round1 (advanced in round 1), week15 (Underdog: holding an advancing spot when bbmdb was read),
and the ids: DraftKings lineup_id, contest_entry_key, round1_contest_key, draft_group_id;
Underdog draft_entry_id, draft_id, tournament_id.
"""
import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from common import DOCS, PROC, ROOT  # noqa: E402
from load_dk import newest_dk_export  # noqa: E402
from dk_w15 import round1_source  # noqa: E402

OUT = os.path.join(ROOT, 'data', 'advancing_teams_ids.csv')


def main():
    site = json.load(open(os.path.join(DOCS, 'data', 'site.json'), encoding='utf-8'))
    rows = []

    # ------------------------------------------------ DraftKings: your advanced teams
    path, book = round1_source() or newest_dk_export()
    lineups = {str(l['ContestKey']): l for l in book['dk_lineups']}
    # one of your lineups per round-1 contest (true for all 483): otherwise a contest key can't name the team
    assert len(lineups) == len(book['dk_lineups']), 'two of your lineups share a contest; match by lineup instead'
    pods = pd.read_parquet(os.path.join(PROC, 'dk_pods.parquet')).set_index('pod_id')
    for t in site['my_teams']:
        if not t['adv']:
            continue
        ck = str(pods.contest_key[t['pod']])
        lu = lineups.get(ck)
        assert lu is not None, f"no lineup for {t['team']}'s contest"
        rows.append(dict(site='DraftKings', code=t['team'], contest=t['contest'], entry_fee=t['fee'], drafted=t['date'],
                         seat=t['seat'], pts_1_14=t['tot'], margin=t['margin'], round1='advanced', week15='',
                         lineup_id=lu.get('LineupId'), contest_entry_key=lu.get('ContestEntryKey'), round1_contest_key=ck,
                         draft_group_id=lu.get('ContestDraftGroupId'), draft_entry_id='', draft_id='', tournament_id=''))

    # ------------------------------------------------ Underdog: your advanced teams (real pods; bbmdb where no cut)
    up = pd.read_parquet(os.path.join(PROC, 'ud_pods.parquet')).set_index('pod_id')
    tour = {}
    for p in sorted(os.listdir(os.path.join(ROOT, 'data', 'raw'))):
        if p.startswith('milly_portfolio') and p.endswith('.json'):
            d = json.load(open(os.path.join(ROOT, 'data', 'raw', p), encoding='utf-8'))
            for dr in d.get('drafts', []):
                tour[dr['draft_id']] = (dr.get('ud') or {}).get('tournament_id')
    R = site['ud'].get('real') or {}
    for p in site['ud']['pods']:
        if not p['adv']:
            continue
        x = up.loc[p['id']]
        alive = R['teams'][p['alive']] if isinstance(p.get('alive'), int) and R else None
        rows.append(dict(site='Underdog', code=p['id'], contest=p['contest'], entry_fee=x.entry_fee, drafted=p['date'],
                         seat=p['seat'], pts_1_14=p['tot'], margin=p['margin'],
                         round1='advanced' + (' (bbmdb)' if p.get('src') == 'bbmdb' else ''),
                         week15=('' if alive is None else ('advancing now' if alive['now'] else 'not advancing now')),
                         lineup_id='', contest_entry_key='', round1_contest_key='', draft_group_id='',
                         draft_entry_id=x.entry, draft_id=x.draft_id, tournament_id=tour.get(x.draft_id)))

    new = pd.DataFrame(rows)
    if os.path.exists(OUT):        # keep teams listed by earlier runs; this run's values win
        old = pd.read_csv(OUT, dtype=str)
        key = lambda df: df.site + '|' + df.code.astype(str) + '|' + df.lineup_id.fillna('').astype(str) + df.draft_entry_id.fillna('').astype(str)  # noqa: E731
        new = pd.concat([new.astype(str).replace({'None': '', 'nan': ''}), old[~key(old).isin(key(new.astype(str).replace({'None': '', 'nan': ''})))]])
    new.to_csv(OUT, index=False)
    print(f"{(new.site == 'DraftKings').sum()} DraftKings and {(new.site == 'Underdog').sum()} Underdog advancing teams -> {OUT}")


if __name__ == '__main__':
    main()
