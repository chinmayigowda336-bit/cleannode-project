"""Automated unit, ML, RBAC, and API test suite for the CleanNode backend."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
ML_DIR = BACKEND_DIR.parent / "cleannode-backend"
sys.path.insert(0, str(BACKEND_DIR))

import auth as auth_mod  # noqa: E402
import server  # noqa: E402
import simulator  # noqa: E402


def _sample_snapshot():
    """Return a deterministic snapshot for isolated API testing."""
    return {
        "areas": {
            "Jayanagar": {
                "name": "Jayanagar",
                "ward": "Ward 153",
                "zone": "South Zone",
                "lat": 12.925,
                "lng": 77.5938,
                "facilities": ["Jayanagar_BBMP_01"],
            }
        },
        "facilities": {
            "Jayanagar_BBMP_01": {
                "id": "Jayanagar_BBMP_01",
                "name": "Jayanagar Block A",
                "area": "Jayanagar",
                "area_name": "Jayanagar",
                "ward": "Ward 153",
                "zone": "South Zone",
                "cubicles": {
                    "Mens/Cubicle_1": {
                        "id": "Cubicle_1",
                        "PCI": 35,
                        "alert": "Needs Cleaning",
                        "ml": {
                            "multisensor_anomaly": {
                                "anomaly_detected": True,
                                "severity_score": 60,
                                "severity": "Moderate",
                            },
                            "usage_forecast": {
                                "current_usage": 3.0,
                                "predicted_usage": 4.2,
                            },
                        },
                    },
                    "Mens/Cubicle_2": {
                        "id": "Cubicle_2",
                        "PCI": 88,
                        "alert": "None",
                        "ml": {
                            "multisensor_anomaly": {
                                "anomaly_detected": False,
                                "severity_score": 0,
                                "severity": "None",
                            },
                            "usage_forecast": {
                                "current_usage": 1.0,
                                "predicted_usage": 1.1,
                            },
                        },
                    },
                },
            }
        },
        "assignments": {
            "DUTY-001": {
                "id": "DUTY-001",
                "facility_id": "Jayanagar_BBMP_01",
                "staff_name": "Suresh",
                "status": "Dispatched",
                "staff_response": "Pending",
                "assigned_time": 1700000000000,
            }
        },
        "history": [
            {
                "facility_id": "Jayanagar_BBMP_01",
                "cubicle": "Cubicle_1",
                "PCI": 35,
                "occupancy_count": 3,
                "timestamp": 1700000000000,
            }
        ],
    }


class TestCleanNodeAlertAndML(unittest.TestCase):
    """Tests for telemetry alert rules, anomaly scoring, and Random Forest PCI model."""

    def test_alert_priority_rules(self):
        self.assertEqual(simulator._alert(80, 300, 0, 1), "Flush Issue")
        self.assertEqual(simulator._alert(80, 2600, 1, 1), "Bad Smell")
        self.assertEqual(simulator._alert(50, 400, 1, 1), "Needs Cleaning")
        self.assertEqual(simulator._alert(80, 400, 1, 4), "Overcrowded")
        self.assertEqual(simulator._alert(85, 400, 1, 1), "None")

    def test_ml_risk_and_anomaly_classification(self):
        high = simulator._ml(pci=15, gas=3000, humidity=85, occ=4, water=0, hours=14)
        self.assertEqual(high["predictive_maintenance"]["risk"], "High")
        self.assertEqual(high["multisensor_anomaly"]["severity"], "Critical")
        self.assertTrue(high["multisensor_anomaly"]["anomaly_detected"])

        low = simulator._ml(pci=90, gas=300, humidity=55, occ=1, water=1, hours=1)
        self.assertEqual(low["predictive_maintenance"]["risk"], "Low")
        self.assertEqual(low["multisensor_anomaly"]["severity"], "None")
        self.assertFalse(low["multisensor_anomaly"]["anomaly_detected"])

    def test_random_forest_predict_cleanliness(self):
        model_path = ML_DIR / "cleanliness_model.pkl"
        if not model_path.exists():
            self.skipTest("Trained model file cleanliness_model.pkl not found")

        prev_cwd = Path.cwd()
        try:
            os.chdir(ML_DIR)
            sys.path.insert(0, str(ML_DIR))
            import predict  # noqa: E402

            clean_res = predict.predict_cleanliness(
                {
                    "temperature": 26,
                    "humidity": 52,
                    "gas": 180,
                    "occupancy": 1,
                    "water": 1,
                    "hours_since_cleaned": 1,
                }
            )
            self.assertGreaterEqual(clean_res["pci"], 0)
            self.assertLessEqual(clean_res["pci"], 100)
            self.assertEqual(clean_res["alerts"], ["Normal"])

            dirty_res = predict.predict_cleanliness(
                {
                    "temperature": 35,
                    "humidity": 88,
                    "gas": 600,
                    "occupancy": 5,
                    "water": 0,
                    "hours_since_cleaned": 18,
                }
            )
            self.assertIn("Bad Smell Detected", dirty_res["alerts"])
            self.assertIn("Overcrowded", dirty_res["alerts"])
            self.assertIn("Flush / Water Issue", dirty_res["alerts"])
        finally:
            os.chdir(prev_cwd)


class TestCleanNodeAPI(unittest.TestCase):
    """API functional, authentication, and negative tests using FastAPI TestClient."""

    def setUp(self):
        self.client = TestClient(server.app)

    def tearDown(self):
        server.app.dependency_overrides.clear()

    def test_health_and_firebase_only_login(self):
        res = self.client.get("/api/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), {"message": "CleanNode API online"})

        login_res = self.client.post("/api/auth/login")
        self.assertEqual(login_res.status_code, 400)

    def test_unauthenticated_access_blocked(self):
        res = self.client.get("/api/snapshot")
        self.assertIn(res.status_code, (401, 503))

    def test_rbac_blocks_non_admin_user(self):
        async def fake_staff():
            return {"id": "u1", "email": "staff@cleannode.com", "name": "Suresh", "role": "staff"}

        server.app.dependency_overrides[server.get_current_user] = fake_staff
        # Call require_admin directly via dependency on PUT /api/settings
        with patch.object(auth_mod, "_ready", True), patch.object(
            auth_mod.firebase_auth,
            "verify_id_token",
            return_value={"uid": "u1", "email": "staff@cleannode.com", "role": "staff"},
        ):
            res = self.client.put(
                "/api/settings",
                headers={"Authorization": "Bearer fake-token"},
                json=server.DEFAULT_SETTINGS,
            )
        self.assertEqual(res.status_code, 403)

    def test_facilities_alerts_analytics_and_404_handling(self):
        async def fake_admin():
            return {"id": "a1", "email": "admin@cleannode.com", "name": "Admin", "role": "admin"}

        server.app.dependency_overrides[server.get_current_user] = fake_admin
        server.app.dependency_overrides[server.require_admin] = fake_admin

        snap = _sample_snapshot()
        with patch("server.firebase_service.get_snapshot", new=AsyncMock(return_value=snap)), \
             patch("server.firebase_service.get_settings", new=AsyncMock(return_value=server.DEFAULT_SETTINGS)), \
             patch("server.firebase_service.get_collection", new=AsyncMock(return_value=[])), \
             patch("server.firebase_service.upsert", new=AsyncMock(return_value=None)):

            fac_res = self.client.get("/api/facilities")
            self.assertEqual(fac_res.status_code, 200)
            self.assertIn("Jayanagar_BBMP_01", fac_res.json()["facilities"])

            missing_fac = self.client.get("/api/facilities/UNKNOWN_FAC")
            self.assertEqual(missing_fac.status_code, 404)

            alerts_res = self.client.get("/api/alerts")
            self.assertEqual(alerts_res.status_code, 200)
            self.assertEqual(len(alerts_res.json()["alerts"]), 1)
            self.assertEqual(alerts_res.json()["alerts"][0]["cubicle"]["id"], "Cubicle_1")

            anomalies_res = self.client.get("/api/anomalies")
            self.assertEqual(anomalies_res.status_code, 200)
            self.assertEqual(len(anomalies_res.json()["anomalies"]), 1)

            analytics_res = self.client.get("/api/analytics")
            self.assertEqual(analytics_res.status_code, 200)
            self.assertIn("per_facility", analytics_res.json())

            bad_duty = self.client.post(
                "/api/assignments",
                json={"facility_id": "INVALID", "block_id": "Mens", "cubicle_id": "Cubicle_1", "staff_name": "Suresh"},
            )
            self.assertEqual(bad_duty.status_code, 404)

            good_duty = self.client.post(
                "/api/assignments",
                json={
                    "facility_id": "Jayanagar_BBMP_01",
                    "block_id": "Mens",
                    "cubicle_id": "Cubicle_1",
                    "staff_name": "Suresh",
                },
            )
            self.assertEqual(good_duty.status_code, 200)
            self.assertTrue(good_duty.json()["ok"])

            bad_patch = self.client.patch("/api/assignments/NONEXISTENT", json={"status": "Completed"})
            self.assertEqual(bad_patch.status_code, 404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
