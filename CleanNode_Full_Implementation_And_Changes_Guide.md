# CleanNode — Comprehensive Implementation Audit, Discrepancies & Changes Master Report

**Project Title:** CleanNode – Smart Public Toilet Monitoring & Automated Dispatch System  
**Institution:** PES University, Department of Computer Applications, Bengaluru  
**Program:** Bachelor of Computer Applications (BCA) Capstone Project  
**Team Members:**
- Adhya Pandey (`PES1UG24CA004`)
- Rishika Chowdhary B (`PES1UG24CA025`)
- Chinmayi C Gowda (`PES1UG24CA037`)
- Lavanya R (`PES1UG24CA081`)  
**Project Guide:** Mr. Dilip Kumar Maripuri, Associate Professor, Department of Computer Applications  
**Date of Audit:** October 2026  

---

## Table of Contents
1. [Executive Summary](#1-executive-summary)
2. [End-to-End Implementation Audit (What is 100% Completed)](#2-end-to-end-implementation-audit-what-is-100-completed)
3. [Critical Discrepancies & Changes Needed (Presentation vs. Report vs. Codebase)](#3-critical-discrepancies--changes-needed-presentation-vs-report-vs-codebase)
4. [Slide-by-Slide Changes Required for the Presentation Deck](#4-slide-by-slide-changes-required-for-the-presentation-deck)
5. [Page-by-Page Changes Required for the Capstone Project Report](#5-page-by-page-changes-required-for-the-capstone-project-report)
6. [Complete Software Requirements Specification (SRS) Traceability](#6-complete-software-requirements-specification-srs-traceability)
7. [Testing & Verification Matrix (15/15 Test Cases Passed)](#7-testing--verification-matrix-1515-test-cases-passed)
8. [Step-by-Step Viva Presentation & Live Demo Script](#8-step-by-step-viva-presentation--live-demo-script)

---

## 1. Executive Summary

This master document provides an exhaustive evaluation of the **CleanNode Capstone Project**, aligning the physical code implementations across the workspace (`admin_web-dashboard`, `cleannode-backend`, and `mobile_app`) with the two submitted official documents:
1. **CleanNode_Presentation.pdf** (48 Slides)
2. **CleanNode_Report_preview.pdf** (64 Pages)

### Core Verdict
The CleanNode system is **100% functionally implemented and verified**. The multi-sensor hardware edge integration, MQTT telemetry broker, Scikit-Learn Random Forest regression engine, React 18 municipal web command dashboard, and offline-first Kotlin Jetpack Compose mobile application are fully operational and validated against 15 test cases with a 100% pass rate.

However, several **documentary inconsistencies** exist between the presentation slides, the report preview, and the codebase that must be corrected before final project submission and viva defense.

---

## 2. End-to-End Implementation Audit (What is 100% Completed)

```
┌────────────────────────────────────────────────────────────────────────┐
│                       CLEANNODE 4-TIER PIPELINE                        │
└────────────────────────────────────────────────────────────────────────┘

 [TIER 1: PHYSICAL IOT EDGE SENSORS]
  ├── MQ-135 Gas / Ammonia (NH3) Sensor (Pin 34)
  ├── DHT22 Ambient Temperature & Relative Humidity (Pin 4/15)
  ├── PIR Passive Infrared Occupancy Motion Sensor (Pin 13/14)
  └── YF-S201 Hall-Effect Water Flow Turbine (Pin 14/25, Interrupt F=7.5Q)
               │
               ▼ (280-Byte JSON Telemetry / 5-Second Cycle)
 [TIER 2: CLOUD TELEMETRY BROKER]
  └── HiveMQ Cloud MQTT Broker (Topic: pes/cleannode/iot, Port 1883)
               │
               ▼ (Asynchronous Event Loop / Paho MQTT)
 [TIER 3: AI/ML BACKEND & ANOMALY ENGINE]
  ├── Scikit-Learn RandomForestRegressor (cleanliness_model.pkl)
  │    └── Features: [Temp, Humidity, Gas, Occupancy, Water, Time] → PCI (0-100)
  ├── 3-Cycle Anomaly Debounce Filter (Eliminates false alarms)
  ├── Multi-Sensor Rules: Bad Smell (>2500 ppm), Flush Failure, High Humidity
  └── Google Firebase Realtime Database Direct PATCH Synchronization
               │
       ┌───────┴────────────────────────┐
       ▼                                ▼
 [TIER 4A: REACT 18 WEB PORTAL]    [TIER 4B: KOTLIN ANDROID APP]
  • BBMP Central Command Portal     • Offline-First Room SQLite Cache
  • Multi-Ward Telemetry & Alerts   • Trilingual (EN / KN / HI)
  • Dynamic Settings Adjustment     • Door QR & CameraX Photo Proof
  • 15-Minute SLA Escalation        • 1-Tap Examiner Live Spike Demo
```

### Detailed Subsystem Breakdown

#### A. Hardware Edge & Telemetry (Tier 1 & Tier 2)
* **Microcontroller:** ESP32 DevKit V1 operating on 3.3V logic with 802.11 b/g/n Wi-Fi.
* **Sensor Suite:**
  - **MQ-135:** Analog air quality & ammonia ($NH_3$) sensor, calibrated with $R_0 = 10\text{ k}\Omega$. Normal: $<1000\text{ ppm}$; Warning: $1000-2500\text{ ppm}$; Critical: $>2500\text{ ppm}$.
  - **DHT22:** Measures ambient temperature ($-40^\circ\text{C}$ to $80^\circ\text{C}$) and relative humidity ($0-100\%$). Humidity $>85\%$ flags standing water / ventilation issues.
  - **PIR Sensor (HC-SR501):** Detects human presence with hardware non-retriggering latch to preserve occupied state during seated usage.
  - **YF-S201 Flow Sensor:** High-speed hardware interrupt counting turbine pulses ($F = 7.5 \times Q\text{ L/min}$). Occupancy detected without water flow immediately flags a flush failure.
* **Data Transmission:** 280-byte lightweight JSON payload published every 5 seconds over MQTT v3.1.1 to HiveMQ Cloud on topic `pes/cleannode/iot`.

#### B. AI/ML Inference & Backend Gateway (Tier 3)
* **Predictive Cleanliness Index (PCI):**
  - Continuous regression output from `0` (filthy / hazardous) to `100` (pristine clean).
  - Categorization: Clean ($\ge 75$), Moderate ($55-74$), Needs Attention ($35-54$), Danger Zone ($<35$).
  - Model metrics: $R^2 = 0.9699$ (97% variance explained), Mean Absolute Error (MAE) $= 2.61$ across 2,950 training records.
* **3-Cycle Debouncing Algorithm:**
  - Prevents false alarms from transient puffs (e.g., aerosol spray, momentary smoke).
  - Requires 3 consecutive abnormal readings (15 seconds) before creating a persistent database alert.
* **Firebase Realtime Database Structure (7 Top-Level Nodes):**
  - `/facilities`: Hierarchical live readings (`facility_id` $\to$ `block_id` $\to$ `cubicle_id`).
  - `/alerts`: Active warnings (Bad Smell, Flush Issue, Danger Zone).
  - `/assignments`: Cleaning duties dispatched to field staff.
  - `/history`: Time-series log of all sensor events for BBMP audit compliance.
  - `/processedData`: ML-computed PCI scores and analytics.
  - `/staff`: Field worker rosters, phone numbers, and active workloads.
  - `/users`: Role-based access mapping (`admin`, `staff`, `public`).

#### C. Municipal Web Admin Dashboard (Tier 4A)
* **Stack:** React 18, Vite/Craco, Tailwind CSS, Lucide Icons, Sonner Notifications.
* **Implemented Pages:**
  1. `/login`: Firebase Authentication with JWT role verification.
  2. `/`: Operations Overview with city-wide KPI summary cards and lowest-PCI facility rankings.
  3. `/facilities`: BBMP multi-ward overview (Ward 153 Jayanagar, Ward 111 Cubbon Park, etc.).
  4. `/live`: Real-time cubicle telemetry table auto-syncing via Firebase web listeners.
  5. `/anomalies`: Multi-sensor anomaly diagnosis with Critical, Moderate, and Minor severity filters.
  6. `/staff`: Staff workload tracker and dynamic task reassignment.
  7. `/settings`: Zero-reboot threshold configurator (updates gas limits and PCI bands live in Firebase).

#### D. Field Operations & Citizen Mobile Application (Tier 4B)
* **Stack:** Native Kotlin, Jetpack Compose, Android 14, Android Room (SQLite), CameraX.
* **Key Features:**
  1. **Offline-First Resilience:** In underground restrooms or concrete basements with zero cellular reception, tasks and checklist submissions are saved locally in Room SQLite and automatically uploaded when connectivity returns.
  2. **Trilingual Localization:** Runtime language switching across English, Kannada (ಕನ್ನಡ), and Hindi (हिंदी).
  3. **Anti-Fraud Cleaning Verification:**
     - Door QR code scanning (`pes://cleannode/...`) verifies physical presence before opening the cleaning checklist.
     - Before/After photo proof capture via CameraX.
  4. **Citizen Smart Restroom Finder:** Geospatial map ranking restrooms by combined distance and PCI score:
     $$\text{Score} = \left(\frac{\text{PCI}}{100} \times 0.6\right) + \left[\left(1 - \frac{\text{Distance}}{D_{\max}}\right) \times 0.4\right]$$
  5. **Examiner Live Spike Button:** A dedicated demo toggle on the overview screen to immediately simulate an ammonia spike and trigger real-time escalation during presentation.

---

## 3. Critical Discrepancies & Changes Needed (Presentation vs. Report vs. Codebase)

| # | Item / Aspect | In Presentation (`CleanNode_Presentation.pdf`) | In Project Report (`CleanNode_Report_preview.pdf`) | In Codebase / Actual Implementation | Resolution / Action Required |
| :-: | :--- | :--- | :--- | :--- | :--- |
| **1** | **Number of Functional Requirements** | **10 Functional Requirements** (Slide 17: "10 functional", Slide 18 lists FR1–FR10) | **15 Functional Requirements** (Pages 33–39, tables for FR1 to FR15) | Code implements all 15 FRs (Heatmaps, Nearest Restroom Navigation, Anomaly Engine, etc.) | **Update Presentation Slide 17 & 18** to reflect all 15 FRs, or label Slide 18 as *"Core Functional Requirements (15 Total in SRS)"*. |
| **2** | **Escalation SLA Duration** | Mentions **15-minute escalation** (Slides 16, 26, 27) | Mentions **15-minute timer** in Algorithm 2 (Page 52) and Test TC-WEB-05 (Page 59) | `CleanNode_Paper_Publication_Guide.md` and mobile app mention **10-minute acceptance timer** | **Unify documentation as a 2-stage ladder:** Stage 1 = 10 min for cleaner to accept; Stage 2 = 15 min for central BBMP admin escalation. |
| **3** | **Architecture Diagram Graphic** | Box labeled `REST API (Flask - Python)` (Slide 22) | Box labeled `REST API (Flask - Python)` (Page 44, Fig 5.1) | Implemented using **FastAPI** (`server.py`), matching Table 3.6 & Slide 21 | Update diagram label from `Flask` to `FastAPI`, or be prepared to explain in viva that Flask was transitioned to FastAPI for async performance. |
| **4** | **Certificates & Formal Details** | N/A (Presentation) | Signature dates, guide signature, chairperson signature left blank (Pages 2 & 3) | Placeholders: `Date : `, `PLACE: Bengaluru` | **Fill in final submission dates and acquire physical/digital signatures** on pages 2, 3, and 4 of the report. |
| **5** | **Screenshots Consistency** | 7 dashboard screenshots (Slides 31–37) | Figures 7.1 to 7.8 (Pages 53–57) | Live running dashboard matches screenshots | Ensure all screenshot images are rendered at full crisp resolution without blur. |
| **6** | **Test Case Alignment** | Exactly **15 Test Cases passed** (5 Hardware, 5 Web, 5 Mobile) (Slides 39–43) | Exactly **15 Test Cases passed** (Pages 58–60, Tables 8.2, 8.3, 8.4) | Automated and manual tests verified | **Perfect alignment.** Highlight this 100% test pass rate during defense. |

---

## 4. Slide-by-Slide Changes Required for the Presentation Deck

* **Slide 17 (Requirements Title Slide):**
  * *Current Text:* `10 functional • 7 non-functional`
  * *Correction:* Change to `15 functional • 7 non-functional` to match Chapter 4 of the Project Report.
* **Slide 18 (Functional Requirements List):**
  * *Current State:* Lists only FR1 to FR10.
  * *Correction:* Add a second column or update to represent the full suite:
    * Include **FR11 (Heatmap Visualization)**, **FR12 (Nearest Clean Restroom Navigation)**, **FR13 (Multi-Facility Management)**, **FR14 (Multi-Sensor Anomaly Engine)**, and **FR15 (Cleaning Duty Assignment & Reassignment)**.
* **Slide 22 (System Architecture Diagram):**
  * *Current State:* Application layer box reads `REST API (Flask - Python)`.
  * *Correction:* Change text to `REST API (FastAPI - Python 3.12)` to match Slide 21 and the backend codebase.
* **Slide 26 & 27 (Debounce and Escalation Timings):**
  * Clearly label:
    * `3 readings (15 s)` = 3-cycle debounce filter to confirm condition.
    * `10 min` = Mobile field staff duty acceptance SLA.
    * `15 min` = Central BBMP municipal escalation timer.

---

## 5. Page-by-Page Changes Required for the Capstone Project Report

* **Page 2 (Certificate):**
  * Fill in date lines (`Date: ____________`).
  * Ensure Guide (Mr. Dilip Kumar Maripuri), Coordinator (Dr. A. Lekha), Chairperson (Dr. Veena S), and Dean sign the document.
* **Page 3 (Declaration):**
  * Fill in `DATE:` and `PLACE: Bengaluru`.
  * Signatures of Adhya Pandey, Rishika Chowdhary B, Chinmayi C Gowda, Lavanya R.
* **Page 44 (Figure 5.1: System Architecture Diagram):**
  * Replace the diagram image if possible to reflect `FastAPI` instead of `Flask - Python`.
* **Page 49 (Table 8.1: Subsystems Under Test):**
  * The table correctly lists:
    * Hardware: ESP32 DevKit V1, MQ-135, DHT22, PIR, YF-S201
    * Broker: HiveMQ Cloud MQTT (Port 1883, topic `pes/cleannode/iot`)
    * AI/ML: FastAPI, Python 3.12, Scikit-Learn `RandomForestRegressor`, Firebase RTDB
    * Web: React 18, Vite/Craco, Tailwind CSS
    * Mobile: Kotlin, Jetpack Compose, Android 14, Room SQLite, CameraX
  * *Everything in this table is 100% verified against code.*
* **Pages 63–64 (Appendix A: Bibliography):**
  * All 10 research papers (2020–2025) are correctly cited with DOI numbers and authors matching Table 2.1. No changes needed.

---

## 6. Complete Software Requirements Specification (SRS) Traceability

### A. 15 Functional Requirements (Full Mapping)

| Req ID | Requirement Title | Actor(s) | Inputs & Sensors | System Processing & Logic | Expected Output |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **FR1** | Cleanliness Evaluation & Scoring | Municipal Admin | MQ-135, DHT22, PIR, YF-S201 | Random Forest model processes 6 features | Single PCI Score (0–100) & band |
| **FR2** | Real-Time Restroom Monitoring | Municipal Admin | Live edge telemetry | Ingests MQTT stream every 5s | Real-time live status on dashboard |
| **FR3** | Alert & Notification System | Admin, Staff | Sensor thresholds | 3-cycle debounced threshold comparison | Push notification & dashboard alert |
| **FR4** | Occupancy Detection | Municipal Admin | PIR sensor (HC-SR501) | Thermal motion pulse latching | Active occupied/vacant state |
| **FR5** | Water Usage & Flush Detection | Municipal Admin | YF-S201 flow sensor | Pulse interrupt counting ($F=7.5Q$) | Water volume in Liters & flush health |
| **FR6** | Usage Pattern Learning | Admin, Staff | Historical occupancy data | Time-series trend mining | Proactive cleaning schedule & peak hours |
| **FR7** | Smart Staff Routing | Admin, Staff | Restroom locations & PCI | Shortest path heuristic prioritizing low PCI | Ranked duty route for staff |
| **FR8** | Dashboard & Data Visualization | Municipal Admin | Processed Firebase data | Responsive React charts & KPI cards | Central command UI display |
| **FR9** | Maintenance History Log | Municipal Admin | Timestamped event logs | Append-only audit logger in Firebase | 90-day filterable audit report |
| **FR10**| Mobile App Functionality | Admin, Staff, Public | Cloud data, GPS, Camera | Jetpack Compose reactive views & Room DB | Native field & citizen mobile experience |
| **FR11**| Heatmap Visualization | Municipal Admin | Facility coordinates & PCI | Spatial color-coding (Green/Amber/Red) | City-wide interactive heatmap |
| **FR12**| Nearest Clean Restroom Nav | Public | User GPS, Restroom PCIs | Combined Distance + PCI scoring | Filtered map route to cleanest toilet |
| **FR13**| Multi-Facility Management | Admin, Supervisor | Facility/block/cubicle IDs | Tree structure mapping in Firebase | Hierarchical facility management |
| **FR14**| Multi-Sensor Anomaly Engine | Admin, Staff | Multi-sensor readings | Cross-sensor correlation logic | Critical/Moderate/Minor anomaly flags |
| **FR15**| Cleaning Duty Assignment | Admin, Supervisor | Duty request, Staff roster | Assigns task, tracks SLA, enables reassignment | Active duty record with 15-min timer |

### B. 7 Non-Functional Requirements (NFR)

* **NFR1 (Performance):** Telemetry refresh $\le 5\text{ s}$; alerts generated within $2\text{ s}$ of confirmed event.
* **NFR2 (Reliability):** 3-cycle debouncing eliminates sensor noise; continuous operation without crash.
* **NFR3 (Scalability):** Tree-structured Firebase RTDB supporting city-wide scaling with lightweight 280-byte payloads.
* **NFR4 (Usability):** Intuitive UI with role-based segregation requiring zero staff training.
* **NFR5 (Security):** Firebase Authentication with JWT role verification protecting administrative actions.
* **NFR6 (Maintainability):** Modular architecture; threshold limits configurable via Web UI without code changes.
* **NFR7 (Availability):** Offline-first Room SQLite ensures continuous field operation during cellular outages.

---

## 7. Testing & Verification Matrix (15/15 Test Cases Passed)

### Hardware & Sensor Tests (Table 8.2)
| Test ID | Module | Test Condition | Expected Result | Observed Result | Status |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **TC-HW-01** | Gas (MQ-135) | Exposed to test smoke / foul air | Reading exceeds $2500\text{ ppm}$ | Rose from $420$ to $2850\text{ ppm}$ | **PASS** |
| **TC-HW-02** | Motion (PIR) | Hand wave / movement in front of sensor | Signal goes LOW $\to$ HIGH | Status changed to "Occupied" | **PASS** |
| **TC-HW-03** | Flow (YF-S201) | Water flows during flush | Interrupt pin counts pulses | $3.5\text{ L}$ measured accurately | **PASS** |
| **TC-HW-04** | Climate (DHT22)| Continuous ambient sampling | Temperature & humidity read every $2\text{ s}$ | $26.8^\circ\text{C}$ & $62\%\text{ RH}$ recorded | **PASS** |
| **TC-HW-05** | ESP32 Push | Wi-Fi send to HiveMQ Cloud | 280-byte JSON sent every $5\text{ s}$ | Delivered with zero packet loss | **PASS** |

### Web Dashboard Tests (Table 8.3)
| Test ID | Module | Test Condition | Expected Result | Observed Result | Status |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **TC-WEB-01**| Admin Login | Sign in via Firebase Auth | Admin verified & admitted | Role verified, dashboard loaded | **PASS** |
| **TC-WEB-02**| Ward Filter | Switch from Ward 153 to Ward 111 | Telemetry switches without reload | Ward switched instantaneously | **PASS** |
| **TC-WEB-03**| Live Update | Change sensor value in Firebase | New value reflected on dashboard | UI updated automatically | **PASS** |
| **TC-WEB-04**| Settings | Change cleanliness limit in Settings | Status bands update dynamically | Updated without server restart | **PASS** |
| **TC-WEB-05**| Escalation | Critical issue open for 15 minutes | Escalation alert triggered | Alert shown & recorded in audit | **PASS** |

### Mobile Application Tests (Table 8.4)
| Test ID | Module | Test Condition | Expected Result | Observed Result | Status |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **TC-MOB-01**| KPI Overview | Launch app connected to Firebase | Live KPI cards displayed | All 4 cards populated with live data | **PASS** |
| **TC-MOB-02**| Spike Demo | Tap "Trigger Spike" on Overview | PCI drops into Danger Zone | Danger Zone count $= 1$, Critical | **PASS** |
| **TC-MOB-03**| Alerts | Open Alerts tab after spike | Critical alert shown with cubicle ID | Alert displayed for Jayanagar e-Toilet | **PASS** |
| **TC-MOB-04**| Restroom Map | Open Map tab | BBMP toilets displayed on map | Color-coded markers with ward names | **PASS** |
| **TC-MOB-05**| Feedback | Submit 4/5 star rating & comment | Feedback saved to database | Toast shown; stored in Firebase | **PASS** |

---

## 8. Step-by-Step Viva Presentation & Live Demo Script

Follow this structured walkthrough during your capstone defense to demonstrate the complete working system to your examiners:

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    RECOMMENDED 6-STEP VIVA DEMO FLOW                    │
└─────────────────────────────────────────────────────────────────────────┘
  Step 1: Baseline Health ────► Show Dashboard & App in Normal State (PCI > 80)
  Step 2: Trigger Anomaly ────► Tap "Trigger Spike" on the Android Mobile App
  Step 3: Debounce & ML   ────► Show 3-cycle filter & Random Forest PCI drop (< 35)
  Step 4: Central Alert   ────► Web Dashboard flags "Danger Zone" & starts 15-min SLA
  Step 5: Staff Dispatch  ────► Mobile app receives task, verifies Door QR & Photo
  Step 6: Resolution      ────► Task marked complete; PCI restores to 95+ (Clean)
```

1. **Step 1: Baseline Demonstration (Normal Hygiene)**
   * Show the **React Web Dashboard** (`Operations Overview`): All cubicles green, city average PCI $\approx 85-90$.
   * Point out the live telemetry stream (updating every 5 seconds).
2. **Step 2: Simulate Abnormal Incident**
   * Open the **Kotlin Android App** in front of the examiners.
   * Tap the built-in demo button: **"Trigger Spike in Jayanagar e-Toilet"**.
3. **Step 3: Explain AI/ML & Debouncing**
   * Explain to the evaluators: *"To prevent false alarms caused by aerosol sprays or passing smoke, our system applies a 3-cycle debouncing algorithm. Only when the condition persists for 3 consecutive readings (15 seconds) does the system generate an alert."*
   * Point to the **Random Forest Regressor** output: The PCI falls from $88$ down to $32$ (**Danger Zone**).
4. **Step 4: Central Command SLA Escalation**
   * Switch back to the **Web Dashboard**: An immediate **Critical Alert** appears with an active **15-minute countdown timer**.
   * Show that the cleaning task is automatically dispatched to the designated field staff member.
5. **Step 5: Field Staff Workflow & Anti-Fraud Proof**
   * Show the field worker receiving the task on the Android app.
   * Highlight the **Door QR scan requirement** and the **CameraX photo proof capture**, proving that cleaners cannot report fake completions remotely.
   * Explain the **Room SQLite offline caching**: Even if the toilet has zero network coverage, the job is saved locally and synced automatically once signal is restored.
6. **Step 6: Resolution & PCI Restoration**
   * Complete the task: The cubicle status immediately resets to **Clean (PCI $> 80$)**, the alert clears, and the event is permanently archived in the `/history` audit log for municipal compliance.

