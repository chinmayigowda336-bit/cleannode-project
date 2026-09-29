# CleanNode: Final Phase 2 Presentation & Report Master Guide
## Prepared for PES University Capstone Defense (April 2026)

---

# SECTION 1: SLIDE-BY-SLIDE PPT CHANGES FOR TOMORROW

Keep your existing 65-slide flow, but apply the following critical slide modifications and additions to showcase **100% Full System Implementation**.

---

### Slide 9 Modification: Technology Survey (Core Technologies Used)
*Replace the outdated Dart reference with your real Kotlin/Compose & React tech stack:*

**Old (Phase 1):**
- Frontend – Dart 3.11.5 (Used for application UI)
- Backend – Flask (Python) v3.0+

**Updated for Phase 2 (100% Implementation):**
- **Mobile Application – Kotlin & Jetpack Compose (Android 14+)**
  - Modern reactive Android UI framework
  - Native performance and seamless camera / hardware sensor access
- **Local Offline Database – Android Room (SQLite v2.6+)**
  - Offline-first cache for underground restrooms with zero cellular reception
- **Admin Web Dashboard – React.js v18.2.0 + Tailwind CSS**
  - Real-time municipal monitoring console for BBMP authorities
- **Backend API & Gateway – FastAPI (Python v3.12+) & Scikit-Learn**
  - Asynchronous event-driven REST API + Random Forest Regressor ML pipeline

---

### Slide 24 & 25 Modification: System Architecture & Layer Diagram
*Update the flow labels so they match the actual working system:*
- Replace **UI (Dart)** with:
  - **Android App (Kotlin / Jetpack Compose)**
  - **Municipal Dashboard (React.js)**
- Replace **REST API (Flask)** with: **FastAPI + AI Gateway (Random Forest)**
- Replace **Mosquitto** with: **HiveMQ Public MQTT Broker (pes/cleannode/iot)**

---

### Slide 42 Modification: Implementation Status (Phase 2 - 100% Completed)
*Update the progress bar chart from 40% mobile to 100% full implementation:*

| Module | Completion Status | Validation Note |
| :--- | :---: | :--- |
| **Sensor Data Collection (ESP32)** | **100%** | DHT22, MQ-135, PIR, YF-S201, Reed Switch streaming |
| **MQTT / HiveMQ Transmission** | **100%** | 512-byte buffer handling, topic pes/cleannode/iot |
| **PCI Calculation Engine (ML)** | **100%** | RandomForestRegressor (cleanliness_model.pkl) |
| **Firebase Realtime Database** | **100%** | Direct REST PATCH updates with OAuth2 bearer token |
| **Municipal Admin Web Dashboard** | **100%** | Multi-ward filtering (Wards 153, 111, 80, 151, 84) |
| **Maintenance Auto-Dispatch & SLA** | **100%** | 15-minute SLA timer with auto-escalation ladder |
| **Mobile Application (Kotlin)** | **100%** | Supervisor dashboard, Staff QR scan, Citizen map |

---

### NEW SLIDE 1 (Insert after Slide 42): Mobile Application 100% Implementation
**Slide Title: Mobile Application Architecture & Features (Kotlin / Compose)**
- **Role-Based Experience (4 Distinct User Personas):**
  1. **Municipal Administrator (Web):** City-wide BBMP ward heatmaps and contractor SLA audits.
  2. **Toilet Supervisor (Mobile):** Ward-level oversight, reviews cleaning photo proofs, reallocates duties.
  3. **Cleaning Staff (Mobile):** Entrance door QR code verification, task checklists, photo proof upload.
  4. **Citizen / Public (Mobile):** Locates nearest clean toilets using distance + PCI smart ranking.
- **Key Features Implemented:**
  - **Door QR Verification:** Staff must physically scan the door QR code on-site before checklist unlocks.
  - **Camera Proof of Cleaning:** Before/after cleaning photos uploaded directly to Firebase Storage.
  - **Public vs Private Classification:** Monitored BBMP restrooms show live PCI ratings; unmonitored private restrooms show location only.

---

### NEW SLIDE 2 (Insert after Slide 42): Offline-First Restroom Architecture
**Slide Title: Offline Support via Room SQLite & Background Sync**
- **The Physical Challenge:** Public restrooms in concrete subterranean complexes and urban transit hubs frequently suffer from zero cellular signal (0 bars).
- **The CleanNode Solution:**
  - When connection is lost, all duty status updates and checklist ticks write directly to **Room SQLite Database** (CleanNodeDatabase.kt).
  - The worker sees their assigned tasks and last-known status without crashes or blank screens.
  - Android's WorkManager monitors network state in the background. As soon as the staff member exits the facility and signal returns, the offline queue automatically flushes to Firebase RTDB.

---

### NEW SLIDE 3: Complete Testing & Verification Matrix
**Slide Title: Verification & Testing Results (100% Pass Rate)**

| Test ID | Module | Test Description | Status |
| :---: | :--- | :--- | :---: |
| **TC-1** | Authentication | Dual-layer Firebase Auth with admin JWT token verification | **PASS** |
| **TC-2** | Edge IoT Stream | ESP32 publishing 280-byte JSON telemetry over MQTT | **PASS** |
| **TC-3** | ML Cleanliness | Random Forest 6-feature continuous PCI score (0-100) | **PASS** |
| **TC-4** | Hazard Detection | MQ-135 Gas > 2500 ppm trigger with 3-cycle debounce | **PASS** |
| **TC-5** | Plumbing Anomaly | PIR motion detected with zero water flow (Flush Failure) | **PASS** |
| **TC-6** | Auto-Dispatch | Critical PCI < 20 generates urgent duty with 15-min SLA | **PASS** |
| **TC-7** | Field Proof | Door QR code validation & before/after camera upload | **PASS** |
| **TC-8** | Offline Sync | Room SQLite local queue with WorkManager auto-sync | **PASS** |
| **TC-9** | Ward Navigation | BBMP Administrative Wards (Ward 153, 111, 80) filtering | **PASS** |
| **TC-10**| Reconfiguration | Dynamic threshold modification without server restart | **PASS** |

---

# SECTION 2: LIVE TEST CASE DEMONSTRATION SCRIPT FOR VIVA

When the examiners say: *"Demonstrate a test case live right now!"*

### Option A: The "Bad Smell / Ammonia Hazard" Test Case (TC-4)
1. **Action:** Hold a hand sanitizer bottle or drop 2 cm away from the MQ-135 sensor for 2 seconds.
2. **Terminal Reaction:** Gateway logs Gas: 2800 ppm (> 2500) -> Predicted PCI: 22.4 (Critical) -> HTTP 200 PATCH.
3. **Screen Reaction:** Within 5 seconds, the cubicle turns **RED** on localhost:3000, displays alert **"Bad Smell (High Gas)"**, and drops the PCI gauge.
4. **Key Viva Point to Mention:**
   > *"Notice how the alert doesn't flicker when the sanitizer is removed. CleanNode uses a 3-cycle debounce filter so wind gusts don't oscillate municipal tickets."*

### Option B: The "Flush Failure" Test Case (TC-5)
1. **Action:** Wave your hand across the PIR motion sensor, but do not touch the water flow turbine.
2. **Screen Reaction:** System registers occupancy = 1 and water_flow = 0.0 L, instantly raising alert: **"Flush Issue: Occupancy detected without water flow"**.
3. **Key Viva Point to Mention:**
   > *"CleanNode performs multi-sensor fusion. We correlate human presence with water pulse interrupts to identify valve clogs or dry overhead tanks."*

### Option C: Administrative Ward Filter Test Case (TC-9)
1. **Action:** On localhost:3000/facilities, click **"Ward 153 (South Zone - Jayanagar)"**, then switch to **"Ward 111 (East Zone - Cubbon Park)"**.
2. **Key Viva Point to Mention:**
   > *"The dashboard is tailored exclusively for BBMP Municipal Health Officers to audit ward-level SLA compliance. Operational cleaning duties and door QR check-ins are isolated to the mobile app."*

