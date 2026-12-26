"""Clopper-Pearson upper bounds and the stratified (weighted) false-pass estimate (plan sections 5 and 8)."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import comb


def binom_cdf(x: int, n: int, p: float) -> float:
    """P(X <= x) for X ~ Binomial(n, p)."""
    return sum(comb(n, k) * p**k * (1 - p) ** (n - k) for k in range(x + 1))


def cp_upper(x: int, n: int, confidence: float = 0.95) -> float:
    """One-sided Clopper-Pearson upper bound: the p at which P(X <= x) = 1 - confidence (bisection)."""
    if not 0 <= x <= n or n <= 0:
        raise ValueError(f"need 0 <= x <= n and n > 0, got x={x}, n={n}")
    if x == n:
        return 1.0
    alpha = 1 - confidence
    lo, hi = 0.0, 1.0
    for _ in range(100):  # binom_cdf falls as p rises; 100 halvings is far below float precision
        mid = (lo + hi) / 2
        if binom_cdf(x, n, mid) > alpha:
            lo = mid
        else:
            hi = mid
    return hi


@dataclass(frozen=True)
class Stratum:
    name: str
    population: int  # N_h: judge-yes items of this stratum in the sampled runs
    sampled: int     # n_h
    false: int       # x_h: counted false passes (definite plus unsure)


def weighted_rate(strata: list[Stratum]) -> Fraction | None:
    """p = sum(N_h * x_h / n_h) / sum(N_h), exactly. None when a populated stratum was not sampled."""
    total = sum(s.population for s in strata)
    if total == 0 or any(s.population and not s.sampled for s in strata):
        return None
    return sum((Fraction(s.population * s.false, s.sampled) for s in strata if s.population), Fraction(0)) / total
