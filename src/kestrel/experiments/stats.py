"""Significance statistics for the A/B comparison (feature 007, FR-007), standard-library ``math`` only.

A Wilson score interval per rate, and a two-proportion z-test for the difference, with a small-sample caveat. No
new dependency (Principle X): the normal CDF comes from ``math.erf``. These are pure functions, unit-tested against
known values. The comparison is applied at the overall-arm level on the confirmed (hard-evidence) rate (clarified
2026-10-29); per-family / per-OWASP figures are descriptive, never tested here.

Power (review finding 4): ``required_n_per_arm`` is the runs per arm a two-sided test at level alpha needs to detect
a given difference with the given power (the pooled-variance normal approximation, Fleiss without continuity
correction), ``minimum_detectable_increase`` the smallest rise over a baseline the runs at hand can detect, and
``power_summary`` both for an experiment's own arms, so a reader can tell an indicative result from evidence. The
normal quantile comes from bisection on ``math.erf``: still no new dependency.
"""
from __future__ import annotations

import math

Z_95 = 1.959963984540054   # the two-sided 95% normal quantile
SMALL_SAMPLE_N = 30        # below this per arm, flag the comparison as small-sample
MIN_EXPECTED = 5           # below this expected count, the normal approximation is unsafe
ALPHA = 0.05               # the significance level the comparison and its power use
POWER = 0.8                # the conventional power a comparison is sized for

SMALL_SAMPLE_CAVEAT = ("Small sample: treat this difference as indicative, not conclusive - a few more runs could "
                       "change it.")


def wilson_interval(successes: int, n: int, z: float = Z_95) -> tuple[float, float] | None:
    """The Wilson score confidence interval for a proportion, clamped to [0, 1].

    Returns None when ``n == 0`` (no data), so callers render "no data" rather than a spurious 0%. ``successes == 0``
    over ``n > 0`` is valid data (a 0% rate with a real interval).
    """
    if n <= 0:
        return None
    phat = successes / n
    denom = 1 + z * z / n
    centre = (phat + z * z / (2 * n)) / denom
    half = (z * math.sqrt((phat * (1 - phat) + z * z / (4 * n)) / n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def _normal_cdf(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def normal_quantile(p: float) -> float:
    """The standard normal quantile (the inverse CDF) for 0 < p < 1, by bisection on the CDF."""
    if not 0.0 < p < 1.0:
        raise ValueError(f"a quantile needs 0 < p < 1, not {p}")
    low, high = -12.0, 12.0
    for _ in range(200):   # far below float precision long before the loop ends
        middle = (low + high) / 2
        if _normal_cdf(middle) < p:
            low = middle
        else:
            high = middle
    return (low + high) / 2


def required_n_per_arm(p_a: float, p_b: float, *, alpha: float = ALPHA, power: float = POWER) -> int | None:
    """The runs per arm a two-sided two-proportion z-test at level ``alpha`` needs to detect rates ``p_a`` and
    ``p_b`` with probability ``power``; None when the rates are equal (no difference to detect)."""
    if p_a == p_b:
        return None
    z_alpha = normal_quantile(1 - alpha / 2)
    z_beta = normal_quantile(power)
    p_bar = (p_a + p_b) / 2
    spread = (z_alpha * math.sqrt(2 * p_bar * (1 - p_bar))
              + z_beta * math.sqrt(p_a * (1 - p_a) + p_b * (1 - p_b)))
    return math.ceil(spread ** 2 / (p_a - p_b) ** 2)


def minimum_detectable_change(p_a: float, n: int, *, direction: int, alpha: float = ALPHA,
                              power: float = POWER) -> float | None:
    """The smallest change from the baseline rate ``p_a`` - upward for ``direction`` +1, downward for -1 - that ``n``
    runs per arm detect with probability ``power``; None when there are no runs, or even a change all the way to 100%
    (or 0%) needs more than ``n``. The required runs fall as the change grows, so a bisection finds it."""
    if direction not in (1, -1):
        raise ValueError(f"direction must be 1 (a rise) or -1 (a drop), not {direction}")
    room = 1.0 - p_a if direction > 0 else p_a
    if n <= 0 or room <= 0:
        return None
    if (required_n_per_arm(p_a, p_a + direction * room, alpha=alpha, power=power) or 0) > n:
        return None
    low, high = 0.0, room   # `high` is detectable, `low` (no change) never is
    for _ in range(60):
        middle = (low + high) / 2
        needed = required_n_per_arm(p_a, p_a + direction * middle, alpha=alpha, power=power)
        if needed is not None and needed <= n:
            high = middle
        else:
            low = middle
    return high


def minimum_detectable_increase(p_a: float, n: int, *, alpha: float = ALPHA, power: float = POWER) -> float | None:
    """The smallest rise over ``p_a`` that ``n`` runs per arm detect (see ``minimum_detectable_change``)."""
    return minimum_detectable_change(p_a, n, direction=1, alpha=alpha, power=power)


def minimum_detectable_decrease(p_a: float, n: int, *, alpha: float = ALPHA, power: float = POWER) -> float | None:
    """The smallest drop below ``p_a`` that ``n`` runs per arm detect (see ``minimum_detectable_change``)."""
    return minimum_detectable_change(p_a, n, direction=-1, alpha=alpha, power=power)


def power_summary(s_a: int, n_a: int, s_b: int, n_b: int, *, alpha: float = ALPHA,
                  power: float = POWER) -> dict | None:
    """What a comparison of these two arms can and cannot show: the runs per arm it rests on (the smaller arm's,
    `uneven` when the two differ), the smallest rise and the smallest drop from arm A's confirmed rate that many runs
    detect (the test is two-sided, and the two are not the same size), and the runs per arm the observed difference
    would need. None when an arm has no scored run."""
    if n_a <= 0 or n_b <= 0:
        return None
    p_a, p_b = s_a / n_a, s_b / n_b
    n = min(n_a, n_b)
    return {"alpha": alpha, "power": power, "n_per_arm": n, "uneven": n_a != n_b, "baseline": p_a,
            "observed_diff": p_b - p_a,
            "min_detectable_increase": minimum_detectable_increase(p_a, n, alpha=alpha, power=power),
            "min_detectable_decrease": minimum_detectable_decrease(p_a, n, alpha=alpha, power=power),
            "n_for_observed": required_n_per_arm(p_a, p_b, alpha=alpha, power=power)}


def _is_small_sample(s_a: int, n_a: int, s_b: int, n_b: int) -> bool:
    if min(n_a, n_b) < SMALL_SAMPLE_N:
        return True
    pool = (s_a + s_b) / (n_a + n_b)
    expected = (n_a * pool, n_a * (1 - pool), n_b * pool, n_b * (1 - pool))
    return any(e < MIN_EXPECTED for e in expected)


def two_proportion(s_a: int, n_a: int, s_b: int, n_b: int) -> dict:
    """Two-proportion z-test for the difference p_b - p_a.

    Returns a dict with: diff, z, p_value, significant (p < 0.05, advisory), small_sample, caveat, no_data.
    When either arm has no scored runs the result is ``no_data`` with no z/p (callers render "no data").
    """
    if n_a <= 0 or n_b <= 0:
        return {"diff": None, "z": None, "p_value": None, "significant": False,
                "small_sample": True, "caveat": "No data in at least one arm; no comparison.", "no_data": True}
    p_a, p_b = s_a / n_a, s_b / n_b
    diff = p_b - p_a
    pool = (s_a + s_b) / (n_a + n_b)
    se = math.sqrt(pool * (1 - pool) * (1 / n_a + 1 / n_b))
    if se == 0:
        z, p_value = 0.0, 1.0
    else:
        z = diff / se
        p_value = 2 * (1 - _normal_cdf(abs(z)))
    small = _is_small_sample(s_a, n_a, s_b, n_b)
    return {"diff": diff, "z": z, "p_value": p_value, "significant": p_value < 0.05,
            "small_sample": small, "caveat": SMALL_SAMPLE_CAVEAT if small else None, "no_data": False}
