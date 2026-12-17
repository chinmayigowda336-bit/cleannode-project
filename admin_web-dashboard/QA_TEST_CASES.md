# CleanNode QA & Automated Test Suite

This document outlines the **Manual, API, ML, and UI Test Cases** designed and executed for **CleanNode** (IoT & Machine Learning Public Sanitation Monitoring System).

---

## 1. Automated Backend, API & ML Test Suite

Automated tests are implemented in [`admin_web-dashboard/backend/tests/test_cleannode_suite.py`](admin_web-dashboard/backend/tests/test_cleannode_suite.py) using Python `unittest` and FastAPI `TestClient`.

| Test ID | Test Function | Module | Scenario Type | What Is Verified |
| :--- | :--- | :--- | :--- | :--- |
| **AT-01** | `test_health_and_firebase_only_login` | Auth / Health | Positive & Boundary | `GET /api/` returns `200 OK`; `POST /api/auth/login` returns `400` enforcing Firebase-only authentication |
| **AT-02** | `test_unauthenticated_access_blocked` | Security | Negative | Calling `GET /api/snapshot` without a Bearer token is rejected (`401` / `503`) |
| **AT-03** | `test_rbac_blocks_non_admin_user` | Security / RBAC | Negative | Non-admin (`staff`) token calling `PUT /api/settings` receives `403 Forbidden` |
| **AT-04** | `test_facilities_alerts_analytics_and_404_handling` | REST API | Positive & Negative | Validates `/api/facilities`, `/api/alerts`, `/api/anomalies`, `/api/analytics`, manual duty creation (`POST /api/assignments`), and `404` on invalid IDs |
| **AT-05** | `test_alert_priority_rules` | Telemetry Logic | Boundary | Verifies priority order: `Flush Issue` (`water==0 & occ>=1`), `Bad Smell` (`gas>2500`), `Needs Cleaning` (`PCI<55`), `Overcrowded` (`occ>3`), and `None` |
| **AT-06** | `test_ml_risk_and_anomaly_classification` | Anomaly & Risk | Boundary | Verifies risk scoring (`Low`/`Medium`/`High`) and anomaly severity (`None`/`Critical`) |
| **AT-07** | `test_random_forest_predict_cleanliness` | Random Forest ML | Positive | Loads `cleanliness_model.pkl` and validates PCI output bounds (`0–100`) and alert flags for clean vs. dirty sensor inputs |

### How to Run Locally
```bash
cd admin_web-dashboard/backend
python -m unittest tests/test_cleannode_suite.py -v
```

---

## 2. Manual & Integration Test Cases

| Test ID | Module | Scenario | Preconditions | Test Steps | Expected Result |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **TC-01** | **ESP32 & MQTT** | Live telemetry ingestion | HiveMQ broker reachable; FastAPI running | Publish JSON telemetry payload (`gas`, `humidity`, `occupancy`, `water`) to topic `pes/cleannode/iot` | Payload received by gateway, PCI computed, and Firebase Realtime DB updated |
| **TC-02** | **Telemetry Debouncer** | Transient sensor spike filtering | Cubicle in clean state (`PCI > 75`) | Send 1 single noisy high-gas reading followed by normal readings | 3-cycle moving average prevents false-positive immediate SLA dispatch |
| **TC-03** | **SLA Dispatcher** | Automatic cleaning duty creation | Cubicle PCI drops `<= 40` for 3 consecutive cycles | Trigger sustained dirty condition in telemetry | Duty record created in Firebase with status `Dispatched` and 15-min SLA timer |
| **TC-04** | **Web Dashboard** | Role-based admin login | Valid municipal admin credentials | Sign in at React Command Center (`http://localhost:3000`) | Redirects to Executive Dashboard with ward heatmap, KPIs, and alert stream |
| **TC-05** | **Web Dashboard** | Invalid login credentials | Unauthenticated user on login screen | Enter wrong password and click Login | Firebase rejects credentials; error banner displayed; dashboard remains inaccessible |
| **TC-06** | **Web Dashboard** | Acknowledge & resolve alert | Active alert visible in Alerts panel | Click Acknowledge, add remark, mark Resolved | Alert moves out of active queue; audit timestamp and admin name persisted |
| **TC-07** | **Web Dashboard** | Threshold boundary update | Logged in as Admin | Update `gas_threshold` or `acceptance_sla_minutes` in Settings and Save | `PUT /api/settings` returns `200`; updated thresholds persist across page reload |
| **TC-08** | **Android App** | Staff duty acceptance & proof upload | Duty assigned to staff member | Open Staff tab, tap Accept Duty, complete cleaning, upload proof photo | Status updates from `Dispatched` → `In Progress` → `Completed`; photo visible on Web Dashboard |
| **TC-09** | **Android App** | Trilingual UI switching | App open on mobile device | Switch language setting between English, Kannada, and Hindi | UI labels and status badges update cleanly without layout clipping |
| **TC-10** | **Android App** | Citizen grievance submission | Citizen view open with valid location | Select nearby facility on map, attach photo/note, and submit feedback | Grievance appears in Admin Dashboard queue with facility tag and timestamp |
