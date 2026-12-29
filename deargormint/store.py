from __future__ import annotations

import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from uuid import UUID

from .models import (
    ImpactEvent,
    ImpactSeverity,
    LocationSample,
    RideSummary,
)


def _iso(value: datetime) -> str:
    return value.isoformat(timespec="seconds")


def _datetime(value: str) -> datetime:
    return datetime.fromisoformat(value)


class RideStore:
    def __init__(self, root: Path | None = None) -> None:
        if root is None:
            configured_root = os.getenv("DEARGORMINT_DATA_DIR")
            if configured_root:
                root = Path(configured_root)
            else:
                root = Path(
                    os.getenv("LOCALAPPDATA", Path.home() / "AppData" / "Local")
                )
                root = root / "DearGormint"
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.rides: list[RideSummary] = []
        self.persistence_error: str | None = None
        self.load()

    @property
    def total_claimed(self) -> int:
        return sum(ride.protest_total for ride in self.rides)

    @property
    def total_events(self) -> int:
        return sum(len(ride.events) for ride in self.rides)

    def add(self, ride: RideSummary) -> None:
        self.rides.insert(0, ride)
        self.save()

    def delete(self, ride: RideSummary) -> None:
        self.rides = [item for item in self.rides if item.id != ride.id]
        ride_directory = self.root / "Rides" / str(ride.id)
        if ride_directory.exists():
            shutil.rmtree(ride_directory)
        self.save()

    def file_path(self, relative_path: str) -> Path | None:
        path = self.root / relative_path
        return path if path.exists() else None

    def load(self) -> None:
        path = self.root / "rides.json"
        if not path.exists():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            rides = [self._ride_from_dict(item) for item in data]
            self.rides = sorted(rides, key=lambda ride: ride.started_at, reverse=True)
        except Exception as error:
            self.persistence_error = f"Could not load ride history: {error}"

    def save(self) -> None:
        path = self.root / "rides.json"
        try:
            path.write_text(
                json.dumps(
                    [self._ride_to_dict(ride) for ride in self.rides],
                    ensure_ascii=False,
                    indent=2,
                    sort_keys=True,
                ),
                encoding="utf-8",
            )
            self.persistence_error = None
        except Exception as error:
            self.persistence_error = f"Could not save ride history: {error}"

    def _ride_to_dict(self, ride: RideSummary) -> dict:
        return {
            "id": str(ride.id),
            "startedAt": _iso(ride.started_at),
            "endedAt": _iso(ride.ended_at),
            "duration": ride.duration,
            "distanceMeters": ride.distance_meters,
            "events": [
                {
                    "id": str(event.id),
                    "elapsedTime": event.elapsed_time,
                    "severity": event.severity.value,
                    "impactScore": event.impact_score,
                    "verticalAcceleration": event.vertical_acceleration,
                    "verticalJerk": event.vertical_jerk,
                    "latitude": event.latitude,
                    "longitude": event.longitude,
                    "speedMetersPerSecond": event.speed_meters_per_second,
                    "detectorVersion": event.detector_version,
                }
                for event in ride.events
            ],
            "route": [
                {
                    "elapsedTime": location.elapsed_time,
                    "latitude": location.latitude,
                    "longitude": location.longitude,
                    "altitude": location.altitude,
                    "horizontalAccuracy": location.horizontal_accuracy,
                    "speedMetersPerSecond": location.speed_meters_per_second,
                    "course": location.course,
                }
                for location in ride.route
            ],
            "motionSampleCount": ride.motion_sample_count,
            "locationSampleCount": ride.location_sample_count,
            "motionCSVRelativePath": ride.motion_csv_relative_path,
            "locationCSVRelativePath": ride.location_csv_relative_path,
            "detectorVersion": ride.detector_version,
        }

    def _ride_from_dict(self, data: dict) -> RideSummary:
        events = [
            ImpactEvent(
                id=UUID(item["id"]),
                elapsed_time=item["elapsedTime"],
                severity=ImpactSeverity(item["severity"]),
                impact_score=item["impactScore"],
                vertical_acceleration=item["verticalAcceleration"],
                vertical_jerk=item["verticalJerk"],
                latitude=item.get("latitude"),
                longitude=item.get("longitude"),
                speed_meters_per_second=item.get("speedMetersPerSecond"),
                detector_version=item["detectorVersion"],
            )
            for item in data["events"]
        ]
        route = [
            LocationSample(
                elapsed_time=item["elapsedTime"],
                latitude=item["latitude"],
                longitude=item["longitude"],
                altitude=item["altitude"],
                horizontal_accuracy=item["horizontalAccuracy"],
                speed_meters_per_second=item.get("speedMetersPerSecond"),
                course=item.get("course"),
            )
            for item in data.get("route", [])
        ]
        return RideSummary(
            id=UUID(data["id"]),
            started_at=_datetime(data["startedAt"]),
            ended_at=_datetime(data["endedAt"]),
            duration=data["duration"],
            distance_meters=data["distanceMeters"],
            events=events,
            route=route,
            motion_sample_count=data.get("motionSampleCount", 0),
            location_sample_count=data.get("locationSampleCount", 0),
            motion_csv_relative_path=data.get("motionCSVRelativePath", ""),
            location_csv_relative_path=data.get("locationCSVRelativePath", ""),
            detector_version=data.get("detectorVersion", "motorcycle-rule-v0.1"),
        )
