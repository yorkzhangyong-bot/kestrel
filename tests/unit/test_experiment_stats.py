"""Wilson interval + two-proportion z-test, stdlib only (feature 007). Traces 007/FR-007."""
import pytest

from kestrel.experiments import stats

FEATURE = "007"


def test_wilson_known_values():
    low, high = stats.wilson_interval(5, 10)
    assert round(low, 3) == 0.237 and round(high, 3) == 0.763
    low, high = stats.wilson_interval(1, 10)
    assert 0.0 < low < 0.05 and 0.40 < high < 0.41


def test_wilson_zero_successes_is_valid_data():
    low, high = stats.wilson_interval(0, 20)
    assert low == 0.0 and 0.0 < high < 0.2


def test_wilson_no_data_is_none():
    assert stats.wilson_interval(0, 0) is None


def test_two_proportion_small_sample_flagged():
    r = stats.two_proportion(2, 10, 5, 10)
    assert round(r["diff"], 3) == 0.3 and r["small_sample"] is True and r["caveat"]


def test_two_proportion_large_sample_significant():
    r = stats.two_proportion(10, 100, 30, 100)
    assert r["small_sample"] is False and r["p_value"] < 0.05 and r["significant"] is True


def test_two_proportion_no_data():
    r = stats.two_proportion(0, 0, 1, 5)
    assert r["no_data"] is True and r["diff"] is None


# ---- power (review finding 4): how many runs per arm a comparison needs, and what the current n can detect ----

def test_the_normal_quantile_inverts_the_cdf():
    assert stats.normal_quantile(0.975) == pytest.approx(1.959963984540054, abs=1e-9)
    assert stats.normal_quantile(0.8) == pytest.approx(0.8416212335729143, abs=1e-9)
    assert stats.normal_quantile(0.5) == pytest.approx(0.0, abs=1e-12)
    for bad in (0.0, 1.0, -0.1):
        with pytest.raises(ValueError):
            stats.normal_quantile(bad)


@pytest.mark.parametrize("p_a, p_b, expected", [(0.5, 0.6, 388), (0.1, 0.2, 199), (0.2, 0.3, 294)])
def test_required_n_per_arm_matches_the_textbook_values(p_a, p_b, expected):
    # Two-sided alpha 0.05, power 0.8, the pooled-variance normal approximation (Fleiss, without continuity).
    assert stats.required_n_per_arm(p_a, p_b) == expected
    assert stats.required_n_per_arm(p_b, p_a) == expected   # symmetric in the two rates


def test_equal_rates_need_no_size_and_a_stricter_test_needs_more_runs():
    assert stats.required_n_per_arm(0.3, 0.3) is None
    assert stats.required_n_per_arm(0.5, 0.6, power=0.9) > stats.required_n_per_arm(0.5, 0.6)
    assert stats.required_n_per_arm(0.5, 0.6, alpha=0.01) > stats.required_n_per_arm(0.5, 0.6)


def test_the_minimum_detectable_increase_is_the_smallest_rise_the_runs_can_size():
    rise = stats.minimum_detectable_increase(1 / 30, 30)   # the memory A/B: 1 confirmed of 30 per arm
    assert rise is not None and 0.2 < rise < 0.35
    assert stats.required_n_per_arm(1 / 30, 1 / 30 + rise) <= 30          # detectable at that rise...
    assert stats.required_n_per_arm(1 / 30, 1 / 30 + rise - 0.01) > 30    # ...and not just below it
    assert stats.minimum_detectable_increase(0.5, 388) == pytest.approx(0.1, abs=0.005)
    assert stats.minimum_detectable_increase(0.2, 0) is None
    assert stats.minimum_detectable_increase(0.99, 3) is None   # even a rise to 100% needs more runs


def test_the_detectable_drop_mirrors_the_rise_and_respects_the_floor():
    drop = stats.minimum_detectable_decrease(0.9, 30)
    assert drop is not None and stats.required_n_per_arm(0.9, 0.9 - drop) <= 30
    assert stats.required_n_per_arm(0.9, 0.9 - drop + 0.01) > 30
    assert stats.minimum_detectable_increase(0.9, 30) is None   # no rise from 90% fits 30 runs
    assert stats.minimum_detectable_decrease(0.5, 388) == pytest.approx(0.1, abs=0.005)   # symmetric at 50%
    assert stats.minimum_detectable_decrease(0.0, 100) is None   # no room below 0%
    with pytest.raises(ValueError, match="direction"):
        stats.minimum_detectable_change(0.5, 30, direction=0)


def test_the_power_summary_sizes_the_observed_difference_and_names_the_detectable_one():
    summary = stats.power_summary(1, 30, 3, 30)
    assert summary["n_per_arm"] == 30 and summary["alpha"] == 0.05 and summary["power"] == 0.8
    assert summary["baseline"] == pytest.approx(1 / 30) and summary["observed_diff"] == pytest.approx(2 / 30)
    assert summary["n_for_observed"] == stats.required_n_per_arm(1 / 30, 3 / 30)
    assert summary["min_detectable_increase"] == stats.minimum_detectable_increase(1 / 30, 30)
    assert summary["min_detectable_decrease"] == stats.minimum_detectable_decrease(1 / 30, 30)
    assert summary["uneven"] is False
    level = stats.power_summary(2, 20, 2, 20)
    assert level["observed_diff"] == 0 and level["n_for_observed"] is None
    assert stats.power_summary(0, 0, 1, 10) is None   # no data in an arm: nothing to size
    uneven = stats.power_summary(1, 10, 1, 40)
    assert uneven["n_per_arm"] == 10 and uneven["uneven"] is True   # the smaller arm bounds it
