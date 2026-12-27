"""py tests/test_finals.py -- finals seat values and expected winnings (late_weeks.py), on made-up payout files only.

  * A team's EV is chance x seat + (1 - chance) x what a loser gets, summed into the head; a settled win counts 1.
  * dk_finals: the loser cash and a payout table's average seat and seat count; a table with a blank prize (a ticket
    with no dollar value) has no average; a table whose source starts "estimate" marks the contest as an estimate.
  * The real payout files, when they are on this machine: every whole DraftKings table adds up to exactly what the
    week-16 groups hold less the losers' cash (the check that found each contest's loser cash); every whole Underdog
    final table adds up to the finalists' pool, and its minimum less the Qual and QF payments is the week-16 payment."""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'build'))
import late_weeks as LW  # noqa: E402

fails = []


def check(ok, what):
    if not ok:
        fails.append(what)


# EV
teams = [dict(code='A', p=0.25, p_pre=0.5), dict(code='B', p=1.0, p_pre=0.1), dict(code='C', p=None, p_pre=0.2)]
head = {}
LW.add_ev(teams, head, lambda t: t['p'], lambda t: (100.0, 'x'), lambda t: 10.0)
check(abs(head['ev'] - (0.25 * 100 + 0.75 * 10 + 100)) < 1e-9, f"ev {head['ev']}")
check(abs(head['ev_pre'] - (0.5 * 100 + 0.5 * 10 + 0.1 * 100 + 0.9 * 10)) < 1e-9, f"ev_pre {head['ev_pre']}")
check(head['ev_teams'] == 2 and teams[0]['lose'] == 10.0, 'teams counted / lose kept')
head2 = {}
LW.add_ev([dict(p=0.5, p_pre=0.5)], head2, lambda t: t['p'], lambda t: (80.0, 'x'))
check(head2['ev'] == 40.0, 'no loser cash: chance x seat')

# dk_finals on made-up files
with tempfile.TemporaryDirectory() as d:
    open(os.path.join(d, 'dk_payouts.csv'), 'w').write(
        'season,contest,round,week,group_size,advance_per_group,ticket_in,loser_cash,winner_gets,final_seats,first_prize,source,confidence,note\n'
        f'{LW.SEASON},Alpha,Round 3,16,12,1,10,2,,,,s,derived,\n'
        f'{LW.SEASON},Beta,Round 3,16,10,1,10,,,,,s,owner_paid,\n'
        f'{LW.SEASON},Gamma,Round 3,16,10,1,10,1,,,,s,estimate,\n'
        f'{LW.SEASON - 1},Alpha,Round 3,16,12,1,10,99,,,,s,derived,\n')
    open(os.path.join(d, 'dk_ladders.csv'), 'w').write(
        'season,contest,round,place_from,place_to,prize,source,source_date\n'
        f'{LW.SEASON},Alpha,Final,1,1,60,app,x\n{LW.SEASON},Alpha,Final,2,4,20,app,x\n'
        f'{LW.SEASON},Beta,Final,1,1,,app: a ticket,x\n{LW.SEASON},Beta,Final,2,3,5,app,x\n'
        f'{LW.SEASON},Gamma,Final,1,1,50,estimate: worked out,x\n{LW.SEASON},Gamma,Final,2,2,10,app,x\n')
    keep = LW.DK_PAYOUTS
    LW.DK_PAYOUTS = d
    try:
        F = LW.dk_finals()
    finally:
        LW.DK_PAYOUTS = keep
check(F['Alpha'] == dict(lose=2.0, avg=30.0, seats=4, est=False), f"Alpha {F.get('Alpha')}")
check(F['Beta']['avg'] is None and F['Beta']['lose'] is None and not F['Beta']['est'], f"Beta {F.get('Beta')}")
check(F['Gamma']['est'] and F['Gamma']['avg'] == 30.0, f"Gamma {F.get('Gamma')}")

# the real files: each whole table = week-16 groups x ticket - losers x cash (one winner a group)
real = LW.dk_finals()
if real:
    import pandas as pd
    P = pd.read_csv(os.path.join(LW.DK_PAYOUTS, 'dk_payouts.csv'), dtype=str)
    P = P[(P.season == str(LW.SEASON)) & (P['round'] == 'Round 3')].set_index('contest')
    for c, f in real.items():
        if not f['avg'] or f['est']:
            continue
        g, tin = int(P.loc[c, 'group_size']), float(P.loc[c, 'ticket_in'])
        held = f['seats'] * g * tin
        paid = f['seats'] * f['avg'] + f['seats'] * (g - 1) * f['lose']
        check(abs(held - paid) / held < 0.002, f'{c}: groups hold {held:,.2f}, table + loser cash {paid:,.2f}')

# Underdog: each whole final table (places 1 to the final's last seat) adds up to the finalists' pool, and the week-16
# payment, where filled in, is the table's minimum less the Qual and QF payments
n_ud = 0
if os.path.exists(LW.PAYOUTS):
    import pandas as pd
    U = pd.read_csv(LW.PAYOUTS, dtype=str)
    U = U[U.season.str.strip() == str(LW.SEASON)]
    for c in ('prize', 'place_from', 'place_to', 'teams_in_round'):
        U[c] = pd.to_numeric(U[c], errors='coerce')
    for t, g in U.groupby('tournament'):
        avg = g[(g['round'] == 'Final') & (g.prize_basis == 'cumulative_average')]
        lad = g[(g['round'] == 'Final') & (g.prize_basis == 'cumulative')].sort_values('place_from')
        if not len(avg) or not len(lad) or lad.place_to.max() != avg.teams_in_round.iloc[0]:
            continue
        whole = lad.place_from.iloc[0] == 1 and (lad.place_from.values[1:] == lad.place_to.values[:-1] + 1).all()
        check(whole, f'{t}: payout table has a gap or an overlap')
        tot = float(((lad.place_to - lad.place_from + 1) * lad.prize).sum())
        pool = float(avg.prize.iloc[0]) * float(avg.teams_in_round.iloc[0])
        check(abs(tot - pool) / pool < 0.001, f'{t}: table adds to {tot:,.0f}, finalists hold {pool:,.0f}')
        sf = g[g['round'] == 'SF'].prize
        paid = g[g['round'].isin(['Qual', 'QF']) & (g.prize_basis == 'round')].prize.sum()
        if len(sf) and pd.notna(sf.iloc[0]):
            check(abs(float(sf.iloc[0]) + paid - float(lad.prize.iloc[-1])) < 0.01,
                  f'{t}: week-16 payment {sf.iloc[0]} + paid {paid} != the final minimum {lad.prize.iloc[-1]}')
        n_ud += 1

if fails:
    print('finals: FAILED\n  ' + '\n  '.join(fails))
    sys.exit(1)
print(f"finals: ok (EV with loser cash; payout files read; {sum(1 for f in real.values() if f['avg'] and not f['est'])} real DK tables"
      f" and {n_ud} Underdog tables add up)" if real or n_ud else 'finals: ok (no real payout files on this machine)')
