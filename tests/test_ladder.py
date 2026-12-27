"""py tests/test_ladder.py -- build/ladder.py: the expected prize from a payout table by band equals the per-place sum.

  * For made-up tables (single-place bands, long bands, a 1-seat and a 2-seat final) and q from 0 to 1, the by-band
    expected prize, band chances and place CDF match summing the binomial pmf over every place."""
import os
import sys

import numpy as np
from scipy.stats import binom

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'build'))
import ladder as lm  # noqa: E402

fails = []
rng = np.random.default_rng(3)
q = np.r_[0.0, 1.0, 1e-6, 1 - 1e-6, rng.random(300)]
tables = {
    'bands': np.r_[[20000, 10000, 5000, 2437, 2000], [1000] * 5, [250] * 20, [30] * 442],
    'one': np.array([500.0]),
    'two': np.array([900.0, 100.0]),
    'flat': np.full(37, 12.5),
    'random': rng.choice([1, 2, 5, 50, 400], 150),
}
for name, lad in tables.items():
    lad = np.asarray(lad, dtype=float)
    n = len(lad)
    pmf = binom.pmf(np.arange(n)[None, :], n - 1, q[:, None])
    want = pmf @ lad
    got = lm.ev(q, lad)
    if not np.allclose(got, want, rtol=1e-9, atol=1e-9):
        fails.append(f'{name}: ev off by {np.abs(got - want).max():.3g}')
    prize, pb = lm.band_probs(q, lad)
    if not np.allclose(pb.sum(1), 1) or not np.allclose(pb @ prize, want, rtol=1e-9, atol=1e-9):
        fails.append(f'{name}: band chances')
    for k in (0, min(4, n - 1)):
        if not np.allclose(lm.place_cdf(q, n, k), pmf[:, :k + 1].sum(1)):
            fails.append(f'{name}: place cdf at {k}')
    q2 = q[:200].reshape(40, 5)
    if lm.ev(q2, lad).shape != (40, 5) or not np.allclose(lm.ev(q2, lad), want[:200].reshape(40, 5)):
        fails.append(f'{name}: 2-d q')

if fails:
    print('ladder: FAILED\n  ' + '\n  '.join(fails))
    sys.exit(1)
print(f'ladder: ok (expected prize by band = per-place sum on {len(tables)} tables)')
