from __future__ import annotations

import math
from uuid import UUID

from flask import Flask, jsonify, render_template, request

from deargormint.models import ImpactEvent, MotionSample, RideSummary
from deargormint.session import RideSessionController
from deargormint.store import RideStore


def _event_payload(event: ImpactEvent) -> dict:
    return {
        "id": str(event.id),
        "elapsedTime": event.elapsed_time,
        "severity": event.severity.title,
        "impactScore": event.impact_score,
        "verticalAcceleration": event.vertical_acceleration,
        "verticalJerk": event.vertical_jerk,
    }


def _ride_payload(ride: RideSummary, include_events: bool = False) -> dict:
    payload = {
        "id": str(ride.id),
        "startedAt": ride.started_at.isoformat(timespec="seconds"),
        "endedAt": ride.ended_at.isoformat(timespec="seconds"),
        "duration": ride.duration,
        "distanceMeters": ride.distance_meters,
        "eventCount": len(ride.events),
        "protestTotal": ride.protest_total,
        "minorCount": ride.minor_count,
        "majorCount": ride.major_count,
        "catastrophicCount": ride.catastrophic_count,
    }
    if include_events:
        payload["events"] = [_event_payload(event) for event in ride.events]
    return payload


def _number(
    payload: dict,
    name: str,
    minimum: float | None = None,
    maximum: float | None = None,
) -> float:
    value = payload.get(name)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{name} must be at most {maximum}")
    return float(value)


def _optional_number(
    payload: dict,
    name: str,
    minimum: float | None = None,
    maximum: float | None = None,
) -> float | None:
    if payload.get(name) is None:
        return None
    return _number(payload, name, minimum, maximum)


def _motion_sample(payload: object) -> MotionSample:
    if not isinstance(payload, dict):
        raise ValueError("Each motion sample must be an object")
    return MotionSample(
        elapsed_time=_number(payload, "elapsedTime", 0),
        user_acceleration_x=_number(payload, "userAccelerationX"),
        user_acceleration_y=_number(payload, "userAccelerationY"),
        user_acceleration_z=_number(payload, "userAccelerationZ"),
        gravity_x=_number(payload, "gravityX"),
        gravity_y=_number(payload, "gravityY"),
        gravity_z=_number(payload, "gravityZ"),
        rotation_x=_number(payload, "rotationX"),
        rotation_y=_number(payload, "rotationY"),
        rotation_z=_number(payload, "rotationZ"),
        pitch=_number(payload, "pitch"),
        roll=_number(payload, "roll"),
        yaw=_number(payload, "yaw"),
        vertical_acceleration=_number(payload, "verticalAcceleration"),
    )


def create_app(
    store: RideStore | None = None,
    session: RideSessionController | None = None,
) -> Flask:
    if store is None:
        store = session.store if session is not None else RideStore()
    if session is None:
        session = RideSessionController(store)

    web_app = Flask(__name__)
    web_app.extensions["ride_store"] = store
    web_app.extensions["ride_session"] = session

    @web_app.get("/")
    def home():
        return render_template("index.html")

    @web_app.get("/api/status")
    def status():
        location = session.current_location
        return jsonify(
            {
                "state": session.state,
                "elapsedTime": session.elapsed_time,
                "distanceMeters": session.distance_meters,
                "eventCount": len(session.events),
                "protestTotal": session.protest_total,
                "estimatedSampleRate": session.estimated_sample_rate,
                "latestVerticalAcceleration": session.latest_vertical_acceleration,
                "isCalibrating": session.is_calibrating,
                "motionStatus": session.motion_status_text,
                "locationStatus": session.location_status_text,
                "currentLocation": (
                    {
                        "latitude": location.latitude,
                        "longitude": location.longitude,
                        "accuracy": location.horizontal_accuracy,
                    }
                    if location is not None
                    else None
                ),
                "errorMessage": session.error_message,
                "persistenceError": store.persistence_error,
                "rideCount": len(store.rides),
                "totalEvents": store.total_events,
                "totalClaimed": store.total_claimed,
                "events": [_event_payload(event) for event in list(session.events)],
            }
        )

    @web_app.get("/api/rides")
    def rides():
        return jsonify({"rides": [_ride_payload(ride) for ride in store.rides]})

    @web_app.get("/api/rides/<ride_id>")
    def ride_details(ride_id: str):
        try:
            requested_id = UUID(ride_id)
        except ValueError:
            return jsonify({"error": "Ride not found"}), 404

        ride = next((item for item in store.rides if item.id == requested_id), None)
        if ride is None:
            return jsonify({"error": "Ride not found"}), 404
        return jsonify(_ride_payload(ride, include_events=True))

    @web_app.post("/api/rides/start")
    def start_ride():
        if session.state != "idle":
            return jsonify({"error": "A ride is already recording"}), 409
        session.start_ride()
        return jsonify({"state": session.state}), 202

    @web_app.post("/api/rides/stop")
    def stop_ride():
        if session.state != "recording":
            return jsonify({"error": "There is no active ride"}), 409
        session.stop_ride()
        return jsonify({"state": session.state}), 202

    @web_app.post("/api/location")
    def update_location():
        if session.state != "recording":
            return jsonify({"error": "Start a ride before sharing device location"}), 409
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "A JSON location payload is required"}), 400
        try:
            latitude = _number(payload, "latitude", -90, 90)
            longitude = _number(payload, "longitude", -180, 180)
            altitude = _optional_number(payload, "altitude")
            accuracy = _number(payload, "accuracy", 0)
            speed = _optional_number(payload, "speed", 0)
            course = _optional_number(payload, "course", 0, 360)
        except ValueError as error:
            return jsonify({"error": str(error)}), 400

        if not session.update_location(
            latitude,
            longitude,
            altitude if altitude is not None else 0.0,
            accuracy,
            speed,
            course,
        ):
            return jsonify({"error": "The ride has already stopped"}), 409
        return jsonify({"locationStatus": session.location_status_text}), 202

    @web_app.post("/api/motion")
    def update_motion():
        if session.state != "recording":
            return jsonify({"error": "Start a ride before sharing device motion"}), 409
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "A JSON motion payload is required"}), 400
        raw_samples = payload.get("samples")
        if not isinstance(raw_samples, list) or not 1 <= len(raw_samples) <= 128:
            return jsonify({"error": "Send between 1 and 128 motion samples"}), 400
        try:
            samples = [_motion_sample(sample) for sample in raw_samples]
        except ValueError as error:
            return jsonify({"error": str(error)}), 400

        if not session.update_motion(samples):
            return jsonify({"error": "The ride has already stopped"}), 409
        return jsonify({"sampleCount": len(samples)}), 202

    @web_app.delete("/api/rides/<ride_id>")
    def delete_ride(ride_id: str):
        try:
            requested_id = UUID(ride_id)
        except ValueError:
            return jsonify({"error": "Ride not found"}), 404

        ride = next((item for item in store.rides if item.id == requested_id), None)
        if ride is None:
            return jsonify({"error": "Ride not found"}), 404

        store.delete(ride)
        if store.persistence_error:
            return jsonify({"error": store.persistence_error}), 500
        return jsonify({"deleted": str(requested_id)})

    return web_app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000, debug=False)
