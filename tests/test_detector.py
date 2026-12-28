import unittest

from deargormint.detector import ImpactDetector
from deargormint.models import (
    ImpactSeverity,
    LocationSample,
    MotionSample,
    ProtestRateCard,
)


def moving(elapsed: float) -> LocationSample:
    return LocationSample(
        elapsed_time=elapsed,
        latitude=12.9716,
        longitude=77.5946,
        altitude=900,
        horizontal_accuracy=5,
        speed_meters_per_second=8,
        course=0,
    )


def stationary(elapsed: float) -> LocationSample:
    location = moving(elapsed)
    location.speed_meters_per_second = 0
    return location


def motion(elapsed: float, vertical_acceleration: float) -> MotionSample:
    return MotionSample(
        elapsed_time=elapsed,
        user_acceleration_x=0,
        user_acceleration_y=0,
        user_acceleration_z=0,
        gravity_x=0,
        gravity_y=0,
        gravity_z=-1,
        rotation_x=0,
        rotation_y=0,
        rotation_z=0,
        pitch=0,
        roll=0,
        yaw=0,
        vertical_acceleration=vertical_acceleration,
    )


class ImpactDetectorTests(unittest.TestCase):
    def test_detects_sharp_moving_impact(self):
        detector = ImpactDetector()
        detected = None

        for index in range(400):
            elapsed = index / 100
            detector.process(
                motion(elapsed, 0.18 if index % 2 == 0 else -0.18),
                moving(elapsed),
            )

        for index, value in enumerate((0.2, 24.0, -20.0, 2.0)):
            detected = detected or detector.process(
                motion(4.0 + index / 100, value),
                moving(4.0 + index / 100),
            )

        self.assertIsNotNone(detected)
        self.assertGreaterEqual(detected.impact_score, 1)
        self.assertEqual(detected.detector_version, "motorcycle-rule-v0.1")

    def test_suppresses_known_stationary_impact(self):
        detector = ImpactDetector()
        detected = None

        for index in range(400):
            elapsed = index / 100
            detector.process(motion(elapsed, 0.1), stationary(elapsed))

        for index, value in enumerate((0.0, 24.0, -20.0)):
            detected = detected or detector.process(
                motion(4.0 + index / 100, value),
                stationary(4.0 + index / 100),
            )

        self.assertIsNone(detected)

    def test_rate_card(self):
        detector = ImpactDetector()
        result = None
        for index in range(400):
            detector.process(motion(index / 100, 0.1), moving(index / 100))
        for index, value in enumerate((24.0, -20.0)):
            result = detector.process(
                motion(4.0 + index / 100, value),
                moving(4.0 + index / 100),
            )
            if result:
                break
        self.assertIsNotNone(result)
        total = ProtestRateCard.current.total([result])
        self.assertGreaterEqual(total, 10)


if __name__ == "__main__":
    unittest.main()
