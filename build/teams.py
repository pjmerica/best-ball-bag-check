"""The real DraftKings / Underdog ids of every team that advanced, next to the site's own team codes.

Writes two files:
- data/advancing_teams_ids.csv, private (data/ is gitignored): every column below. Rows are kept from earlier
  runs too (a team stays listed once it has advanced, even after the books move on), keyed by site, code and id.
- docs/data/team_ids.json, PUBLIC: the ids alone of the teams advancing now, keyed by the site's team code, for
  the Teams tab. The owner asked for them on the site (2026-12-21). Nothing else in docs/ carries an id.

Columns: site, code (the site's team code), contest, entry_fee, drafted, seat, pts_1_14, margin,
round1 (advanced in round 1; DraftKings wildcards say so), week15 / week15_pts / week15_place / week15_prize (the final
week 15 result, data/week15_results.csv from week15.py), and the ids: DraftKings lineup_id, round2_entry_key and
round2_contest_key (week 15), round3_entry_key and round3_contest_key (week 16: the entry history's row, or your
own row in the group's standings export until the history has it), round4_entry_key and round4_contest_key (the
final), contest_entry_key and round1_contest_key (the week-9 contest the Milly Metrics book
points at: DraftKings starts a new contest every week), draft_group_id; Underdog draft_entry_id, draft_id, tournament_id.
"""
import json
import os
import re
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from common import DOCS, PROC, ROOT  # noqa: E402
from load_dk import newest_dk_export  # noqa: E402
from dk_w15 import round1_source  # noqa: E402

OUT = os.path.join(ROOT, 'data', 'advancing_teams_ids.csv')
W15 = os.path.join(ROOT, 'data', 'week15_results.csv')
PUBLIC = os.path.join(DOCS, 'data', 'team_ids.json')
# what the Teams tab shows, in order: (column, label)
ID_FIELDS = {'DraftKings': [('round4_entry_key', 'Final (week 17) entry ID'), ('round4_contest_key', 'Final contest key'),
                            ('round3_entry_key', 'Week 16 entry ID'), ('round3_contest_key', 'Week 16 contest key'),
                            ('round2_entry_key', 'Week 15 entry ID'), ('lineup_id', 'Lineup ID'),
                            ('round2_contest_key', 'Week 15 contest key'), ('contest_entry_key', 'Week 9 entry ID'),
                            ('round1_contest_key', 'Week 9 contest key'), ('draft_group_id', 'Draft group ID')],
             'Underdog': [('draft_entry_id', 'Draft entry ID'), ('draft_id', 'Draft ID'), ('tournament_id', 'Tournament ID')]}
OPTIONAL = {'round2_entry_key', 'round2_contest_key', 'round3_entry_key', 'round3_contest_key',
            'round4_entry_key', 'round4_contest_key'}   # only once a team has played that round


def id_text(v):
    """an id as text: 123 not 123.0, nothing for a missing one"""
    if v is None or (isinstance(v, float) and v != v) or str(v) in ('', 'nan', 'None'):
        return None
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


LATE_KEYS = ('round3_entry_key', 'round3_contest_key', 'round4_entry_key', 'round4_contest_key')


def late_ids():
    """{lineup: {round3_entry_key, ...}} for the rounds after week 15: the entry history's rows (dk_history.py),
    else your own row in a group's standings export (dk_groups.py)"""
    out = {}
    for rnd, week in ((3, 16), (4, 17)):
        g = os.path.join(PROC, f'dk_groups_w{week}.json')
        if os.path.exists(g):
            for code, x in json.load(open(g, encoding='utf-8'))['groups'].items():
                if x.get('my_entry_key'):
                    out.setdefault(code, {}).update({f'round{rnd}_entry_key': x['my_entry_key'], f'round{rnd}_contest_key': x.get('contest_key')})
        f = os.path.join(PROC, f'dk_round{rnd}.parquet')
        if os.path.exists(f):
            R = pd.read_parquet(f).dropna(subset=['team_id'])
            for x in R.itertuples():
                out.setdefault(x.team_id, {}).update({f'round{rnd}_entry_key': x.entry_key, f'round{rnd}_contest_key': x.contest_key})
    return out


def week15_cols(res):
    """the final week 15 result of one team, from data/week15_results.csv"""
    return dict(week15=res.get('week15_result', ''), week15_pts=res.get('week15_pts', ''),
                week15_place=res.get('week15_place', ''), week15_prize=res.get('week15_prize', ''))


def main():
    site = json.load(open(os.path.join(DOCS, 'data', 'site.json'), encoding='utf-8'))
    rows = []

    # ------------------------------------------------ DraftKings: your advanced teams
    path, book = round1_source() or newest_dk_export()
    lineups = {str(l['ContestKey']): l for l in book['dk_lineups']}
    # one of your lineups per round-1 contest (true for all 483): otherwise a contest key can't name the team
    assert len(lineups) == len(book['dk_lineups']), 'two of your lineups share a contest; match by lineup instead'
    pods = pd.read_parquet(os.path.join(PROC, 'dk_pods.parquet')).set_index('pod_id')
    # week 15 as it finished (week15.py); DraftKings' own round-2 list also adds the Minicamp wildcards
    w15 = pd.read_csv(W15, dtype=str, keep_default_na=False) if os.path.exists(W15) else pd.DataFrame(columns=['site', 'code'])
    w15 = {(x['site'], x['code']): x for x in w15.to_dict('records')}
    wild = set()
    r2p = os.path.join(PROC, 'dk_round2.parquet')
    if os.path.exists(r2p):
        r2 = pd.read_parquet(r2p)
        wild = set(r2.team_id[r2.wildcard])
    late = late_ids()
    for t in site['my_teams']:
        if not t['adv'] and t['team'] not in wild:
            continue
        ck = str(pods.contest_key[t['pod']])
        lu = lineups.get(ck)
        assert lu is not None, f"no lineup for {t['team']}'s contest"
        res = w15.get(('DraftKings', t['team']), {})
        rows.append(dict(site='DraftKings', code=t['team'], contest=t['contest'], entry_fee=t['fee'], drafted=t['date'],
                         seat=t['seat'], pts_1_14=t['tot'], margin=t['margin'],
                         round1='advanced' if t['adv'] else 'advanced (wildcard: 3rd in its pod)',
                         **week15_cols(res),
                         lineup_id=lu.get('LineupId'), round2_entry_key=res.get('round2_entry_key'),
                         round2_contest_key=res.get('round2_contest_key'), **dict(dict.fromkeys(LATE_KEYS, ''), **late.get(t['team'], {})),
                         contest_entry_key=lu.get('ContestEntryKey'),
                         round1_contest_key=ck, draft_group_id=lu.get('ContestDraftGroupId'),
                         draft_entry_id='', draft_id='', tournament_id=''))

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
                         **(week15_cols(w15[('Underdog', p['id'])]) if ('Underdog', p['id']) in w15 else
                            dict(week15='' if alive is None else ('advancing now' if alive['now'] else 'not advancing now'))),
                         lineup_id='', round2_entry_key='', round2_contest_key='', round3_entry_key='', round3_contest_key='',
                         round4_entry_key='', round4_contest_key='', contest_entry_key='', round1_contest_key='',
                         draft_group_id='',
                         draft_entry_id=x.entry, draft_id=x.draft_id, tournament_id=tour.get(x.draft_id)))

    # ids as plain text in both files (DraftKings' lineup ids arrive as floats: 5649812867.0)
    id_cols = [c for f in ID_FIELDS.values() for c, _ in f]
    for r in rows:
        for c in id_cols:
            r[c] = id_text(r[c]) or ''
    new = pd.DataFrame(rows).astype(str).replace({'None': '', 'nan': ''})
    # the public copy: this run's advancing teams only (codes from earlier runs may name other teams now)
    pub = {}
    for r in rows:
        ids = {c: r[c] for c, _ in ID_FIELDS[r['site']] if r[c] or c not in OPTIONAL}
        assert all(ids.values()), f"{r['code']} is missing an id: {ids}"
        pub[r['code']] = ids
    json.dump(dict(fields=ID_FIELDS, teams=pub), open(PUBLIC, 'w', encoding='utf-8'), separators=(',', ':'))
    if os.path.exists(OUT):        # keep teams listed by earlier runs; this run's values win
        old = pd.read_csv(OUT, dtype=str, keep_default_na=False)
        old = old.reindex(columns=list(new.columns) + [c for c in old.columns if c not in new.columns], fill_value='')
        for c in id_cols:          # earlier runs wrote some ids as 123.0
            old[c] = old[c].map(lambda v: v[:-2] if re.fullmatch(r'\d+\.0', v) else v)
        key = lambda df: df.site + '|' + df.code + '|' + df.lineup_id + df.draft_entry_id  # noqa: E731
        new = pd.concat([new, old[~key(old).isin(key(new))]])
    new.to_csv(OUT, index=False)
    print(f"{(new.site == 'DraftKings').sum()} DraftKings and {(new.site == 'Underdog').sum()} Underdog advancing teams -> {OUT}")
    print(f"{len(pub)} teams' ids -> {PUBLIC}")


if __name__ == '__main__':
    main()
