"""Your DraftKings groups for a late round (week 16: round 3), from what the owner gives us. Nothing here contacts
DraftKings: the owner downloads or copies each group.

Sources, newest first:
  * data/raw/dk_standings/contest-standings-*.csv: a contest's standings export (the contest page > Export
    Lineups; `run_all.py --copy-downloads` copies them from Downloads). Each row's Lineup lists every drafted
    player with his slot (QB ... FLEX, BN for the bench).
  * data/raw/dk_groups/w{week}/*.txt: a group pasted as text (parse_paste).

Your lineup in each group is found by its players (at least 85% of a lineup alive this week), never by user name.
A file is a group of this week when it has 30 entries or fewer (a final has hundreds) and your lineup's points in
it are not its week-15 points (that would be the round-2 group). Entry names and ids are dropped: opponents become
"Opponent 1" ... in order of the file.

Writes data/processed/dk_groups_w{week}.json: {code: {contest, size, k, cards: [{me, label, p: [[name, pos], ...]}]}}.
"""
import glob
import json
import os
import re
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DOCS, PROC, RAW, load_weekly_2026, norm_name  # noqa: E402

WEEK = int(next((a.split('=')[1] for a in sys.argv if a.startswith('--week=')), 16))
OUT = os.path.join(PROC, f'dk_groups_w{WEEK}.json')
MIN_OVERLAP = 0.85
SLOT = re.compile(r'(?:^|\s)(QB|RB|WR|TE|FLEX|BN)\s+')


def alive():
    """{code: (contest, set of player keys, week-15 points)} for my lineups still playing (week 16: week15.json)"""
    W = json.load(open(os.path.join(DOCS, 'data', 'week15.json'), encoding='utf-8'))
    lay = pd.read_parquet(os.path.join(PROC, 'dk_layout.parquet'))
    out = {}
    for t in W['dk']['teams']:
        if t.get('adv'):
            out[t['team']] = (t['contest'], set(lay.key[(lay.team_id == t['team']) & (lay.slot_order >= 0)]), t['pts'])
    return out


def positions():
    w = load_weekly_2026()
    pos = w.groupby('key').position.agg(lambda s: s.mode().iat[0]).to_dict()
    lay = pd.read_parquet(os.path.join(PROC, 'dk_layout.parquet'))
    pos.update(dict(zip(lay.key, lay.pos)))
    return pos


def parse_lineup(s, pos_of):
    parts = SLOT.split(' ' + str(s).strip())
    out = []
    for slot, name in zip(parts[1::2], parts[2::2]):
        name = name.strip()
        p = slot if slot in ('QB', 'RB', 'WR', 'TE') else pos_of.get(norm_name(name), '')
        out.append([name, p])
    return out


def from_csv(f, pos_of):
    x = pd.read_csv(f, usecols=lambda c: c in ('Rank', 'Points', 'Lineup'), dtype=str)
    x = x[x.Lineup.notna() & (x.Lineup.str.len() > 0)]
    return [dict(pts=float(r.Points or 0), p=parse_lineup(r.Lineup, pos_of)) for r in x.itertuples()]


def parse_paste(text, pos_of):
    """A pasted group: not written yet; the format is settled from the owner's first paste."""
    raise NotImplementedError


def main():
    A = alive()
    pos_of = positions()
    groups = {}
    files = sorted(glob.glob(os.path.join(RAW, 'dk_standings', 'contest-standings-*.csv')), key=os.path.getmtime)
    for f in files:
        try:
            entries = from_csv(f, pos_of)
        except (ValueError, KeyError) as e:
            print(f'  {os.path.basename(f)}: unreadable ({e})')
            continue
        if not entries or len(entries) > 30:
            continue
        hit = None
        for i, e in enumerate(entries):
            keys = {norm_name(n) for n, _ in e['p']}
            for code, (contest, mine, w15) in A.items():
                if mine and len(keys & mine) / len(mine) >= MIN_OVERLAP:
                    hit = (i, code, contest, w15)
        if not hit:
            continue
        i, code, contest, w15 = hit
        if entries[i]['pts'] and abs(entries[i]['pts'] - w15) < 0.005:
            print(f'  {os.path.basename(f)}: {code}\'s week-15 group, not week {WEEK}')
            continue
        cards, opp = [], 0
        for j, e in enumerate(entries):
            if j != i:
                opp += 1
            cards.append(dict(me=j == i, label='You' if j == i else f'Opponent {opp}', p=e['p']))
        groups[code] = dict(contest=contest, size=len(cards), k=1, cards=cards, source='standings export')
        print(f'  {code} ({contest}): group of {len(cards)} from {os.path.basename(f)}')
    json.dump(dict(week=WEEK, groups=groups), open(OUT, 'w', encoding='utf-8'), indent=1)
    print(f'wrote {OUT}: {len(groups)} of your {len(A)} week-{WEEK} groups on file')


if __name__ == '__main__':
    main()
