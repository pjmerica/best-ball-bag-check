"""Expected prize from a payout table when a team's place is Binomial(seats - 1, q): place 1 + the number of the other
seats - 1 teams that beat it, each with chance q. A table pays one amount over each band of places, so the expected
prize is the sum over bands of prize x P(place in band), and each band's chance is a difference of two binomial CDFs.
Exact (the same as summing the binomial pmf over every place), with one CDF per band instead of one pmf per place;
finals_value.py prices up to 992-seat tables over millions of simulated q, where the per-place sum took most of an hour."""
import numpy as np
from scipy.stats import binom


def bands(lad):
    """(prize per band, last place index of each band, 0-based) from a per-place prize array"""
    lad = np.asarray(lad, dtype=float)
    ends = np.flatnonzero(np.r_[lad[1:] != lad[:-1], True])
    return lad[ends], ends


def band_probs(q, lad):
    """(prize per band, chance of each band for each q: shape len(q) x bands), seats = len(lad)"""
    prize, ends = bands(lad)
    cdf = binom.cdf(ends[None, :], len(lad) - 1, np.asarray(q, dtype=float).reshape(-1, 1))
    return prize, np.diff(np.c_[np.zeros(len(cdf)), cdf], axis=1)


def ev(q, lad):
    """expected prize for each q (array of shares of the field above the team), seats = len(lad)"""
    prize, p = band_probs(q, lad)
    return (p @ prize).reshape(np.shape(q))


def place_cdf(q, n, k):
    """P(place <= k + 1) for each q: at most k of the other n - 1 teams above"""
    return binom.cdf(k, n - 1, np.asarray(q, dtype=float))
