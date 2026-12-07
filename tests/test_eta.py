import math

from modern.progressbar import (ETABackend, InstantaneousRateETABackend, EMAETABackend, LinearRegressionETABackend,
                                HoltLinearETABackend, KalmanFilterETABackend, EnsembleETABackend, AutoETABackend)

def drive(backend: ETABackend, rate: float, steps: int, interval: float = 0.1, start: float = 100.0) -> float:
    """Move a bar at a constant rate, feeding the backend a monotonic clock, and return the last time."""
    current = 0
    time = start
    for _ in range(steps):
        current += int(rate * interval)
        backend.update(time, current)
        time += interval
    return time - interval

def test_no_rate_claim_before_any_observation():
    for backend in [InstantaneousRateETABackend(), EMAETABackend(), LinearRegressionETABackend(), HoltLinearETABackend(), KalmanFilterETABackend(), AutoETABackend()]:
        rate = backend.rate()
        assert rate is None or rate >= 0

def test_no_estimate_before_any_observation():
    for backend in [InstantaneousRateETABackend(), EMAETABackend(), LinearRegressionETABackend(), HoltLinearETABackend(), KalmanFilterETABackend(), AutoETABackend()]:
        assert backend.estimate(0, 10) is None

def test_rate_follows_a_constant_progress():
    for backend in [InstantaneousRateETABackend(), EMAETABackend(), LinearRegressionETABackend(), HoltLinearETABackend(), KalmanFilterETABackend(), AutoETABackend()]:
        drive(backend, 50.0, 200)
        rate = backend.rate()
        assert rate is not None
        assert math.isfinite(rate)
        assert rate > 0

def test_estimate_is_the_time_left_at_that_rate():
    backend = InstantaneousRateETABackend()
    drive(backend, 10.0, 100)
    rate = backend.rate()
    assert rate is not None
    estimate = backend.estimate(50, 100)
    assert estimate is not None
    assert estimate >= 0
    assert estimate == 50 / rate or abs(estimate - 50 / rate) < 1e-9

def test_estimate_never_goes_below_zero():
    backend = InstantaneousRateETABackend()
    drive(backend, 10.0, 100)
    assert backend.estimate(200, 100) == 0

def test_auto_answers_on_constant_progress():
    backend = AutoETABackend()
    assert backend.estimate(0, 10) is None
    drive(backend, 50.0, 200)
    estimate = backend.estimate(0, 10)
    assert estimate is not None
    assert estimate >= 0

def test_combined_takes_a_quantile_of_the_usable_estimates():
    combined = EnsembleETABackend.combined
    assert combined([10.0, 20.0], 0.5) == 15.0
    assert combined([10.0, 20.0], 0.0) == 10.0
    assert combined([10.0, 20.0], 1.0) == 20.0
    assert combined([None, 10.0, None], 0.5) == 10.0
    assert combined([None, None], 0.5) is None
    assert combined([], 0.5) is None

def test_combined_clamps_the_quantile():
    combined = EnsembleETABackend.combined
    assert combined([10.0, 20.0], -1.0) == 10.0
    assert combined([10.0, 20.0], 2.0) == 20.0
