from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional
from uuid import UUID, uuid4


class ImpactSeverity(str, Enum):
    MINOR = "minor"
    MAJOR = "major"
    CATASTROPHIC = "catastrophic"

    @property
    def title(self) -> str:
        return {
            ImpactSeverity.MINOR: "Minor",
            ImpactSeverity.MAJOR: "Major",
            ImpactSeverity.CATASTROPHIC: "Severe",
        }[self]


@dataclass
class MotionSample:
    elapsed_time: float
    user_acceleration_x: float
    user_acceleration_y: float
    user_acceleration_z: float
    gravity_x: float
    gravity_y: float
    gravity_z: float
    rotation_x: float
    rotation_y: float
    rotation_z: float
    pitch: float
    roll: float
    yaw: float
    vertical_acceleration: float


@dataclass
class LocationSample:
    elapsed_time: float
    latitude: float
    longitude: float
    altitude: float
    horizontal_accuracy: float
    speed_meters_per_second: Optional[float] = None
    course: Optional[float] = None


@dataclass
class ImpactEvent:
    id: UUID
    elapsed_time: float
    severity: ImpactSeverity
    impact_score: int
    vertical_acceleration: float
    vertical_jerk: float
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    speed_meters_per_second: Optional[float] = None
    detector_version: str = "motorcycle-rule-v0.1"


@dataclass
class RideSummary:
    id: UUID
    started_at: datetime
    ended_at: datetime
    duration: float
    distance_meters: float
    events: list[ImpactEvent] = field(default_factory=list)
    route: list[LocationSample] = field(default_factory=list)
    motion_sample_count: int = 0
    location_sample_count: int = 0
    motion_csv_relative_path: str = ""
    location_csv_relative_path: str = ""
    detector_version: str = "motorcycle-rule-v0.1"

    @property
    def protest_total(self) -> int:
        return ProtestRateCard.current.total(self.events)

    @property
    def minor_count(self) -> int:
        return sum(event.severity == ImpactSeverity.MINOR for event in self.events)

    @property
    def major_count(self) -> int:
        return sum(event.severity == ImpactSeverity.MAJOR for event in self.events)

    @property
    def catastrophic_count(self) -> int:
        return sum(event.severity == ImpactSeverity.CATASTROPHIC for event in self.events)


class ProtestRateCard:
    current = None

    def __init__(self) -> None:
        self.minor_amount = 10
        self.major_amount = 50
        self.catastrophic_amount = 200
        self.rider_discomfort_surcharge = 250

    def amount(self, severity: ImpactSeverity) -> int:
        return {
            ImpactSeverity.MINOR: self.minor_amount,
            ImpactSeverity.MAJOR: self.major_amount,
            ImpactSeverity.CATASTROPHIC: self.catastrophic_amount,
        }[severity]

    def total(self, events: list[ImpactEvent]) -> int:
        impact_total = sum(self.amount(event.severity) for event in events)
        has_serious_impact = any(
            event.severity in (ImpactSeverity.MAJOR, ImpactSeverity.CATASTROPHIC)
            for event in events
        )
        return impact_total + (self.rider_discomfort_surcharge if has_serious_impact else 0)


ProtestRateCard.current = ProtestRateCard()
