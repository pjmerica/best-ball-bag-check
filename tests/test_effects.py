"""py tests/test_effects.py -- each player's effect on your chances (sweat.py), on made-up pods only (no network; importing sweat only reads which week it is).

  * A player on your card and no opponent's never comes out below 0, one only on opponents' never above 0, in
    every made-up pod (the regression this replaced gave 18% of the effects a sign that is impossible).
  * A player whose points can't change (out) gets exactly 0, and a player on no card here is not listed.
  * Your teams against one field: the counting shortcut (exact_effects_vs_field) gives the same effects as
    re-ranking every simulation from scratch.
  * A questionable player: him playing against him sitting."""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'build'))
sys.argv = [sys.argv[0], '--no-fetch']
import sweat  # noqa: E402
from common import best_ball  # noqa: E402

N, NP = 4000, 40
rng = np.random.default_rng(7)
POS = np.array([0, 1, 1, 2, 2, 2, 3, 1, 2, 3])          # QB, 2 RB, 3 WR, TE, RB, WR, TE: 10 slots
fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)


def made_up(n_cards, out=()):
    """a pod: n_cards rosters of 10 drawn from NP players (card 0 is yours), each player's draw and 1-SD-higher score"""
    m = rng.uniform(2, 20, NP)
    s = m * rng.uniform(0.3, 0.9, NP)
    Z = rng.standard_normal((N, NP))
    D = np.maximum(0, m + s * Z)
    D1 = np.maximum(0, m + s * (Z + 1))
    for i in out:
        D[:, i] = D1[:, i] = 0.0
    rosters = [rng.choice(NP, 10, replace=False) for _ in range(n_cards)]
    return D, D1, rosters


def pod_effects(D, D1, rosters, y_of, q=frozenset(), lo=None):
    lo = np.zeros(NP) if lo is None else lo
    F0, var = [], {}
    for ci, r in enumerate(rosters):
        S = D[:, r]
        F0.append(best_ball(S, POS, 'ud'))
        var[ci] = sweat.roster_variants(S, POS, list(enumerate(r)), 'ud', D1, lo, q)
    F0 = np.array(F0).T
    F = F0 + rng.uniform(0, 1e-6, F0.shape)
    return sweat.exact_effects(y_of, F, var, {ci: F0[:, ci] for ci in var}, NP, q), F


# ---------------------------------------------------------------- the sign, in many made-up pods
n_mine = n_opp = 0
for trial in range(30):
    n_cards, k = int(rng.integers(3, 13)), int(rng.integers(1, 3))
    D, D1, rosters = made_up(n_cards, out=(0, 1))

    def adv(F, k=k):
        return ((F[:, 1:] > F[:, [0]]).sum(1) < k).astype(float)
    e, F = pod_effects(D, D1, rosters, adv)
    mine = set(rosters[0])
    opp = set().union(*map(set, rosters[1:]))
    for i in range(NP):
        if i in mine and i not in opp:
            n_mine += 1
            check(e[i] >= 0, f'trial {trial}: player {i} only on your card has effect {e[i]}')
        if i in opp and i not in mine:
            n_opp += 1
            check(e[i] <= 0, f'trial {trial}: player {i} only on opponents has effect {e[i]}')
        if i in (0, 1) or (i not in mine and i not in opp):
            check(e[i] == 0, f'trial {trial}: player {i} (out, or on no card) has effect {e[i]}')
check(n_mine > 50 and n_opp > 200, f'too few players checked: {n_mine}, {n_opp}')

# ---------------------------------------------------------------- the field shortcut = re-ranking from scratch
D, D1, rosters = made_up(40)
my, fld = rosters[:3], rosters[3:]
power = 5


def y_from_scores(F, n_my=len(my), n_f=len(fld)):
    Fm, Ff = F[:, :n_my], F[:, n_my:]
    c = (Ff[:, None, :] < Fm[:, :, None]).sum(2)
    return ((c / n_f) ** power).sum(1)


e_full, F = pod_effects(D, D1, rosters, y_from_scores)
var, F0 = {}, []
for ci, r in enumerate(rosters):
    F0.append(best_ball(D[:, r], POS, 'ud'))
    var[ci] = sweat.roster_variants(D[:, r], POS, list(enumerate(r)), 'ud', D1, np.zeros(NP), frozenset())
F0 = np.array(F0).T
e_fast = sweat.exact_effects_vs_field(F[:, :3], F[:, 3:], {t: var[t] for t in range(3)},
                                      {f - 3: var[f] for f in range(3, len(rosters))},
                                      {t: F0[:, t] for t in range(3)}, {f - 3: F0[:, f] for f in range(3, len(rosters))},
                                      lambda c: ((c / len(fld)) ** power).sum(1), NP, frozenset())
check(np.allclose(e_full, e_fast, atol=1e-12), f'field shortcut differs: max {np.abs(e_full - e_fast).max()}')

# ---------------------------------------------------------------- a questionable player: playing against sitting
D, D1, rosters = made_up(6)
qp = int(rosters[0][0])
D1q = D1.copy()
D1q[:, qp] = D[:, qp]                       # playing, at his own draw


def win(F):
    return ((F[:, 1:] > F[:, [0]]).sum(1) < 1).astype(float)


e, F = pod_effects(D, D1q, rosters, win, q={qp})
Dsit = D.copy()
Dsit[:, qp] = 0.0
p_play = win(np.array([best_ball(D[:, r], POS, 'ud') for r in rosters]).T + (F - np.array([best_ball(D[:, r], POS, 'ud') for r in rosters]).T)).mean()
p_sit = win(np.array([best_ball(Dsit[:, r], POS, 'ud') for r in rosters]).T + (F - np.array([best_ball(D[:, r], POS, 'ud') for r in rosters]).T)).mean()
check(abs(e[qp] - (p_play - p_sit)) < 1e-12, f'questionable: {e[qp]} vs playing - sitting {p_play - p_sit}')
check(e[qp] >= 0 or qp in set().union(*map(set, rosters[1:])), 'questionable player only on your card below 0')

if fails:
    print('\n'.join(fails[:20]))
    sys.exit(f'{len(fails)} failed')
print(f'effects: ok ({n_mine} your-card-only and {n_opp} opponent-only effects with the right sign, field shortcut exact, questionable exact)')
