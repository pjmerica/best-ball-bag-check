"""Your DraftKings groups for a late round (week 16: round 3; week 17: the final), from what the owner gives us.
Nothing here contacts DraftKings: the owner downloads or copies each group.

Sources, newest first:
  * data/raw/dk_standings/contest-standings-*.csv: a contest's standings export (the contest page > Export
    Lineups; `run_all.py --copy-downloads` copies them from Downloads). Each row's Lineup lists every drafted
    player with his slot (QB ... FLEX, BN for the bench).
  * data/raw/dk_groups/w{week}/*.txt: a group pasted as text (parse_paste).

Your lineup in each group is found by its players (at least 85% of a lineup alive this week: common.dk_alive),
never by user name. Which round a file is: its contest id (the file name) among the entry history's rows of each
round (dk_round2/3/4.parquet) when the history has it. Otherwise, week 16: 30 entries or fewer (a final can have
a thousand) and your lineup's points in it not its week-15 points (that would be its round-2 group); week 17: saved
after week 16 ended (the final's entries exist only then) and your lineup's points not its week-16 points.
Entry names and ids are dropped: opponents become "Opponent 1" ... in order of the file. Your own entry id and the
contest id are kept (my_entry_key, contest_key) for the team page's ids.

Writes data/processed/dk_groups_w{week}.json: {code: {contest, size, k, cards: [{me, label, pts, p: [[name, pos], ...]}]}}
(a final's cards too: the simulation needs them; late_weeks.py publishes the cards of groups of 30 or fewer).
"""
import glob
import json
import os
import re
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import PROC, RAW, ROUND_WEEK, dk_alive, dk_round, load_weekly_2026, norm_name, week_over_at  # noqa: E402

WEEK = int(next((a.split('=')[1] for a in sys.argv if a.startswith('--week=')), 16))
OUT = os.path.join(PROC, f'dk_groups_w{WEEK}.json')
MIN_OVERLAP = 0.85
SLOT = re.compile(r'(?:^|\s)(QB|RB|WR|TE|FLEX|BN)\s+')


def alive():
    """{code: (contest, set of player keys, last round's points)} for my lineups playing this week"""
    lay = pd.read_parquet(os.path.join(PROC, 'dk_layout.parquet'))
    return {a['code']: (a['contest'], set(lay.key[(lay.team_id == a['code']) & (lay.slot_order >= 0)]), a['prev_pts'])
            for a in dk_alive(WEEK) or []}


def contest_rounds():
    """{contest id: round} from the entry history's playoff rows on file"""
    out = {}
    for rnd in (2, 3, 4):
        R = dk_round(rnd)
        if R is not None:
            out.update({str(k): rnd for k in R.contest_key})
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
    x = pd.read_csv(f, usecols=lambda c: c in ('Rank', 'EntryId', 'Points', 'Lineup'), dtype=str)
    x = x[x.Lineup.notna() & (x.Lineup.str.len() > 0)]
    return [dict(pts=float(r.Points or 0), entry=getattr(r, 'EntryId', None), p=parse_lineup(r.Lineup, pos_of)) for r in x.itertuples()]


def parse_paste(text, pos_of):
    """A pasted group: not written yet; the format is settled from the owner's first paste."""
    raise NotImplementedError


def main():
    A = alive()
    if not A:
        print(f'no DraftKings lineups known to be playing week {WEEK} yet: nothing to read')
        json.dump(dict(week=WEEK, groups={}), open(OUT, 'w', encoding='utf-8'), indent=1)
        return
    pos_of = positions()
    rounds = contest_rounds()
    this_round = {v: k for k, v in ROUND_WEEK.items()}[WEEK]
    prev_over = week_over_at(WEEK - 1)
    groups = {}
    files = sorted(glob.glob(os.path.join(RAW, 'dk_standings', 'contest-standings-*.csv')), key=os.path.getmtime)
    for f in files:
        cid = re.search(r'contest-standings-(\d+)', os.path.basename(f)).group(1)
        if cid in rounds and rounds[cid] != this_round:
            continue
        if cid not in rounds and WEEK == 17 and (prev_over is None or pd.Timestamp(os.path.getmtime(f), unit='s', tz='UTC') < prev_over):
            continue
        try:
            entries = from_csv(f, pos_of)
        except (ValueError, KeyError) as e:
            print(f'  {os.path.basename(f)}: unreadable ({e})')
            continue
        if not entries or (WEEK == 16 and cid not in rounds and len(entries) > 30):
            continue
        hit = None
        for i, e in enumerate(entries):
            keys = {norm_name(n) for n, _ in e['p']}
            for code, (contest, mine, prev) in A.items():
                if mine and len(keys & mine) / len(mine) >= MIN_OVERLAP:
                    hit = (i, code, contest, prev)
        if not hit:
            continue
        i, code, contest, prev = hit
        if cid not in rounds and entries[i]['pts'] and abs(entries[i]['pts'] - prev) < 0.005:
            print(f'  {os.path.basename(f)}: {code}\'s week-{WEEK - 1} group, not week {WEEK}')
            continue
        cards, opp = [], 0
        for j, e in enumerate(entries):
            if j != i:
                opp += 1
            cards.append(dict(me=j == i, label='You' if j == i else f'Opponent {opp}', pts=e['pts'], p=e['p']))
        if code in groups:
            print(f'  {code}: a second file ({os.path.basename(f)}); the newer one is kept')
        # your own entry's ids (private file; teams.py shows them on the team page): the contest id is the file's
        groups[code] = dict(contest=contest, size=len(cards), k=1, cards=cards, source='standings export',
                            my_entry_key=entries[i]['entry'], contest_key=cid)
        print(f'  {code} ({contest}): group of {len(cards)} from {os.path.basename(f)}')
    json.dump(dict(week=WEEK, groups=groups), open(OUT, 'w', encoding='utf-8'), indent=1)
    print(f'wrote {OUT}: {len(groups)} of your {len(A)} week-{WEEK} groups on file')


if __name__ == '__main__':
    main()
