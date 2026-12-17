# CleanNode Admin Web Dashboard & Backend Microservices

This directory contains the central municipal command center, REST API microservices, and AI/ML processing pipeline for the **CleanNode Smart Sanitation System**.

---

## 📌 Overview

CleanNode provides municipal authorities (e.g., BBMP Bengaluru) with real-time condition-driven public sanitation management:
* Continuous telemetry ingestion (Ammonia gas levels, temperature, humidity, occupancy, and water flow).
* AI-driven Physical Cleanliness Index (PCI $\in [0, 100]$) computed via Random Forest Regressor.
* Automated 15-minute SLA task dispatch to field staff when cubicles reach critical cleanliness thresholds.
* Real-time geospatial heatmaps and multi-sensor anomaly detection feeds.

---

## 🖥️ Municipal Command Center Screenshot

![CleanNode Municipal Admin Command Center](web_dashboard_preview.png)

---

## 🏗️ Architecture Overview

```mermaid
flowchart LR
    ESP32["IoT Edge (ESP32)"] -->|MQTT / TLS| HiveMQ["HiveMQ Broker"]
    HiveMQ -->|Subscriber| Backend["FastAPI Backend (:8000)"]
    Backend <-->|Inference| ML["Scikit-Learn ML Model (PCI)"]
    Backend <-->|REST / Admin SDK| Firebase["Firebase Realtime DB"]
    Firebase <--> Frontend["React 18 Dashboard (:3000)"]
```

---

## 📁 Submodules

### 1. `backend/` (FastAPI REST Server & Telemetry Processor)
* **Framework:** Python 3.12 / FastAPI / Uvicorn ASGI / Pydantic
* **Key Modules:**
  * `server.py`: RESTful endpoints, Firebase JWT authentication, RBAC, duty dispatch, and debouncing.
  * `mqtt_gateway.py`: HiveMQ Cloud MQTT subscriber client.
  * `firebase_service.py`: Google Firebase Realtime Database SDK client with connection pooling and caching.
  * `simulator.py`: Multi-cubicle edge hardware telemetry simulator fallback.

### 2. `cleannode-backend/` (Scikit-Learn Machine Learning Pipeline)
* **Framework:** Scikit-Learn / NumPy / Pandas
* **Key Modules:**
  * `cleanliness_model.pkl`: Serialized Random Forest Regressor predicting PCI $\in [0, 100]$.
  * `train_model.py`: Script to train the 6-feature Random Forest model.
  * `dataset_generator.py`: Generates calibrated synthetic benchmark telemetry.
  * `sensor_data.csv`: Calibration telemetry dataset.

### 3. `frontend/` (React 18 Command Center)
* **Framework:** React 18 / CRA (Craco) / Tailwind CSS / Leaflet Maps / Recharts
* **Key Features:**
  * Geospatial Ward Heatmap visualizing cleanliness density.
  * Real-time cubicle telemetry gauges (MQ-135 Gas, DHT22 Climate, YF-S201 Water Flow).
  * Multi-sensor anomaly detection stream and supervisor duty dispatch portal.

---

## 🚀 Setup & Execution Steps

### Step 1: Backend Setup
```bash
cd backend

# Create and activate virtual environment
python -m venv .venv
# Windows:
.\.venv\Scripts\activate
# Linux/macOS:
# source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure environment variables
cp .env.example .env
# Place your Firebase Service Account JSON as firebase-service-account.json
# Ensure GOOGLE_APPLICATION_CREDENTIALS points to your service account key in .env

# Run FastAPI server
uvicorn server:app --host 127.0.0.1 --port 8000 --reload
```
* API Documentation: [`http://127.0.0.1:8000/docs`](http://127.0.0.1:8000/docs)

### Step 2: Frontend Setup
```bash
cd ../frontend

# Configure environment variables
cp .env.example .env
# Fill in your Firebase Web App configuration keys in .env

# Install dependencies
npm install

# Start React dev server
npm start
```
* Dashboard URL: [`http://127.0.0.1:3000`](http://127.0.0.1:3000)
* **Default Admin Credentials:**
  * **Email:** `admin@cleannode.com`
  * **Password:** `admin123`

---

## 🔒 Security Note
All environment files (`.env`), Google service accounts (`*service-account*.json`), and Firebase credential files are strictly gitignored and excluded from version control. Never commit live credentials to source control.
