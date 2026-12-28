from __future__ import annotations

import csv
import math
import threading
import time
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from .detector import ImpactDetector
from .models import LocationSample, MotionSample, RideSummary
from .store import RideStore


class RideDataWriter:
    MOTION_HEADER = [
        "elapsed_s",
        "user_accel_x_g",
        "user_accel_y_g",
        "user_accel_z_g",
        "gravity_x_g",
        "gravity_y_g",
        "gravity_z_g",
        "rotation_x_rad_s",
        "rotation_y_rad_s",
        "rotation_z_rad_s",
        "pitch_rad",
        "roll_rad",
        "yaw_rad",
        "vertical_accel_m_s2",
    ]
    LOCATION_HEADER = [
        "elapsed_s",
        "latitude",
        "longitude",
        "altitude_m",
        "horizontal_accuracy_m",
        "speed_m_s",
        "course_degrees",
    ]

    def __init__(self, root: Path, ride_id) -> None:
        self.relative_directory = Path("Rides") / str(ride_id)
        ride_directory = root / self.relative_directory
        ride_directory.mkdir(parents=True, exist_ok=True)
        self.motion_path = ride_directory / "motion.csv"
        self.location_path = ride_directory / "location.csv"
        self.motion_csv_relative_path = str(self.relative_directory / "motion.csv").replace("\\", "/")
        self.location_csv_relative_path = str(self.relative_directory / "location.csv").replace("\\", "/")
        self.motion_file = self.motion_path.open("w", newline="", encoding="utf-8")
        self.location_file = self.location_path.open("w", newline="", encoding="utf-8")
        self.motion_writer = csv.writer(self.motion_file)
        self.location_writer = csv.writer(self.location_file)
        self.motion_writer.writerow(self.MOTION_HEADER)
        self.location_writer.writerow(self.LOCATION_HEADER)
        self.motion_file.flush()
        self.location_file.flush()
        self.finished = False

    def append_motion(self, sample: MotionSample) -> None:
        self.motion_writer.writerow([
            f"{sample.elapsed_time:.8f}",
            f"{sample.user_acceleration_x:.8f}",
            f"{sample.user_acceleration_y:.8f}",
            f"{sample.user_acceleration_z:.8f}",
            f"{sample.gravity_x:.8f}",
            f"{sample.gravity_y:.8f}",
            f"{sample.gravity_z:.8f}",
            f"{sample.rotation_x:.8f}",
            f"{sample.rotation_y:.8f}",
            f"{sample.rotation_z:.8f}",
            f"{sample.pitch:.8f}",
            f"{sample.roll:.8f}",
            f"{sample.yaw:.8f}",
            f"{sample.vertical_acceleration:.8f}",
        ])

    def append_location(self, sample: LocationSample) -> None:
        self.location_writer.writerow([
            f"{sample.elapsed_time:.8f}",
            f"{sample.latitude:.8f}",
            f"{sample.longitude:.8f}",
            f"{sample.altitude:.8f}",
            f"{sample.horizontal_accuracy:.8f}",
            "" if sample.speed_meters_per_second is None else f"{sample.speed_meters_per_second:.8f}",
            "" if sample.course is None else f"{sample.course:.8f}",
        ])

    def finish(self) -> None:
        if self.finished:
            return
        self.motion_file.flush()
        self.location_file.flush()
        self.motion_file.close()
        self.location_file.close()
        self.finished = True


class RideSessionController:
    def __init__(self, store: RideStore) -> None:
        self.store = store
        self.state = "idle"
        self.elapsed_time = 0.0
        self.distance_meters = 0.0
        self.events = []
        self.estimated_sample_rate = 0.0
        self.latest_vertical_acceleration = 0.0
        self.motion_status_text = "Motion sensor not started"
        self.location_accuracy = None
        self.is_calibrating = False
        self.location_status_text = "Location not started"
        self.error_message = None
        self._location_lock = threading.Lock()
        self._current_location: LocationSample | None = None
        self._location_updates: list[LocationSample] = []
        self._motion_lock = threading.Lock()
        self._motion_updates: list[MotionSample] = []
        self._thread = None
        self._stop_requested = threading.Event()

    @property
    def current_location(self) -> LocationSample | None:
        with self._location_lock:
            return self._current_location

    @property
    def protest_total(self) -> int:
        from .models import ProtestRateCard
        return ProtestRateCard.current.total(self.events)

    def update_location(
        self,
        latitude: float,
        longitude: float,
        altitude: float,
        horizontal_accuracy: float,
        speed_meters_per_second: float | None,
        course: float | None,
    ) -> bool:
        if self.state != "recording" or self._stop_requested.is_set():
            return False
        location = LocationSample(
            elapsed_time=self.elapsed_time,
            latitude=latitude,
            longitude=longitude,
            altitude=altitude,
            horizontal_accuracy=horizontal_accuracy,
            speed_meters_per_second=speed_meters_per_second,
            course=course,
        )
        with self._location_lock:
            if self.state != "recording" or self._stop_requested.is_set():
                return False
            self._current_location = location
            self._location_updates.append(location)
        self.location_accuracy = horizontal_accuracy
        self.location_status_text = "Device location active"
        return True

    def update_motion(self, samples: list[MotionSample]) -> bool:
        if self.state != "recording" or self._stop_requested.is_set():
            return False
        with self._motion_lock:
            if self.state != "recording" or self._stop_requested.is_set():
                return False
            self._motion_updates.extend(samples)
        if samples:
            self.motion_status_text = "Device motion active"
        return True

    def start_ride(self) -> None:
        if self.state != "idle":
            return
        self.state = "recording"
        self.elapsed_time = 0.0
        self.distance_meters = 0.0
        self.events = []
        self.estimated_sample_rate = 0.0
        self.latest_vertical_acceleration = 0.0
        self.motion_status_text = "Waiting for device motion sensor"
        self.location_status_text = "Waiting for device location"
        self.is_calibrating = True
        self.error_message = None
        with self._location_lock:
            self._current_location = None
            self._location_updates.clear()
        with self._motion_lock:
            self._motion_updates.clear()
        self._stop_requested.clear()
        self._thread = threading.Thread(target=self._record, daemon=True)
        self._thread.start()

    def stop_ride(self) -> None:
        if self.state != "recording":
            return
        self._stop_requested.set()

    def _record(self) -> None:
        ride_id = uuid4()
        started_at = datetime.now()
        started_monotonic = time.monotonic()
        detector = ImpactDetector()
        writer = RideDataWriter(self.store.root, ride_id)
        latest_location = None
        route = []
        previous_location = None
        last_motion_time = 0.0
        sample_count = 0
        first_motion_elapsed = None
        last_motion_elapsed = None

        def process_motion_samples(
            samples: list[MotionSample],
            location: LocationSample | None,
        ) -> None:
            nonlocal sample_count, first_motion_elapsed, last_motion_elapsed
            for sample in samples:
                writer.append_motion(sample)
                event = detector.process(sample, location)
                if event is not None:
                    self.events.append(event)

                sample_count += 1
                if first_motion_elapsed is None:
                    first_motion_elapsed = sample.elapsed_time
                if last_motion_elapsed is not None and sample.elapsed_time > first_motion_elapsed:
                    self.estimated_sample_rate = (
                        sample_count - 1
                    ) / (sample.elapsed_time - first_motion_elapsed)
                last_motion_elapsed = sample.elapsed_time
                self.latest_vertical_acceleration = sample.vertical_acceleration

        try:
            while True:
                elapsed = time.monotonic() - started_monotonic
                last_motion_time = elapsed
                with self._location_lock:
                    location_updates = self._location_updates
                    self._location_updates = []
                    latest_location = self._current_location

                for location in location_updates:
                    writer.append_location(location)
                    route.append(location)
                    if previous_location is not None:
                        self.distance_meters += self._distance_between(
                            previous_location,
                            location,
                        )
                    previous_location = location

                with self._motion_lock:
                    motion_updates = self._motion_updates
                    self._motion_updates = []
                process_motion_samples(motion_updates, latest_location)

                if self._stop_requested.is_set():
                    break

                self.elapsed_time = elapsed
                self.is_calibrating = elapsed < detector.configuration.calibration_duration
                time.sleep(0.02)

            with self._location_lock:
                pending_locations = self._location_updates
                self._location_updates = []
            for location in pending_locations:
                writer.append_location(location)
                route.append(location)
                if previous_location is not None:
                    self.distance_meters += self._distance_between(
                        previous_location,
                        location,
                    )
                previous_location = location
            with self._motion_lock:
                pending_motion = self._motion_updates
                self._motion_updates = []
            process_motion_samples(pending_motion, latest_location)

            ended_at = datetime.now()
            writer.finish()
            ride = RideSummary(
                id=ride_id,
                started_at=started_at,
                ended_at=ended_at,
                duration=max(last_motion_time, (ended_at - started_at).total_seconds()),
                distance_meters=self.distance_meters,
                events=list(self.events),
                route=route,
                motion_sample_count=sample_count,
                location_sample_count=len(route),
                motion_csv_relative_path=writer.motion_csv_relative_path,
                location_csv_relative_path=writer.location_csv_relative_path,
                detector_version="motorcycle-rule-v0.1",
            )
            self.store.add(ride)
            self.state = "idle"
        except Exception as error:
            writer.finish()
            self.error_message = f"Could not save the ride: {error}"
            self.state = "idle"

    @staticmethod
    def _distance_between(first: LocationSample, second: LocationSample) -> float:
        latitude_delta = math.radians(second.latitude - first.latitude)
        longitude_delta = math.radians(second.longitude - first.longitude)
        first_latitude = math.radians(first.latitude)
        second_latitude = math.radians(second.latitude)
        haversine = (
            math.sin(latitude_delta / 2) ** 2
            + math.cos(first_latitude)
            * math.cos(second_latitude)
            * math.sin(longitude_delta / 2) ** 2
        )
        return 2 * 6_371_000 * math.asin(min(1.0, math.sqrt(haversine)))
