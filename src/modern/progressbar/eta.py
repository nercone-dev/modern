import math
from typing import List, Optional

class RateSample:
    """One observation of a bar: its count at a moment of a monotonic clock."""

    def __init__(self, time: float, current: int) -> None:
        self.time = time
        self.current = current

class ETAPrediction:
    """A prediction made at one moment: where each backend expected the bar to be, and by when."""

    def __init__(self, time: float, target: int, estimates: List[Optional[float]]) -> None:
        self.time = time
        self.target = target
        self.estimates = estimates

class ETABackend:
    """A rate estimator: it watches a bar move and answers how fast it goes.

    update is called with the time and the count at each progress of the bar.
    rate is the estimated rate in items per second, or None until enough has been seen.
    estimate is the seconds left for the items after current, or None without a usable rate.
    """

    def update(self, time: float, current: int) -> None:
        raise NotImplementedError

    def rate(self) -> Optional[float]:
        raise NotImplementedError

    def estimate(self, current: int, total: int) -> Optional[float]:
        rate = self.rate()
        if rate is None or not math.isfinite(rate) or rate <= 0:
            return None
        return max(0.0, (total - current) / rate)

class InstantaneousRateETABackend(ETABackend):
    """The rate of the last interval that was long enough to measure."""

    def __init__(self, minimum_interval: float = 0.05) -> None:
        self.minimum_interval = minimum_interval
        self.anchor: Optional[RateSample] = None
        self.measured: Optional[float] = None

    def update(self, time: float, current: int) -> None:
        sample = RateSample(time, current)
        if self.anchor is None:
            self.anchor = sample
            return

        interval = sample.time - self.anchor.time
        if interval <= 0 or interval < self.minimum_interval:
            return

        self.measured = (sample.current - self.anchor.current) / interval
        self.anchor = sample

    def rate(self) -> Optional[float]:
        return self.measured

class EMAETABackend(ETABackend):
    """The rate of an exponentially moving average of the measured intervals."""

    def __init__(self, half_life: float = 2.0, minimum_interval: float = 0.05) -> None:
        self.half_life = half_life
        self.minimum_interval = minimum_interval
        self.anchor: Optional[RateSample] = None
        self.smoothed: Optional[float] = None

    def update(self, time: float, current: int) -> None:
        sample = RateSample(time, current)
        if self.anchor is None:
            self.anchor = sample
            return

        interval = sample.time - self.anchor.time
        if interval <= 0 or interval < self.minimum_interval:
            return

        measured = (sample.current - self.anchor.current) / interval
        self.anchor = sample

        if self.smoothed is None or self.half_life <= 0:
            self.smoothed = measured
            return

        weight = 1 - 0.5 ** (interval / self.half_life)
        self.smoothed = weight * measured + (1 - weight) * self.smoothed

    def rate(self) -> Optional[float]:
        return self.smoothed

class LinearRegressionETABackend(ETABackend):
    """The slope of a least-squares line through the recent samples."""

    def __init__(self, window: float = 2.0, minimum_samples: int = 16, maximum_samples: int = 128, minimum_interval: float = 0.05) -> None:
        self.window = window
        self.minimum_samples = minimum_samples
        self.maximum_samples = maximum_samples
        self.minimum_interval = minimum_interval
        self.samples: List[RateSample] = []

    def update(self, time: float, current: int) -> None:
        if self.samples:
            interval = time - self.samples[-1].time
            if interval <= 0 or interval < self.minimum_interval:
                return

        self.samples.append(RateSample(time, current))

        horizon = time - self.window
        while len(self.samples) > self.minimum_samples and self.samples[0].time < horizon:
            self.samples.pop(0)
        while len(self.samples) > self.maximum_samples:
            self.samples.pop(0)

    def rate(self) -> Optional[float]:
        if len(self.samples) < 2:
            return None

        mean_time = sum(sample.time for sample in self.samples) / len(self.samples)
        mean_current = sum(sample.current for sample in self.samples) / len(self.samples)

        covariance = sum((sample.time - mean_time) * (sample.current - mean_current) for sample in self.samples)
        variance = sum((sample.time - mean_time) ** 2 for sample in self.samples)
        if variance == 0:
            return None

        return covariance / variance

class HoltLinearETABackend(ETABackend):
    """Holt's linear trend method: a level and a trend, both smoothed over time."""

    def __init__(self, level_half_life: float = 0.01, trend_half_life: float = 1.0, minimum_interval: float = 0.05) -> None:
        self.level_half_life = level_half_life
        self.trend_half_life = trend_half_life
        self.minimum_interval = minimum_interval
        self.level: Optional[float] = None
        self.trend: Optional[float] = None
        self.started: Optional[float] = None
        self.previous_time: Optional[float] = None

    def update(self, time: float, current: int) -> None:
        if self.level is None or self.trend is None or self.started is None or self.previous_time is None:
            self.level = float(current)
            self.trend = 0.0
            self.started = time
            self.previous_time = time
            return

        interval = time - self.previous_time
        if interval <= 0 or interval < self.minimum_interval:
            return
        self.previous_time = time

        level_weight = 1 - math.pow(0.5, interval / self.level_half_life) if self.level_half_life > 0 else 1.0
        trend_weight = 1 - math.pow(0.5, interval / self.trend_half_life) if self.trend_half_life > 0 else 1.0

        previous_level = self.level
        forecast = self.level + self.trend * interval
        self.level = level_weight * current + (1 - level_weight) * forecast
        self.trend = trend_weight * ((self.level - previous_level) / interval) + (1 - trend_weight) * self.trend

    def rate(self) -> Optional[float]:
        if self.trend is None or self.started is None or self.previous_time is None:
            return None
        if self.trend_half_life <= 0:
            return self.trend

        settled = 1 - 0.5 ** ((self.previous_time - self.started) / self.trend_half_life)
        if settled <= 0:
            return None
        return self.trend / settled

class KalmanFilterETABackend(ETABackend):
    """A constant-velocity Kalman filter over the count, with the rate as its velocity."""

    def __init__(self, drift: float = 0.15, jitter: float = 0.5, minimum_interval: float = 0.05) -> None:
        self.drift = drift
        self.jitter = jitter
        self.minimum_interval = minimum_interval
        self.first: Optional[RateSample] = None
        self.position: Optional[float] = None
        self.velocity = 0.0
        self.previous_time: Optional[float] = None
        self.position_variance = 0.0
        self.cross_variance = 0.0
        self.velocity_variance = 0.0

    def reset(self, time: float, current: int) -> None:
        self.first = RateSample(time, current)
        self.position = float(current)
        self.velocity = 0.0
        self.previous_time = time
        self.position_variance = 0.0
        self.cross_variance = 0.0
        self.velocity_variance = 0.0

    def seed(self, current: int) -> None:
        if self.first is None or self.previous_time is None:
            return

        elapsed = self.previous_time - self.first.time
        if elapsed <= 0:
            return

        velocity = (current - self.first.current) / elapsed
        if velocity <= 0:
            return

        self.position = float(current)
        self.velocity = velocity
        self.position_variance = (self.jitter * velocity) ** 2
        self.cross_variance = 0.0
        self.velocity_variance = (self.drift * velocity) ** 2

    def update(self, time: float, current: int) -> None:
        if self.position is None or self.previous_time is None or not math.isfinite(self.position) or not math.isfinite(self.velocity):
            self.reset(time, current)
            return

        interval = time - self.previous_time
        if interval <= 0 or interval < self.minimum_interval:
            return
        self.previous_time = time

        if self.velocity <= 0:
            self.seed(current)
            return

        process_variance = (self.drift * self.velocity) ** 2
        measurement_variance = (self.jitter * self.velocity) ** 2

        predicted_position = self.position + self.velocity * interval
        predicted_velocity = self.velocity

        predicted_position_variance = self.position_variance + 2 * interval * self.cross_variance + interval * interval * self.velocity_variance + process_variance * interval ** 3 / 3
        predicted_cross_variance = self.cross_variance + interval * self.velocity_variance + process_variance * interval ** 2 / 2
        predicted_velocity_variance = self.velocity_variance + process_variance * interval

        innovation = current - predicted_position
        innovation_variance = predicted_position_variance + measurement_variance
        if innovation_variance <= 0:
            self.position = predicted_position
            self.velocity = predicted_velocity
            self.position_variance = predicted_position_variance
            self.cross_variance = predicted_cross_variance
            self.velocity_variance = predicted_velocity_variance
            return

        position_gain = predicted_position_variance / innovation_variance
        velocity_gain = predicted_cross_variance / innovation_variance

        self.position = predicted_position + position_gain * innovation
        self.velocity = predicted_velocity + velocity_gain * innovation

        self.position_variance = (1 - position_gain) * predicted_position_variance
        self.cross_variance = (1 - position_gain) * predicted_cross_variance
        self.velocity_variance = predicted_velocity_variance - velocity_gain * predicted_cross_variance

    def rate(self) -> Optional[float]:
        return self.velocity

class EnsembleETABackend(ETABackend):
    """Several backends together, answered at one quantile of their estimates."""

    def __init__(self, backends: Optional[List[ETABackend]] = None, quantile: float = 0.5) -> None:
        self.backends = backends or [LinearRegressionETABackend(), EMAETABackend(), HoltLinearETABackend(), KalmanFilterETABackend()]
        self.quantile = quantile

    def update(self, time: float, current: int) -> None:
        for backend in self.backends:
            backend.update(time, current)

    def estimate(self, current: int, total: int) -> Optional[float]:
        return EnsembleETABackend.combined([backend.estimate(current, total) for backend in self.backends], self.quantile)

    def rate(self) -> Optional[float]:
        return EnsembleETABackend.combined([backend.rate() for backend in self.backends], self.quantile)

    @staticmethod
    def combined(estimates: List[Optional[float]], quantile: float = 0.5) -> Optional[float]:
        """The quantile of the estimates that are usable, linearly interpolated between the neighbours."""
        values = sorted(estimate for estimate in estimates if estimate is not None and math.isfinite(estimate))
        if not values:
            return None

        position = min(max(quantile, 0.0), 1.0) * (len(values) - 1)
        lower = math.floor(position)
        upper = min(lower + 1, len(values) - 1)
        return values[lower] * (1 - (position - lower)) + values[upper] * (position - lower)

class AutoETABackend(ETABackend):
    """Backends that learn which of them predicts best and follow it.

    Each update, every backend is asked where the bar will be after horizon seconds; when the bar
    actually reaches that point, each backend is scored on how far off its estimate was. The
    backend with the smallest average error, once it is clearly better than the current leader,
    takes over the answers. Until then, and when the leader has nothing to say, the ensemble of
    all of them answers.
    """

    def __init__(self, backends: Optional[List[ETABackend]] = None, horizon: float = 5.0, patience: float = 4.0, decay: float = 0.9, hysteresis: float = 0.25) -> None:
        self.backends = backends or [InstantaneousRateETABackend(), EMAETABackend(), LinearRegressionETABackend(), HoltLinearETABackend(), KalmanFilterETABackend()]
        self.horizon = horizon
        self.patience = patience
        self.decay = decay
        self.hysteresis = hysteresis
        self.errors = [0.0] * len(self.backends)
        self.counts = [0.0] * len(self.backends)
        self.pending: Optional[ETAPrediction] = None
        self.leader: Optional[int] = None

    def target(self, current: int) -> Optional[int]:
        """The count the bar is expected to reach horizon seconds from now, by the ensemble."""
        pace = EnsembleETABackend.combined([backend.estimate(current, current + 1) for backend in self.backends])
        if pace is None or pace <= 0:
            return None
        return current + max(1, round(self.horizon / pace))

    def score(self, time: float, current: int) -> None:
        """Settle the pending prediction when the bar reaches its target, and forget it when it never does."""
        if self.pending is None:
            return

        if current < self.pending.target:
            if time - self.pending.time > self.horizon * self.patience:
                self.pending = None
            return

        elapsed = time - self.pending.time
        for index, estimate in enumerate(self.pending.estimates):
            if estimate is None:
                continue
            self.errors[index] = self.decay * self.errors[index] + abs(estimate - elapsed)
            self.counts[index] = self.decay * self.counts[index] + 1
        self.pending = None

    def elect(self) -> None:
        """Make the backend with the smallest average error the leader, when it is clearly better."""
        scored = [index for index in range(len(self.backends)) if self.counts[index] > 0]
        if not scored:
            return

        best = min(scored, key=lambda index: self.errors[index] / self.counts[index])
        if self.leader is None or self.leader not in scored:
            self.leader = best
        elif best != self.leader and self.errors[best] / self.counts[best] < (self.errors[self.leader] / self.counts[self.leader]) * (1 - self.hysteresis):
            self.leader = best

    def update(self, time: float, current: int) -> None:
        self.score(time, current)

        for backend in self.backends:
            backend.update(time, current)

        if self.pending is None:
            target = self.target(current)
            if target is not None:
                self.pending = ETAPrediction(time, target, [backend.estimate(current, target) for backend in self.backends])

        self.elect()

    def estimate(self, current: int, total: int) -> Optional[float]:
        if self.leader is not None:
            estimate = self.backends[self.leader].estimate(current, total)
            if estimate is not None and math.isfinite(estimate):
                return estimate
        return EnsembleETABackend.combined([backend.estimate(current, total) for backend in self.backends])

    def rate(self) -> Optional[float]:
        if self.leader is not None:
            rate = self.backends[self.leader].rate()
            if rate is not None and math.isfinite(rate):
                return rate
        return EnsembleETABackend.combined([backend.rate() for backend in self.backends])