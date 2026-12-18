<div align="center">

# 🚹 CleanNode 🚺
### IoT and Machine Learning Based System for Condition-Driven Monitoring of Public Sanitation

[![PES University](https://img.shields.io/badge/PES%20University-BCA%20Capstone%202025--26-003366.svg)](#authors--acknowledgements)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React 18](https://img.shields.io/badge/React-18.x-61DAFB.svg?logo=react&logoColor=black)](https://react.dev/)
[![Kotlin](https://img.shields.io/badge/Kotlin-Jetpack%20Compose-7F52FF.svg?logo=kotlin&logoColor=white)](https://kotlinlang.org/)
[![Firebase](https://img.shields.io/badge/Firebase-Realtime%20Database-FFCA28.svg?logo=firebase&logoColor=black)](https://firebase.google.com/)
[![HiveMQ](https://img.shields.io/badge/HiveMQ-Cloud%20MQTT-F7A827.svg?logo=hivemq&logoColor=black)](https://www.hivemq.com/)
[![Scikit-Learn](https://img.shields.io/badge/Scikit--Learn-Random%20Forest%20PCI-F7931E.svg?logo=scikit-learn&logoColor=white)](https://scikit-learn.org/)

</div>

---

## 📌 Description

**CleanNode** is an end-to-end smart city sanitation monitoring and municipal workforce management system. Traditional municipal public toilets rely on fixed, time-based inspection schedules or reactive public complaints. CleanNode replaces this with an autonomous, **condition-driven IoT and AI ecosystem**:

* **Multi-Sensor Edge Nodes (ESP32):** Continuously monitors ambient air quality (MQ-135 Ammonia/Gas), climate (DHT22 Temperature & Humidity), footfall occupancy (PIR sensor), and flush water flow (YF-S201 pulse turbine).
* **Machine Learning Cleanliness Scoring (PCI):** Uses a trained **Random Forest Regressor** to evaluate a continuous **Physical Cleanliness Index (PCI $\in [0, 100]$)** from incoming sensor streams.
* **Closed-Loop 15-Minute SLA Dispatch:** Automatically creates prioritized cleaning work orders when PCI falls into the danger zone ($\le 40$), routing duties to field workers' mobile devices with escalation timers.
* **Dual Client Ecosystem:** A **React 18 Geospatial Admin Command Center** for municipal authorities and a native **Kotlin Android Mobile Application** with trilingual localization (English, Kannada, Hindi) for field workers, supervisors, and citizens.

---

## 🖥️ Municipal Admin Dashboard Screenshot

Below is a preview of the **CleanNode Municipal Executive Command Center** displaying real-time ward telemetry, facility cleanliness averages, cubicle gauges, anomaly detection feeds, and duty dispatch tracking:

![CleanNode Municipal Admin Command Center](web_dashboard_preview.png)

---

## 🏗️ Architecture Overview

The system operates across a 5-tier architecture ensuring sub-second latency, offline fault tolerance, and horizontal scalability:

```mermaid
flowchart TD
    subgraph L1["1. IoT Edge Hardware Layer"]
        ESP32["ESP32 Microcontroller<br>(DOIT DEVKIT V1)"]
        Sensors["• MQ-135 Gas / Ammonia (ADC)<br>• DHT22 Temp & Humidity (1-Wire)<br>• HC-SR501 PIR Motion (Digital)<br>• YF-S201 Water Flow (ISR Pulse)<br>• Magnetic Door Sensor (Reed Switch)"]
        Sensors --> ESP32
    end

    subgraph L2["2. Telemetry Transport (MQTT)"]
        HiveMQ["HiveMQ Cloud MQTT Broker<br>(broker.hivemq.com:1883)<br>Topic: pes/cleannode/iot"]
    end

    subgraph L3["3. Backend Microservices & AI/ML"]
        FastAPI["FastAPI REST & Telemetry Server (:8000)<br>• JWT Auth & Municipal RBAC<br>• 3-Cycle Moving Average Debouncer<br>• Automated 15-min SLA Duty Dispatcher<br>• Fallback Telemetry Simulator"]
        ML["RandomForestRegressor Model<br>(cleanliness_model.pkl)<br>Inputs: 6 Telemetry Features<br>Output: PCI Cleanliness Index (0-100)"]
        FastAPI <--> ML
    end

    subgraph L4["4. Cloud Persistence"]
        Firebase["Google Firebase Realtime Database<br>• /facilities & /cubicles<br>• /assignments & active duties<br>• /history time-series telemetry"]
    end

    subgraph L5["5. Client Applications"]
        WebDash["React 18 Command Center (:3000)<br>• Ward Heatmap & Telemetry Gauges<br>• Anomaly Stream & SLA Dispatch Portal"]
        MobileApp["Native Android Mobile App (Kotlin)<br>• Staff: 15-min SLA Countdown & Photo Upload<br>• Supervisor: Field Audits & Dispatch<br>• Citizen: Restroom Map & Photo Grievance"]
    end

    ESP32 -- "JSON Telemetry Stream" --> HiveMQ
    HiveMQ --> FastAPI
    FastAPI <--> Firebase
    Firebase <--> WebDash
    Firebase <--> MobileApp
```

---

## ⚙️ Quick Start & Setup Steps

### 1. Prerequisites
* **Python:** 3.11 or 3.12 (`python --version`)
* **Node.js:** v18+ or v20+ (`node --version`, `npm --version`)
* **Android Studio:** Ladybug / Iguana with Android SDK (API Level 24–36)
* **Git:** Standard git client

---

### 2. Backend Setup (FastAPI & AI/ML)

1. Open a terminal and navigate to the backend directory:
   ```bash
   cd admin_web-dashboard/backend
   ```
2. Create and activate a Python virtual environment:
   ```bash
   # Windows (PowerShell):
   python -m venv .venv
   .\.venv\Scripts\activate

   # Linux / macOS:
   python3 -m venv .venv
   source .venv/bin/activate
   ```
3. Install required dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Configure environment variables and credentials:
   ```bash
   # Copy environment template
   cp .env.example .env
   ```
   * Place your Firebase Service Account JSON file as `firebase-service-account.json` in `admin_web-dashboard/backend/`.
   * Open `.env` and set `GOOGLE_APPLICATION_CREDENTIALS` to the path of your service account key.
5. Start the FastAPI backend server:
   ```bash
   uvicorn server:app --host 127.0.0.1 --port 8000 --reload
   ```
   * API documentation will be available at [`http://127.0.0.1:8000/docs`](http://127.0.0.1:8000/docs) (Swagger UI).

---

### 3. Frontend Web Dashboard Setup (React 18)

1. Open a new terminal and navigate to the frontend directory:
   ```bash
   cd admin_web-dashboard/frontend
   ```
2. Configure frontend environment variables:
   ```bash
   cp .env.example .env
   ```
   * Populate your Firebase Web App credentials (`REACT_APP_FIREBASE_API_KEY`, `REACT_APP_FIREBASE_PROJECT_ID`, etc.) and Google Maps API key in `.env`.
3. Install frontend dependencies:
   ```bash
   npm install
   ```
4. Start the React development command center:
   ```bash
   npm start
   ```
5. Open your browser and navigate to [`http://127.0.0.1:3000`](http://127.0.0.1:3000).
   * Sign in using a Firebase Authentication admin account configured in your own project (ensure the user's custom role claim or admin email rule in `backend/auth.py` is set up in Firebase).

---

### 4. Native Android Mobile App Setup (Kotlin)

1. Open **Android Studio**.
2. Select **File > Open** and select the `mobile_app` folder.
3. Configure the mobile environment file:
   ```bash
   cd mobile_app
   cp .env.example .env
   ```
   * Set `MAPS_API_KEY` and `GEMINI_API_KEY` in `mobile_app/.env`.
   * Place your `google-services.json` inside `mobile_app/app/`.
4. Allow Gradle to synchronize dependencies.
5. Connect an Android device (with USB debugging enabled) or start an Android Emulator (API 31+).
6. Click **Run 'app'** (`Shift + F10`) to build and launch the application.

---

### 5. Telemetry Simulator (Optional Hardware Fallback)

To simulate live ESP32 edge telemetry streaming into the system without physical hardware:
```bash
cd admin_web-dashboard/backend
python -c "import simulator; print(simulator.build_snapshot()['source'])"
```
The backend automatically falls back to this simulator whenever live Firebase hardware telemetry is offline.

---

## 🧪 QA & Automated Testing

CleanNode includes an automated Python test suite (`unittest` + FastAPI `TestClient`) and a structured manual/integration test matrix covering IoT telemetry thresholds, Random Forest PCI scoring, Firebase RBAC authentication, REST API error handling, and Android/Web workflows:

* **Test Case Matrix:** [`QA_TEST_CASES.md`](QA_TEST_CASES.md)
* **Automated Test Suite:** [`admin_web-dashboard/backend/tests/test_cleannode_suite.py`](admin_web-dashboard/backend/tests/test_cleannode_suite.py)

```bash
cd admin_web-dashboard/backend
python -m unittest tests/test_cleannode_suite.py -v
```

---

## 👥 Authors & Acknowledgements

Developed as a BCA Capstone Project at **PES University**, Bengaluru:

| Student Name | Student Registration Number (SRN) | Project Contribution Focus |
| :--- | :--- | :--- |
| **Adhya Pandey** | `PES1UG24CA004` | Machine Learning Modeling, Anomaly Detection & Testing |
| **Rishika Chowdhary B** | `PES1UG24CA025` | Hardware Interfacing, MQTT Gateway & Telemetry Debouncing |
| **Chinmayi C Gowda** | `PES1UG24CA037` | System Architecture, React Dashboard & Cloud Database Integration |
| **Lavanya R** | `PES1UG24CA081` | Android Mobile Application, Trilingual UI & Grievance Redressal |

### Faculty Guide
* **Mr. Dilip Kumar Maripuri**, Associate Professor, Department of Computer Applications, PES University, Bengaluru.

---

## 📜 Security & License
All sensitive API keys, Firebase service account credentials, and environment files (`.env`, `google-services.json`, `*service-account*.json`) are strictly gitignored and excluded from version control. 

This repository is submitted in partial fulfillment of the requirements for the degree of Bachelor of Computer Applications (BCA) at PES University. All rights reserved © 2025–2026 CleanNode Team.
