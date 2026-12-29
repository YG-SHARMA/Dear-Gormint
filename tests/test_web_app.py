import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from app import create_app
from deargormint.session import RideSessionController
from deargormint.store import RideStore


class WebAppTests(unittest.TestCase):
    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.store = RideStore(Path(self.temp_directory.name))
        self.session = RideSessionController(self.store)
        self.app = create_app(self.store, self.session)
        self.app.config.update(TESTING=True)
        self.client = self.app.test_client()

    def tearDown(self):
        self.temp_directory.cleanup()

    def test_data_directory_can_be_configured_for_deployment(self):
        configured_directory = Path(self.temp_directory.name) / "persistent-data"

        with patch.dict(
            "os.environ", {"DEARGORMINT_DATA_DIR": str(configured_directory)}
        ):
            store = RideStore()

        self.assertEqual(store.root, configured_directory)
        self.assertTrue(configured_directory.is_dir())

    def test_home_serves_the_web_dashboard(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"The bump bill", response.data)
        self.assertIn(b"static/app.js", response.data)

    def test_ride_can_be_started_stopped_and_loaded_from_history(self):
        start_response = self.client.post("/api/rides/start")
        self.assertEqual(start_response.status_code, 202)
        self.assertEqual(self.client.get("/api/status").json["state"], "recording")

        stop_response = self.client.post("/api/rides/stop")
        self.assertEqual(stop_response.status_code, 202)

        deadline = time.monotonic() + 3
        while self.session.state != "idle" and time.monotonic() < deadline:
            time.sleep(0.02)

        self.assertEqual(self.session.state, "idle")
        history_response = self.client.get("/api/rides")
        self.assertEqual(len(history_response.json["rides"]), 1)
        ride_id = history_response.json["rides"][0]["id"]

        details_response = self.client.get(f"/api/rides/{ride_id}")
        self.assertEqual(details_response.status_code, 200)
        self.assertIn("events", details_response.json)

        delete_response = self.client.delete(f"/api/rides/{ride_id}")
        self.assertEqual(delete_response.status_code, 200)
        self.assertEqual(self.client.get("/api/rides").json["rides"], [])

    def test_invalid_ride_ids_return_not_found(self):
        response = self.client.get("/api/rides/not-a-uuid")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json["error"], "Ride not found")

    def test_device_location_updates_current_position_and_recorded_distance(self):
        self.client.post("/api/rides/start")
        first_location = {
            "latitude": 12.9716,
            "longitude": 77.5946,
            "altitude": 900,
            "accuracy": 5,
            "speed": 8,
            "course": 0,
        }
        second_location = {
            **first_location,
            "longitude": 77.5950,
        }

        self.assertEqual(
            self.client.post("/api/location", json=first_location).status_code,
            202,
        )
        self.assertEqual(
            self.client.post("/api/location", json=second_location).status_code,
            202,
        )

        deadline = time.monotonic() + 3
        while self.session.distance_meters == 0 and time.monotonic() < deadline:
            time.sleep(0.02)

        self.client.post("/api/rides/stop")
        while self.session.state != "idle" and time.monotonic() < deadline:
            time.sleep(0.02)

        location = self.client.get("/api/status").json["currentLocation"]
        self.assertEqual(location["latitude"], second_location["latitude"])
        self.assertEqual(location["longitude"], second_location["longitude"])
        self.assertGreater(self.store.rides[0].distance_meters, 0)
        self.assertEqual(len(self.store.rides[0].route), 2)

    def test_invalid_device_coordinates_are_rejected(self):
        self.client.post("/api/rides/start")
        response = self.client.post(
            "/api/location",
            json={"latitude": 120, "longitude": 77.5, "accuracy": 5},
        )
        self.client.post("/api/rides/stop")
        deadline = time.monotonic() + 3
        while self.session.state != "idle" and time.monotonic() < deadline:
            time.sleep(0.02)

        self.assertEqual(response.status_code, 400)
        self.assertIn("latitude", response.json["error"])

    def test_motion_samples_are_saved_from_the_device_api(self):
        self.client.post("/api/rides/start")
        sample = {
            "elapsedTime": 0.02,
            "userAccelerationX": 0,
            "userAccelerationY": 0,
            "userAccelerationZ": 0,
            "gravityX": 0,
            "gravityY": 0,
            "gravityZ": 1,
            "rotationX": 0,
            "rotationY": 0,
            "rotationZ": 0,
            "pitch": 0,
            "roll": 0,
            "yaw": 0,
            "verticalAcceleration": 0,
        }

        response = self.client.post("/api/motion", json={"samples": [sample]})
        self.assertEqual(response.status_code, 202)
        self.client.post("/api/rides/stop")
        deadline = time.monotonic() + 3
        while self.session.state != "idle" and time.monotonic() < deadline:
            time.sleep(0.02)

        self.assertEqual(self.store.rides[0].motion_sample_count, 1)
        self.assertEqual(self.store.rides[0].events, [])

    def test_no_device_motion_means_no_synthetic_bumps(self):
        self.client.post("/api/rides/start")
        time.sleep(3.25)

        self.assertEqual(self.session.events, [])
        self.client.post("/api/rides/stop")
        deadline = time.monotonic() + 3
        while self.session.state != "idle" and time.monotonic() < deadline:
            time.sleep(0.02)

        self.assertEqual(self.store.rides[0].motion_sample_count, 0)
        self.assertEqual(self.store.rides[0].events, [])


if __name__ == "__main__":
    unittest.main()
