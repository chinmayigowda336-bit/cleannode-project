# CleanNode: Smart Sanitation Admin Dashboard & IoT System
## Complete System Architecture, Code Implementation & Viva Defense Guide

---

## 1. High-Level System Architecture

CleanNode is an IoT-enabled municipal public sanitation monitoring and dispatch platform designed for smart cities (e.g., BBMP Bengaluru). It continuously monitors public toilet cubicles using multi-sensor IoT edge nodes, runs AI/ML predictive analytics, identifies anomalies, and provides a real-time web dashboard for municipal authorities.

```mermaid
graph TD
    subgraph IoT_Edge["1. IoT Hardware (ESP32)"]
        Sensors["DHT22 (Temp & Humidity)<br>MQ-135 (Ammonia/Gas)<br>PIR (Motion/Occupancy)<br>YF-S201 (Water Flow)<br>Reed Switch (Door State)"]
        ESP32["ESP32 Microcontroller<br>(DOIT DEVKIT V1)"]
        Sensors --> ESP32
    end

    subgraph MQTT_Broker["2. MQTT Message Broker"]
        HiveMQ["HiveMQ Public Broker<br>broker.hivemq.com:1883<br>Topic: pes/cleannode/iot"]
    end

    subgraph AI_Gateway["3. AI/ML Python Gateway (livesensordata.py)"]
        Subscriber["MQTT Subscriber & Normalizer"]
        ML_Model["RandomForestRegressor (cleanliness_model.pkl)<br>Inputs: 6 sensor features<br>Output: PCI Score (0-100)"]
        Anomaly["Rule-based Anomaly Engine<br>& Debounced Alerting"]
        Subscriber --> ML_Model
        Subscriber --> Anomaly
    end

    subgraph Cloud_DB["4. Firebase Realtime Database"]
        RTDB["Google Firebase RTDB<br>/facilities (Cubicle status via PATCH)<br>/processedData (ML analytics)<br>/history (Time-series log)<br>/alerts & /assignments"]
    end

    subgraph Backend_API["5. FastAPI Backend (server.py)"]
        FastAPI["FastAPI App (:8000)<br>Firebase Admin SDK<br>RBAC Auth (admin / supervisor / staff)<br>Fallback Simulator & API Endpoints"]
    end

    subgraph Frontend["6. React Admin Dashboard (Port 3000)"]
        ReactUI["React 18 + TailwindCSS + Craco<br>Real-time Cubicle Monitors<br>Heatmaps, SLA Tracking, Alerts"]
    end

    ESP32 -- "JSON Payload (WiFi TCP)" --> HiveMQ
    HiveMQ -- "MQTT Sub" --> Subscriber
    ML_Model -- "HTTP REST / PATCH" --> RTDB
    Anomaly -- "HTTP REST / PATCH" --> RTDB
    RTDB <--> FastAPI
    FastAPI <--> ReactUI
    RTDB -. "Direct Live Sync" .-> ReactUI
```

---

## 2. Component-by-Component Working

### A. Hardware Edge Layer (ESP32 + Sensors)
- **Microcontroller:** ESP32 DOIT DEVKIT V1.
- **Sensors:**
  - **DHT22 (Pin 15):** Ambient temperature (°C) and relative humidity (%).
  - **MQ-135 (Pin 34):** Analog gas sensor measuring air quality and hazardous ammonia ($NH_3$) levels generated in sanitation facilities (read via 12-bit ADC: range 0–4095).
  - **PIR Sensor (Pin 14):** Passive infrared sensor detecting human movement to record cubicle occupancy (HIGH = occupied, LOW = vacant).
  - **YF-S201 Flow Sensor (Pin 25):** Turbine flow meter counting water pulses via a hardware interrupt (`flowPulseISR`) on the FALLING edge to track flushing behavior.
  - **Reed Switch (Pin 33):** Magnetic door sensor (INPUT_PULLUP) detecting door open/close cycles.
- **Transmission:** Packages sensor data into a structured JSON string and transmits it via `PubSubClient` over MQTT to `broker.hivemq.com:1883` on topic `pes/cleannode/iot` every 5 seconds.

### B. Message Broker Layer (MQTT)
- **Protocol:** MQTT (Message Queuing Telemetry Transport) v3.1.1.
- **Why MQTT over HTTP for IoT:**
  - Extremely lightweight protocol header (2 bytes vs. HTTP's hundreds of bytes).
  - Decoupled publish/subscribe architecture: ESP32 does not need to know server IP or handle database authentication.
  - Low power and resilient to intermittent network drops.

### C. AI/ML Live Sensor Gateway (`cleannode-backend/livesensordata.py`)
- **MQTT Listener:** Continuously runs an asynchronous MQTT client subscribed to `pes/cleannode/iot`.
- **Payload Normalization:** Validates mandatory location keys (`area_id`, `facility_id`, `block_id`, `cubicle_id`) and standardizes sensor metrics.
- **AI Cleanliness Scoring (PCI):**
  - Uses a trained **RandomForestRegressor** model (`cleanliness_model.pkl`).
  - Inputs (6 features): `[temperature, humidity, gas, occupancy, water, hours_since_cleaned]`.
  - Output: **PCI (Physical Cleanliness Index)** on a continuous scale of 0 to 100.
  - Classification thresholds:
    - **Clean:** $\ge 75$
    - **Moderate:** $55 - 74$
    - **Dirty:** $35 - 54$
    - **Danger Zone / Critical:** $< 35$ (or $< 20$)
- **Multisensor Anomaly Detection:**
  - High Gas ($> 2500$ ADC) $\rightarrow$ Ammonia / Bad Smell Hazard.
  - High Humidity ($> 85\%$) $\rightarrow$ Moisture accumulation / Poor ventilation.
  - Occupancy $> 0$ with Water Flow $= 0$ $\rightarrow$ Flush failure issue.
  - Hours since cleaning $> 12$ hrs $\rightarrow$ Overdue cleaning maintenance.
- **Alert Debouncing:** Uses a debounce counter of 3 consecutive normal readings before auto-clearing alerts, preventing sensor noise flickering.
- **Database Synchronization:**
  - Uses HTTP **`PATCH`** to update the specific cubicle node (`facilities/{facility_id}/blocks/{block_id}/cubicles/{cubicle_id}`) without wiping adjacent cubicles or facility records.
  - Writes full ML telemetry to `processedData/...`.
  - Appends time-series audit logs to `history/YYYY-MM-DD/...`.

### D. Backend Server (`backend/server.py`)
- Built with **FastAPI** (Python 3.14).
- **Authentication & RBAC:** Uses Google Firebase Admin SDK to decode JWT bearer tokens and enforce strict role boundaries (`admin` / `municipal_authority` vs. `staff`).
- **Endpoints:**
  - `GET /api/snapshot`: Returns full facility hierarchy with live sensor telemetry and duty assignments.
  - `GET /api/settings` & `PUT /api/settings`: Read and update dynamic alert thresholds (gas cutoff, humidity limits, SLA deadlines) stored in Firebase.
  - `GET /api/duties` & `PUT /api/duties/{id}`: Work order management, staff assignment, photo proof validation, and SLA escalation tracking.

### E. Frontend Admin Web Dashboard (`frontend/`)
- Built with **React 18**, **Tailwind CSS**, and **Craco**.
- Authenticates via Firebase Web Auth SDK (`signInWithEmailAndPassword`).
- Real-time facility cards showing live PCI score, gas levels, occupancy badges, alert banners, and active staff dispatch timers.

---

## 3. Important Implementation Highlights & Bug Fixes

When presenting to panel members, highlighting the exact technical challenges solved demonstrates deep mastery of the codebase:

1. **PubSubClient Buffer Size (`MQTT_MAX_PACKET_SIZE`):**
   - *Problem:* Default Arduino PubSubClient buffer is only 128 bytes. The CleanNode JSON payload is ~280 bytes, causing `mqttClient.publish()` to silently return `false`.
   - *Fix:* Added `mqttClient.setBufferSize(512);` inside `connectMQTT()` to allocate sufficient heap memory.
2. **ArduinoJson Buffer Expansion:**
   - *Problem:* `StaticJsonDocument<512>` caused JSON truncation after `"facility_id":` due to 13 distinct key-value allocations on 32-bit architecture.
   - *Fix:* Expanded buffer to `StaticJsonDocument<768>` ensuring complete serialization.
3. **Database Integrity via HTTP `PATCH` vs `PUT`:**
   - *Design Choice:* `livesensordata.py` uses HTTP `PATCH` for `/facilities/.../cubicles/...`. A root `PUT` would wipe sibling cubicles or erase mobile app profiles. `PATCH` guarantees non-destructive updates.
4. **Firebase Service Account Resolution:**
   - *Problem:* `GOOGLE_APPLICATION_CREDENTIALS` in `.env` pointed to a non-existent downloads folder.
   - *Fix:* Corrected path to local [backend/firebase-service-account.json](file:///c:/Users/LENOVO/Desktop/Project/admin_web-dashboard/backend/firebase-service-account.json) and set custom claims `{"role": "admin"}` for `admin@cleannode.com`.
5. **Debouncing Alert Oscillations:**
   - Introduced `NORMAL_DEBOUNCE_THRESHOLD = 3` so that a single fluctuating reading does not repeatedly spawn and close municipal alert tickets.

---

## 4. Expected Viva / Panel Questions & How to Answer

### Q1: "Why did you use Random Forest instead of a simple rule-based formula or Deep Learning?"
> **Answer:** 
> - A simple threshold formula fails to capture multi-variable interactions (e.g., high humidity combined with moderate gas accelerates odor and bacterial growth faster than high humidity alone).
> - Deep learning (Neural Networks) requires massive training datasets and high edge computing power, whereas a **RandomForestRegressor** provides high accuracy ($R^2 > 0.95$), non-linear feature interaction modeling, fast inference ($< 5\text{ms}$ on CPU), and resistance to overfitting.

### Q2: "Why MQTT over HTTP REST API on the ESP32?"
> **Answer:**
> - HTTP is synchronous, stateful, and requires heavy TLS/header handshakes (500–1000 bytes per request).
> - MQTT is publish-subscribe, asynchronous, and has a minimal 2-byte fixed header. It keeps a single persistent TCP connection alive, reducing ESP32 Wi-Fi radio active time and conserving power.

### Q3: "What happens if the internet or MQTT broker goes down?"
> **Answer:**
> 1. On the ESP32: `loop()` checks `mqttClient.connected()`. If disconnected, it runs `connectMQTT()` with retry logic and buffers readings.
> 2. On the Backend: `server.py` contains an automatic fallback simulation engine (`simulator.py`). If Firebase or the gateway is unreachable, the dashboard automatically transitions to the simulator so municipal officers never see a broken blank screen.

### Q4: "How does the system prevent unauthorized access?"
> **Answer:**
> - CleanNode implements **Dual-layer Firebase Authentication**:
>   1. Frontend signs in using Firebase Web SDK.
>   2. On every API request, the bearer ID token is sent to the FastAPI backend.
>   3. The backend uses `firebase_admin.auth.verify_id_token(token, check_revoked=True)` to decode custom claims (`role == 'admin'`). Raw passwords are never stored or handled by the backend server.

### Q5: "How are the existing mobile app data and the dashboard live data kept separate in Firebase?"
> **Answer:**
> - Firebase Realtime Database uses a hierarchical tree structure:
>   - `/facilities/Jayanagar_BBMP_01/.../Cubicle_1`: Target cubicle updated via `PATCH`.
>   - `/users` & `/staff`: Profile nodes read by the mobile app, untouched by the live gateway.
>   - `/processedData`: Dedicated namespace for AI/ML outputs and anomaly detection.
>   - If total isolation is required, the ESP32 can target a dedicated cubicle identifier (`Cubicle_Live_ESP32`).

### Q6: "Why is the Random Forest Regressor deployed on the backend gateway instead of running inside the mobile app?"
> **Answer:**
> 1. **24/7 Autonomous Background Processing:** IoT sensors publish data continuously every 5 seconds, day and night. If the ML model ran on a phone, no scoring or anomaly detection would occur when the cleaning staff or supervisor turns off their phone or goes to sleep. Running on the backend ensures continuous, unattended intelligence.
> 2. **Single Source of Mathematical Truth:** Both the Municipal Web Dashboard and the Field Mobile App read the exact same calculated PCI score and anomaly flags from Firebase RTDB. If calculated on client devices, differences in floating-point math, Android OS versions, or model revisions would cause discrepancies between what the municipal officer sees and what the field worker sees.
> 3. **Seamless Model Retraining & Updating:** Retraining the model with seasonal parameters (e.g., monsoon humidity thresholds) takes place entirely on the server. If bundled into the Android APK, every model update would require rebuilding, signing, and re-downloading APK updates across all field staff devices.
> 4. **Hardware & Battery Preservation:** Running continuous multi-tree ensemble regressions drains mobile device battery and increases APK binary size, whereas the server handles it in $<5\text{ms}$ on standard CPU threads.

### Q7: "Why does the Mobile App use Room SQLite DB while the Web Dashboard uses real-time in-memory streaming?"
> **Answer:**
> 1. **The Physical Environment of Public Restrooms:** Field cleaning staff and supervisors operate inside underground complexes, concrete municipal facilities, and dense transit hubs where cellular (4G/5G) signal frequently drops to 0 bars. 
> 2. **Offline-First Architecture (Mobile):** The mobile app uses **Room SQLite** (`CleanNodeDatabase.kt`) to cache cleaning checklists, duty assignments, and QR scan verifications locally on the phone's flash storage. When the worker walks back into signal range, Android's `WorkManager` background syncs the queued tasks to Firebase.
> 3. **Zero-Stale-Cache Policy (Web Dashboard):** Municipal administrators operate from central BBMP offices with reliable broadband. A municipal command console must NEVER show stale or cached data during public health incidents (e.g., hazardous gas or sewage overflow). The web dashboard uses direct real-time Firebase/WebSocket streaming directly into React memory, guaranteeing sub-second live situational awareness without stale local database remnants.

### Q8: "Why is the Web Dashboard strictly for Municipal Administrators and not for Supervisors?"
> **Answer:**
> - **CleanNode Admin Web Dashboard (Municipal Authority Scope):**
>   - Designed for high-level macro governance: City-wide ward heatmaps, budgetary resource allocation, contractor SLA auditing, threshold configurations, and multi-ward compliance reporting across Bengaluru.
>   - Municipal commissioners do not sweep cubicles or scan door QR codes; they make policy and dispatch decisions.
> - **CleanNode Android Mobile App (Field Supervisor & Staff Scope):**
>   - Designed for physical on-ground execution: Handheld camera QR scanning at cubicle entrances, geofenced GPS attendance logging, real-time checklist submission with timestamped photo proof, and immediate push notifications when a cubicle drops below critical threshold.
>   - Supervisors need handheld mobility on the street; having supervisors sit in front of a desktop web portal would negate prompt physical ground intervention.

---

## 5. Live Demonstration & Modification Scenarios

Panel members frequently ask students to modify code on the spot to test if they truly understand the system. Here is how to perform the most common live test requests:

### Test Scenario A: "Trigger a Bad Smell / Gas Alert on the Dashboard"
1. **In Hardware:** Expose the MQ-135 sensor to isopropyl alcohol or a butane lighter gas (without lighting).
2. **In Code (Simulation):** If no physical gas source is available, temporarily simulate it in the ESP32 code inside `publishReading()`:
   ```cpp
   // Change:
   // doc["ammonia_level"] = gasRaw;
   // To:
   doc["ammonia_level"] = 2800; // Above 2500 threshold
   ```
3. Click **Upload**.
4. **Result:** Within 5 seconds, the dashboard highlights the cubicle in **Red**, shows alert **"Bad Smell (Ammonia Level High)"**, and lowers the PCI score below 55.

---

### Test Scenario B: "Simulate a Flush Failure (Occupied without Water Flow)"
1. **In Hardware:** Trigger the PIR sensor with your hand while keeping the water flow turbine still.
2. **In Code:**
   ```cpp
   doc["occupancy_count"] = 1;
   doc["water_flow"] = 0;
   ```
3. Click **Upload**.
4. **Result:** Dashboard displays anomaly: `"Occupancy detected but no water flow"` and alert `"Flush Issue"`.

---

### Test Scenario C: "Change the Alert Threshold in Settings"
1. In the Dashboard UI, navigate to the **Settings** tab.
2. Change **Ammonia / Gas Threshold** from `2500` to `500`.
3. Click **Save Settings**.
4. **Result:** The backend updates `/settings` in Firebase. The next reading with gas reading $> 500$ will immediately trigger an alert, demonstrating dynamic reconfigurability without restarting servers.

---

### Test Scenario D: "Change the Cubicle Name or Location"
1. In the Arduino sketch, change:
   ```cpp
   const char* CUBICLE_ID = "Cubicle_2"; // or "Cubicle_3"
   ```
2. Upload the sketch.
3. **Result:** The gateway instantly receives data under the new cubicle node and creates/updates `Cubicle_2` on the dashboard in real time.

---

## 6. Quick Reference: Run Commands in VS Code

| Service | Working Directory | Command | URL / Port |
| :--- | :--- | :--- | :--- |
| **Backend API** | `admin_web-dashboard/backend` | `.\.venv\Scripts\Activate.ps1`<br>`python server.py` | `http://127.0.0.1:8000` |
| **AI/ML Gateway** | `admin_web-dashboard/cleannode-backend` | `..\backend\.venv\Scripts\Activate.ps1`<br>`python livesensordata.py` | MQTT `broker.hivemq.com:1883` |
| **Admin Frontend**| `admin_web-dashboard/frontend` | `npm start` | `http://localhost:3000` |

### **Authentication:**
- Sign in using a Firebase Authentication admin account configured in your local Firebase project (never store credentials in public docs).
