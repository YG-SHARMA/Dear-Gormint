from __future__ import annotations

import math
from uuid import uuid4

from .models import ImpactEvent, ImpactSeverity, LocationSample, MotionSample


class DetectionConfiguration:
    def __init__(self) -> None:
        self.version = "motorcycle-rule-v0.1"
        self.calibration_duration = 3.0
        self.smoothing_alpha = 0.35
        self.minimum_acceleration_threshold = 6.5
        self.minimum_jerk_threshold = 55.0
        self.acceleration_noise_multiplier = 5.0
        self.jerk_noise_multiplier = 5.0
        self.refractory_period = 0.65
        self.minimum_moving_speed = 1.5
        self.maximum_location_age = 5.0


class ExponentialNoiseEstimate:
    def __init__(self) -> None:
        self.mean = 0.0
        self.variance = 1.0
        self.has_value = False
        self.alpha = 0.015

    @property
    def standard_deviation(self) -> float:
        return math.sqrt(max(self.variance, 0.01))

    def add(self, value: float) -> None:
        if not self.has_value:
            self.mean = value
            self.variance = 1.0
            self.has_value = True
            return
        difference = value - self.mean
        self.mean += self.alpha * difference
        self.variance = (1 - self.alpha) * (
            self.variance + self.alpha * difference * difference
        )


class ImpactDetector:
    def __init__(self, configuration: DetectionConfiguration | None = None) -> None:
        self.configuration = configuration or DetectionConfiguration()
        self.previous_elapsed_time: float | None = None
        self.previous_filtered_acceleration = 0.0
        self.acceleration_noise = ExponentialNoiseEstimate()
        self.jerk_noise = ExponentialNoiseEstimate()
        self.last_event_time = -math.inf

    def process(
        self,
        sample: MotionSample,
        nearest_location: LocationSample | None,
    ) -> ImpactEvent | None:
        if self.previous_elapsed_time is None:
            self.previous_elapsed_time = sample.elapsed_time
            self.previous_filtered_acceleration = sample.vertical_acceleration
            return None

        delta_time = sample.elapsed_time - self.previous_elapsed_time
        self.previous_elapsed_time = sample.elapsed_time

        if delta_time <= 0.002 or delta_time >= 0.1:
            self.previous_filtered_acceleration = sample.vertical_acceleration
            return None

        filtered_acceleration = (
            self.configuration.smoothing_alpha * sample.vertical_acceleration
            + (1 - self.configuration.smoothing_alpha)
            * self.previous_filtered_acceleration
        )
        vertical_jerk = (
            filtered_acceleration - self.previous_filtered_acceleration
        ) / delta_time
        self.previous_filtered_acceleration = filtered_acceleration

        acceleration_magnitude = abs(filtered_acceleration)
        jerk_magnitude = abs(vertical_jerk)
        acceleration_threshold = max(
            self.configuration.minimum_acceleration_threshold,
            self.acceleration_noise.mean
            + self.configuration.acceleration_noise_multiplier
            * self.acceleration_noise.standard_deviation,
        )
        jerk_threshold = max(
            self.configuration.minimum_jerk_threshold,
            self.jerk_noise.mean
            + self.configuration.jerk_noise_multiplier
            * self.jerk_noise.standard_deviation,
        )

        is_calibrating = sample.elapsed_time < self.configuration.calibration_duration
        is_inside_refractory = (
            sample.elapsed_time - self.last_event_time
            < self.configuration.refractory_period
        )
        known_stationary = (
            nearest_location is not None
            and nearest_location.speed_meters_per_second is not None
            and nearest_location.speed_meters_per_second
            < self.configuration.minimum_moving_speed
        )

        candidate = (
            not is_calibrating
            and not is_inside_refractory
            and not known_stationary
            and acceleration_magnitude >= acceleration_threshold
            and jerk_magnitude >= jerk_threshold
        )

        if not candidate:
            likely_baseline = (
                acceleration_magnitude < acceleration_threshold
                and jerk_magnitude < jerk_threshold
            )
            if likely_baseline or is_calibrating:
                self.acceleration_noise.add(acceleration_magnitude)
                self.jerk_noise.add(jerk_magnitude)
            return None

        self.last_event_time = sample.elapsed_time
        acceleration_ratio = acceleration_magnitude / acceleration_threshold
        jerk_ratio = jerk_magnitude / jerk_threshold
        score = min(100, max(1, round(25 * acceleration_ratio + 20 * jerk_ratio)))
        if score < 55:
            severity = ImpactSeverity.MINOR
        elif score < 78:
            severity = ImpactSeverity.MAJOR
        else:
            severity = ImpactSeverity.CATASTROPHIC

        usable_location = None
        if (
            nearest_location is not None
            and abs(sample.elapsed_time - nearest_location.elapsed_time)
            <= self.configuration.maximum_location_age
        ):
            usable_location = nearest_location

        return ImpactEvent(
            id=uuid4(),
            elapsed_time=sample.elapsed_time,
            severity=severity,
            impact_score=score,
            vertical_acceleration=filtered_acceleration,
            vertical_jerk=vertical_jerk,
            latitude=usable_location.latitude if usable_location else None,
            longitude=usable_location.longitude if usable_location else None,
            speed_meters_per_second=(
                usable_location.speed_meters_per_second if usable_location else None
            ),
            detector_version=self.configuration.version,
        )
