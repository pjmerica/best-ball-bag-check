"""Underdog's public pick-by-pick files for past seasons (underdognetwork.com/football/best-ball-research).

Underdog publishes every pick of its flagship contests (Best Ball Mania, some playoff contests) with each team's
points and whether it advanced. The round-1 files are about 5 GB, so they are streamed once and reduced to:

  data/external/ud_public/{key}_teams.csv   one row per team: draft (pod), points, advanced. The field the
                                           2024/2025 teams are measured against (no user names or ids kept)
  data/external/ud_public/{key}_mine.csv    the owner's own teams, found by the draft entry ids in their old
                                           Underdog exposure exports (exact results)
  data/external/ud_public/{key}_sample.csv  every pick of the first 40 drafts (names dropped), to check our scoring
                                           against Underdog's own points
  data/external/ud_public/{key}_players.csv every player across the whole field: teams, ADP, points counted, teams
                                           that advanced (aggregates only)
  data/external/ud_public/{key}_builds.json advance counts by roster build (early RBs, QB/TE counts, first QB/TE)

Each file is fetched only if its outputs are missing (--force refetches). Nothing is sent but the file request.
"""
import argparse
import csv
import glob
import io
import json
import os
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import RAW, ROOT  # noqa: E402

OUT = os.path.join(ROOT, 'data', 'external', 'ud_public')
BASE = 'https://storage.googleapis.com/underdog-inc/underblog/'
FILES = {
    'bbm5_rd1': (2024, 'Best Ball Mania V', '2025_Best_Ball_Mania_V/best_ball_mania_v_rd1.csv'),
    'bbm6_rd1': (2025, 'Best Ball Mania VI', '2025_best_ball_mania_vi/best_ball_mania_vi_rd1.csv'),
    'wtewc_rd1': (2024, 'Way Too Early Wild Card', '2025_way_too_early_wild_card/way_too_early_wild_card_rd1.csv'),
}
PAST = os.path.join(RAW, 'ud_exposure_all')     # the owner's Underdog exposure exports, every slate
UA = 'best-ball-bag-check/1.0 (personal research script)'
N_SAMPLE_DRAFTS = 40
DROP = {'user_id', 'username'}                  # never kept


def my_entry_ids():
    ids = set()
    for f in glob.glob(os.path.join(PAST, '*.csv')):
        with open(f, newline='', encoding='utf-8') as fh:
            for r in csv.DictReader(fh):
                if r.get('Draft Entry'):
                    ids.add(r['Draft Entry'])
    return ids


def reduce(key, path, mine_ids):
    url = BASE + path
    t0 = time.time()
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    teams, mine, sample = {}, [], []
    sample_drafts = []
    n = bad = 0
    with urllib.request.urlopen(req, timeout=120) as r:
        rd = csv.reader(io.TextIOWrapper(r, encoding='utf-8', newline=''))
        head = next(rd)
        ix = {c: i for i, c in enumerate(head)}
        keep = [c for c in head if c not in DROP]
        for row in rd:
            n += 1
            if len(row) != len(head):
                bad += 1
                continue
            e = row[ix['draft_entry_id']]
            d = row[ix['draft_id']]
            if e not in teams:
                teams[e] = (d, row[ix['roster_points']], row[ix['made_playoffs']])
            if e in mine_ids:
                mine.append([row[ix[c]] for c in keep])
            if len(sample_drafts) < N_SAMPLE_DRAFTS and d not in sample_drafts:
                sample_drafts.append(d)
            if d in sample_drafts[:N_SAMPLE_DRAFTS]:
                sample.append([d, e, row[ix['player_name']], row[ix['position_name']],
                               row[ix['pick_points']], row[ix['roster_points']]])
            if n % 2_000_000 == 0:
                print(f'  {key}: {n:,} picks, {len(teams):,} teams, {time.time() - t0:.0f} s', flush=True)
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, f'{key}_teams.csv'), 'w', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['draft_id', 'roster_points', 'made_playoffs'])
        w.writerows(teams.values())
    with open(os.path.join(OUT, f'{key}_mine.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(keep)
        w.writerows(mine)
    with open(os.path.join(OUT, f'{key}_sample.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['draft_id', 'draft_entry_id', 'player_name', 'position_name', 'pick_points', 'roster_points'])
        w.writerows(sample)
    print(f'{key}: {n:,} picks ({bad} malformed), {len(teams):,} teams, '
          f'{len({m[keep.index("draft_entry_id")] for m in mine})} of yours, {time.time() - t0:.0f} s')


# Later rounds: who advanced. The round-1 files carry made_playoffs = 0 on every row; a team that advanced appears
# again in the next round's file under the same tournament_entry_id. Counted, plus the owner's teams found there
# (data/external/ud_public/{key}.json). The small Way Too Early Wild Card files are read through the final.
ROUND2 = {
    'bbm5_rd2': ('bbm5_rd1', '2025_Best_Ball_Mania_V/best_ball_mania_v_rd2.csv'),
    'bbm6_rd2': ('bbm6_rd1', '2025_best_ball_mania_vi/best_ball_mania_vi_rd2.csv'),
    'wtewc_rd2': ('wtewc_rd1', '2025_way_too_early_wild_card/way_too_early_wild_card_rd2.csv'),
    'wtewc_rd3': ('wtewc_rd1', '2025_way_too_early_wild_card/way_too_early_wild_card_rd3.csv'),
    'wtewc_rd4': ('wtewc_rd1', '2025_way_too_early_wild_card/way_too_early_wild_card_rd4.csv'),
}


def round2(key, rd1, path):
    mine_t = set()
    f = os.path.join(OUT, f'{rd1}_mine.csv')
    if os.path.exists(f):
        with open(f, newline='', encoding='utf-8') as fh:
            mine_t = {r['tournament_entry_id'] for r in csv.DictReader(fh)}
    t0 = time.time()
    req = urllib.request.Request(BASE + path, headers={'User-Agent': UA})
    entries, drafts, found = set(), set(), {}
    with urllib.request.urlopen(req, timeout=120) as r:
        rd = csv.reader(io.TextIOWrapper(r, encoding='utf-8', newline=''))
        head = next(rd)
        ix = {c: i for i, c in enumerate(head)}
        for row in rd:
            if len(row) != len(head):
                continue
            entries.add(row[ix['tournament_entry_id']])
            drafts.add(row[ix['draft_id']])
            t = row[ix['tournament_entry_id']]
            if t in mine_t and t not in found:
                found[t] = float(row[ix['roster_points']])
    out = {'teams': len(entries), 'drafts': len(drafts), 'mine_advanced': found}
    with open(os.path.join(OUT, f'{key}.json'), 'w') as fh:
        json.dump(out, fh)
    print(f'{key}: {len(entries):,} teams ({len(drafts):,} groups); {len(found)} of your '
          f'{len(mine_t)} round-1 teams among them; {time.time() - t0:.0f} s')


# The whole field, reduced to aggregates (publishable: no ids, no user names): for every player, how many teams
# took him, where (ADP), the points he counted for them and how many of those teams advanced; and the same advance
# counts by roster build (early RBs, QB/TE counts, round of the first QB/TE). Needs the round-1 file again and the
# round-2 file's team ids.
PLAYERS = {
    'bbm5_rd1': '2025_Best_Ball_Mania_V/best_ball_mania_v_rd2.csv',
    'bbm6_rd1': '2025_best_ball_mania_vi/best_ball_mania_vi_rd2.csv',
    'wtewc_rd1': '2025_way_too_early_wild_card/way_too_early_wild_card_rd2.csv',
}
EARLY = 5                                       # "early" = the team's first 5 picks (rounds 1-5)


def stream(path):
    req = urllib.request.Request(BASE + path, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=120) as r:
        rd = csv.reader(io.TextIOWrapper(r, encoding='utf-8', newline=''))
        head = next(rd)
        ix = {c: i for i, c in enumerate(head)}
        for row in rd:
            if len(row) == len(head):
                yield ix, row


def bucket_round(r):
    return 'none' if r is None else ('1-3' if r <= 3 else '4-6' if r <= 6 else '7-9' if r <= 9 else '10-12' if r <= 12 else '13+')


def players(key, rd2_path):
    t0 = time.time()
    adv = set()
    for ix, row in stream(rd2_path):
        adv.add(row[ix['tournament_entry_id']])
    print(f'{key}: {len(adv):,} teams in round 2 ({time.time() - t0:.0f} s)', flush=True)
    P = {}                                      # (name, pos) -> [teams, sum of overall pick, counted points, advanced]
    T = {}                                      # draft entry -> [adv, roster points, rb_early, wr_early, qb, te, rb, wr, qb_first, te_first]
    n = 0
    for ix, row in stream(FILES[key][2]):
        n += 1
        e = row[ix['draft_entry_id']]
        t = T.get(e)
        if t is None:
            t = T[e] = [int(row[ix['tournament_entry_id']] in adv), float(row[ix['roster_points']] or 0),
                        0, 0, 0, 0, 0, 0, None, None]
        pos = row[ix['position_name']]
        rnd = int(row[ix['team_pick_number']])
        p = P.setdefault((row[ix['player_name']], pos), [0, 0, 0.0, 0])
        p[0] += 1
        p[1] += int(row[ix['overall_pick_number']])
        p[2] += float(row[ix['pick_points']] or 0)
        p[3] += t[0]
        if pos == 'RB':
            t[6] += 1
            t[2] += rnd <= EARLY
        elif pos == 'WR':
            t[7] += 1
            t[3] += rnd <= EARLY
        elif pos == 'QB':
            t[4] += 1
            t[8] = rnd if t[8] is None else min(t[8], rnd)
        elif pos == 'TE':
            t[5] += 1
            t[9] = rnd if t[9] is None else min(t[9], rnd)
        if n % 2_000_000 == 0:
            print(f'  {key}: {n:,} picks, {len(T):,} teams, {time.time() - t0:.0f} s', flush=True)
    with open(os.path.join(OUT, f'{key}_players.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['player_name', 'position', 'teams', 'adp', 'counted_pts', 'advanced'])
        for (name, pos), (c, s, pts, a) in sorted(P.items(), key=lambda kv: kv[1][1] / kv[1][0]):
            w.writerow([name, pos, c, round(s / c, 2), round(pts / c, 2), a])
    B = {}
    for a, pts, rbe, wre, qb, te, rb, wr, qf, tf in T.values():
        for dim, v in (('rb_early', min(rbe, 4)), ('wr_early', min(wre, 4)), ('qb', min(qb, 4)), ('te', min(te, 4)),
                       ('rb', min(rb, 8)), ('wr', min(wr, 10)), ('qb_first', bucket_round(qf)), ('te_first', bucket_round(tf))):
            b = B.setdefault(dim, {}).setdefault(str(v), [0, 0, 0.0])
            b[0] += 1
            b[1] += a
            b[2] += pts
    out = {'teams': len(T), 'advanced': sum(t[0] for t in T.values()), 'early_rounds': EARLY,
           'builds': {d: {v: {'teams': c, 'advanced': a, 'avg_pts': round(s / c, 2)} for v, (c, a, s) in vs.items()}
                      for d, vs in B.items()}}
    with open(os.path.join(OUT, f'{key}_builds.json'), 'w') as fh:
        json.dump(out, fh)
    print(f'{key}: {n:,} picks, {len(T):,} teams, {out["advanced"]:,} advanced, {len(P):,} players, {time.time() - t0:.0f} s')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--force', action='store_true')
    ap.add_argument('keys', nargs='*', default=list(FILES) + list(ROUND2) + [k + ':players' for k in PLAYERS])
    a = ap.parse_args()
    mine_ids = my_entry_ids()
    print(f'{len(mine_ids)} draft entries in the exports ({PAST})')
    for key in a.keys:
        if key.endswith(':players'):
            k = key.split(':')[0]
            done = all(os.path.exists(os.path.join(OUT, f'{k}_{s}')) for s in ('players.csv', 'builds.json'))
            if done and not a.force:
                print(f'{key}: have it')
                continue
            players(k, PLAYERS[k])
            continue
        if key in ROUND2:
            if os.path.exists(os.path.join(OUT, f'{key}.json')) and not a.force:
                print(f'{key}: have it')
                continue
            round2(key, *ROUND2[key])
            continue
        done = all(os.path.exists(os.path.join(OUT, f'{key}_{s}.csv')) for s in ('teams', 'mine', 'sample'))
        if done and not a.force:
            print(f'{key}: have it')
            continue
        reduce(key, FILES[key][2], mine_ids)


if __name__ == '__main__':
    main()
