import json
import logging
import math
import os
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Force immediate unbuffered console output
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(line_buffering=True)

import joblib
import pandas as pd
import paho.mqtt.client as mqtt
import requests
import google.auth.transport.requests
from google.oauth2 import service_account
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# CONFIGURATION & LOGGING
# ---------------------------------------------------------------------------

FIREBASE_URL = os.getenv(
    "FIREBASE_URL",
    "https://cleannode-smartsanitation-default-rtdb.firebaseio.com",
).rstrip("/")

MQTT_BROKER = os.getenv("MQTT_BROKER", "broker.hivemq.com")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_TOPIC = os.getenv("MQTT_TOPIC", "pes/cleannode/iot")
MQTT_CLIENT_PREFIX = os.getenv("MQTT_CLIENT_PREFIX", "CleanNode-Gateway")

MODEL_PATH = os.getenv("MODEL_PATH", "cleanliness_model.pkl")

# Firebase REST API timeout in seconds
HTTP_TIMEOUT = int(os.getenv("HTTP_TIMEOUT", "8"))

# Danger & alert thresholds
DANGER_ZONE_PCI = float(os.getenv("DANGER_ZONE_PCI", "20"))
CRITICAL_RISK_SCORE = float(os.getenv("CRITICAL_RISK_SCORE", "80"))

CLEAN_PCI = float(os.getenv("CLEAN_PCI", "75"))
MODERATE_PCI = float(os.getenv("MODERATE_PCI", "55"))
DIRTY_PCI = float(os.getenv("DIRTY_PCI", "35"))

HIGH_GAS = float(os.getenv("HIGH_GAS", "2500"))
ELEVATED_GAS = float(os.getenv("ELEVATED_GAS", "1800"))
HIGH_HUMIDITY = float(os.getenv("HIGH_HUMIDITY", "85"))
HIGH_TEMPERATURE = float(os.getenv("HIGH_TEMPERATURE", "35"))
OVERCROWDED_COUNT = float(os.getenv("OVERCROWDED_COUNT", "3"))
CLEANING_DUE_HOURS = float(os.getenv("CLEANING_DUE_HOURS", "12"))

HISTORY_WINDOW = int(os.getenv("HISTORY_WINDOW", "50"))
ANOMALY_WINDOW = int(os.getenv("ANOMALY_WINDOW", "10"))

AUTO_ASSIGN_CRITICAL = os.getenv("AUTO_ASSIGN_CRITICAL", "true").lower() == "true"

NORMAL_DEBOUNCE_THRESHOLD = 3

# Force StreamHandler to stdout so terminal ALWAYS receives log output
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
    force=True,
)
logger = logging.getLogger("cleannode-gateway")

# Persistent HTTP session with connection pooling
session = requests.Session()
adapter = requests.adapters.HTTPAdapter(pool_connections=20, pool_maxsize=20)
session.mount("https://", adapter)
session.mount("http://", adapter)

# In-memory caches to prevent blocking Firebase calls during sensor bursts
_users_cache: Dict[str, Any] = {"data": None, "ts": 0}
_USERS_CACHE_TTL = 60.0

_normal_reading_counts: Dict[str, int] = {}

# ---------------------------------------------------------------------------
# MODEL LOADER
# ---------------------------------------------------------------------------

model = None

try:
    model_file = Path(MODEL_PATH)
    if not model_file.exists():
        model_file = Path(__file__).resolve().parent / MODEL_PATH
    if model_file.exists():
        model = joblib.load(model_file)
        logger.info("Random Forest PCI model loaded: %s", model_file)
    else:
        logger.warning("Model '%s' not found. Using rule-based fallback.", MODEL_PATH)
except Exception:
    logger.exception("Could not load PCI model. Using fallback.")
    model = None


# ---------------------------------------------------------------------------
# GENERAL HELPERS
# ---------------------------------------------------------------------------

def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def iso_now() -> str:
    return now_utc().isoformat()


def now_ms() -> int:
    return int(time.time() * 1000)


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return float(default)
        number = float(value)
        return number if math.isfinite(number) else float(default)
    except (TypeError, ValueError):
        return float(default)


def safe_int(value: Any, default: int = 0) -> int:
    return int(round(safe_float(value, default)))


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def normalize_id(value: Any, default: str = "") -> str:
    if value is None:
        return default
    text = str(value).strip()
    return text if text else default


_token_cache: Dict[str, Any] = {"token": None, "expiry": 0.0}

def get_firebase_auth_headers() -> Dict[str, str]:
    global _token_cache
    now = time.time()
    if _token_cache["token"] and now < (_token_cache["expiry"] - 60):
        return {"Authorization": f"Bearer {_token_cache['token']}"}

    sa_candidates = [
        os.getenv("GOOGLE_APPLICATION_CREDENTIALS", ""),
        str(Path(__file__).resolve().parent.parent / "backend" / "firebase-service-account.json"),
        str(Path(__file__).resolve().parent / "firebase-service-account.json"),
        str(Path("c:/Users/LENOVO/Desktop/Project/admin_web-dashboard/backend/firebase-service-account.json")),
        "../backend/firebase-service-account.json",
        "backend/firebase-service-account.json",
    ]
    sa_file = next((f for f in sa_candidates if f and os.path.exists(f)), None)
    if not sa_file:
        return {}

    try:
        creds = service_account.Credentials.from_service_account_file(
            sa_file,
            scopes=[
                "https://www.googleapis.com/auth/userinfo.email",
                "https://www.googleapis.com/auth/firebase.database",
            ],
        )
        req = google.auth.transport.requests.Request()
        creds.refresh(req)
        _token_cache["token"] = creds.token
        _token_cache["expiry"] = creds.expiry.timestamp() if creds.expiry else (now + 3500)
        return {"Authorization": f"Bearer {creds.token}"}
    except Exception as exc:
        logger.error("Failed to generate Firebase OAuth token: %s", exc)
        return {}


def firebase_url(path: str) -> str:
    path = path.strip("/")
    return f"{FIREBASE_URL}/{path}.json"


def firebase_get(path: str) -> Any:
    try:
        headers = get_firebase_auth_headers()
        response = session.get(firebase_url(path), headers=headers, timeout=HTTP_TIMEOUT)
        if response.status_code == 200:
            return response.json()
        logger.error("Firebase GET error (%s): HTTP %s - %s", path, response.status_code, response.text[:200])
        return None
    except requests.RequestException as exc:
        logger.error("Firebase GET error (%s): %s", path, exc)
        return None


def firebase_patch(path: str, data: Dict[str, Any]) -> bool:
    try:
        headers = get_firebase_auth_headers()
        response = session.patch(firebase_url(path), json=data, headers=headers, timeout=HTTP_TIMEOUT)
        if response.status_code in (200, 201):
            return True
        logger.error("Firebase PATCH error (%s): HTTP %s - %s", path, response.status_code, response.text[:200])
        return False
    except requests.RequestException as exc:
        logger.error("Firebase PATCH error (%s): %s", path, exc)
        return False


def firebase_put(path: str, data: Any) -> bool:
    try:
        headers = get_firebase_auth_headers()
        response = session.put(firebase_url(path), json=data, headers=headers, timeout=HTTP_TIMEOUT)
        if response.status_code in (200, 201):
            return True
        logger.error("Firebase PUT error (%s): HTTP %s - %s", path, response.status_code, response.text[:200])
        return False
    except requests.RequestException as exc:
        logger.error("Firebase PUT error (%s): %s", path, exc)
        return False


# ---------------------------------------------------------------------------
# PAYLOAD NORMALIZATION
# ---------------------------------------------------------------------------

def normalize_payload(raw: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    if not isinstance(raw, dict):
        return None, "MQTT payload is not a JSON object."

    area_id = normalize_id(raw.get("area_id") or raw.get("areaId") or raw.get("area"), "")
    facility_id = normalize_id(
        raw.get("facility_id") or raw.get("facilityId") or raw.get("toilet_id") or raw.get("toiletId"),
        "",
    )
    block_id = normalize_id(raw.get("block_id") or raw.get("blockId") or raw.get("block"), "")
    cubicle_id = normalize_id(raw.get("cubicle_id") or raw.get("cubicleId") or raw.get("cubicle"), "")

    if block_id.lower() in ("mens", "men", "male"):
        block_id = "Mens"
    elif block_id.lower() in ("womens", "women", "female"):
        block_id = "Womens"

    if cubicle_id:
        c_clean = cubicle_id.strip()
        if c_clean.isdigit():
            cubicle_id = f"Cubicle_{c_clean}"
        elif c_clean.lower().startswith("cubicle"):
            parts = c_clean.split("_") if "_" in c_clean else c_clean.split()
            if len(parts) > 1 and parts[-1].isdigit():
                cubicle_id = f"Cubicle_{parts[-1]}"

    if not area_id and facility_id:
        area_id = facility_id.split("_BBMP_")[0]

    if not facility_id:
        return None, "Missing facility_id in payload."
    if not block_id:
        return None, "Missing block_id in payload."
    if not cubicle_id:
        return None, "Missing cubicle_id in payload."

    temperature = safe_float(raw.get("temperature"), 0)
    humidity = clamp(safe_float(raw.get("humidity"), 0), 0, 100)
    gas = safe_float(raw.get("gas", raw.get("ammonia_level", raw.get("gasLevel", 0))), 0)
    occupancy = max(0, safe_int(raw.get("occupancy_count", raw.get("occupancy", 0))))
    water_flow = max(0.0, safe_float(raw.get("water_flow", raw.get("water", 0)), 0))
    hours_since_cleaned = max(0.0, safe_float(raw.get("hours_since_cleaned"), 0))

    received_at = iso_now()

    normalized = {
        "area_id": area_id,
        "facility_id": facility_id,
        "block_id": block_id,
        "cubicle_id": cubicle_id,
        "temperature": round(temperature, 2),
        "humidity": round(humidity, 2),
        "gas": round(gas, 2),
        "ammonia_level": round(gas, 2),
        "occupancy": occupancy > 0,
        "occupancy_count": occupancy,
        "water_flow": round(water_flow, 2),
        "water_status": "Flushed" if water_flow > 0 else "Not Flushed",
        "hours_since_cleaned": round(hours_since_cleaned, 2),
        "received_at": received_at,
        "timestamp_ms": now_ms(),
        "data_source": "ESP32/MQTT",
    }

    return normalized, None


# ---------------------------------------------------------------------------
# HISTORY
# ---------------------------------------------------------------------------

def history_date_path(date_str: str, area_id: str, facility_id: str, block_id: str, cubicle_id: str) -> str:
    return f"history/{date_str}/{area_id}/{facility_id}/{block_id}/{cubicle_id}"


def get_history(
    area_id: str,
    facility_id: str,
    block_id: str,
    cubicle_id: str,
    limit: int = HISTORY_WINDOW,
) -> List[Dict[str, Any]]:
    today_str = now_utc().strftime("%Y-%m-%d")
    data = firebase_get(history_date_path(today_str, area_id, facility_id, block_id, cubicle_id)) or {}

    rows = []
    if isinstance(data, dict):
        for reading_id, item in data.items():
            if isinstance(item, dict):
                row = dict(item)
                row["_reading_id"] = str(reading_id)
                rows.append(row)

    if len(rows) < limit:
        yesterday_str = (now_utc() - timedelta(days=1)).strftime("%Y-%m-%d")
        y_data = firebase_get(history_date_path(yesterday_str, area_id, facility_id, block_id, cubicle_id)) or {}
        if isinstance(y_data, dict):
            y_rows = []
            for r_id, item in y_data.items():
                if isinstance(item, dict):
                    row = dict(item)
                    row["_reading_id"] = str(r_id)
                    y_rows.append(row)
            y_rows.sort(key=lambda x: str(x.get("timestamp", "")))
            needed = limit - len(rows)
            rows = y_rows[-needed:] + rows

    rows.sort(key=lambda x: str(x.get("timestamp", "")))
    return rows[-limit:]


def write_history(normalized: Dict[str, Any], processed: Dict[str, Any]) -> bool:
    reading_id = now_utc().strftime("%H-%M-%S-%f") + "-" + str(int(time.time() * 1000))[-5:]
    today_str = now_utc().strftime("%Y-%m-%d")

    packet = {
        **normalized,
        "PCI": processed["PCI"],
        "cleanlinessStatus": processed["cleanlinessStatus"],
        "hygieneRisk": processed["hygieneRisk"],
        "alert": processed["alert"]["type"],
        "alertSeverity": processed["alert"]["severity"],
        "timestamp": normalized["received_at"],
        "last_updated": normalized["received_at"],
    }

    path = f"{history_date_path(today_str, normalized['area_id'], normalized['facility_id'], normalized['block_id'], normalized['cubicle_id'])}/{reading_id}"
    return firebase_put(path, packet)


# ---------------------------------------------------------------------------
# PCI CALCULATION & ANALYTICS
# ---------------------------------------------------------------------------

def fallback_pci(data: Dict[str, Any]) -> float:
    gas = safe_float(data.get("gas"))
    humidity = safe_float(data.get("humidity"))
    occupancy = safe_float(data.get("occupancy_count", data.get("occupancy")))
    water = safe_float(data.get("water_flow"))
    hours = safe_float(data.get("hours_since_cleaned"))

    gas_penalty = clamp(gas / 3000.0 * 30.0, 0, 30)
    humidity_penalty = clamp(max(0, humidity - 50) * 0.45, 0, 20)
    occupancy_penalty = clamp(occupancy * 4.0, 0, 20)
    cleaning_penalty = clamp(hours * 1.5, 0, 20)

    score = 100.0 - gas_penalty - humidity_penalty - occupancy_penalty - cleaning_penalty
    if occupancy > 0 and water <= 0:
        score -= 15

    return round(clamp(score, 0, 100), 2)


def calculate_pci(data: Dict[str, Any]) -> Tuple[float, str]:
    if model is not None:
        try:
            features = pd.DataFrame(
                [
                    {
                        "temperature": safe_float(data.get("temperature")),
                        "humidity": safe_float(data.get("humidity")),
                        "gas": safe_float(data.get("gas")),
                        "occupancy": safe_float(data.get("occupancy_count")),
                        "water": safe_float(data.get("water_flow")),
                        "hours_since_cleaned": safe_float(data.get("hours_since_cleaned")),
                    }
                ]
            )
            prediction = float(model.predict(features)[0])
            pci = round(clamp(prediction, 0, 100), 2)
            return pci, "RandomForestRegressor"
        except Exception:
            pass

    return fallback_pci(data), "Rule-based fallback"


def cleanliness_status(pci: float) -> str:
    if pci >= CLEAN_PCI:
        return "Clean"
    if pci >= MODERATE_PCI:
        return "Moderate"
    if pci >= DIRTY_PCI:
        return "Dirty"
    return "Danger Zone"


def detect_alert(data: Dict[str, Any], pci: float, maintenance_risk_score: float) -> Dict[str, Any]:
    gas = safe_float(data.get("gas"))
    occupancy = safe_float(data.get("occupancy_count"))
    water = safe_float(data.get("water_flow"))
    hours = safe_float(data.get("hours_since_cleaned"))
    humidity = safe_float(data.get("humidity"))

    if pci <= DANGER_ZONE_PCI:
        return {
            "active": True,
            "type": "Danger Zone",
            "severity": "Critical",
            "message": f"Critical cleanliness condition detected (PCI {pci:.1f}).",
            "reason": "PCI below danger-zone threshold",
        }
    if gas >= HIGH_GAS:
        return {
            "active": True,
            "type": "Bad Smell",
            "severity": "High",
            "message": f"High gas/ammonia level detected ({gas:.0f}).",
            "reason": "Gas/ammonia above critical threshold",
        }
    if occupancy >= 1 and water <= 0:
        return {
            "active": True,
            "type": "Flush Issue",
            "severity": "High",
            "message": "Occupancy detected but no water flow recorded.",
            "reason": "Flush/water-flow fault",
        }
    if maintenance_risk_score >= CRITICAL_RISK_SCORE:
        return {
            "active": True,
            "type": "Predictive Maintenance",
            "severity": "High",
            "message": "Indicators suggest immediate maintenance is required.",
            "reason": "High predictive maintenance risk",
        }
    if gas >= ELEVATED_GAS:
        return {
            "active": True,
            "type": "Air Quality",
            "severity": "Medium",
            "message": f"Elevated gas/ammonia level detected ({gas:.0f}).",
            "reason": "Gas/ammonia elevated",
        }
    if hours >= CLEANING_DUE_HOURS or pci < MODERATE_PCI:
        return {
            "active": True,
            "type": "Needs Cleaning",
            "severity": "Medium",
            "message": f"Cleanliness requires attention (PCI {pci:.1f}).",
            "reason": "Cleaning threshold exceeded",
        }
    if occupancy > OVERCROWDED_COUNT:
        return {
            "active": True,
            "type": "Overcrowded",
            "severity": "Medium",
            "message": f"High occupancy detected ({occupancy:.0f}).",
            "reason": "Capacity threshold exceeded",
        }
    if humidity >= HIGH_HUMIDITY:
        return {
            "active": True,
            "type": "High Humidity",
            "severity": "Low",
            "message": f"High humidity detected ({humidity:.1f}%).",
            "reason": "Humidity above threshold",
        }
    if safe_float(data.get("temperature")) >= HIGH_TEMPERATURE:
        return {
            "active": True,
            "type": "High Temperature",
            "severity": "Low",
            "message": f"High temperature detected ({data['temperature']:.1f}°C).",
            "reason": "Temperature above threshold",
        }

    return {
        "active": False,
        "type": "None",
        "severity": "None",
        "message": "No active alert.",
        "reason": "",
    }


def predictive_maintenance(data: Dict[str, Any], history: List[Dict[str, Any]], pci: float) -> Dict[str, Any]:
    gas = safe_float(data.get("gas"))
    occupancy = safe_float(data.get("occupancy_count"))
    water = safe_float(data.get("water_flow"))
    hours = safe_float(data.get("hours_since_cleaned"))

    score = 0.0
    reasons: List[str] = []

    if pci <= 20:
        score += 50; reasons.append("Very low cleanliness index")
    elif pci <= 40:
        score += 35; reasons.append("Low cleanliness index")

    if gas >= HIGH_GAS:
        score += 25; reasons.append("High gas/ammonia level")
    elif gas >= ELEVATED_GAS:
        score += 12; reasons.append("Elevated gas/ammonia level")

    if occupancy > 0 and water <= 0:
        score += 25; reasons.append("Possible flush/water-flow problem")

    if hours >= CLEANING_DUE_HOURS:
        score += 15; reasons.append("Cleaning interval exceeded")

    score = round(clamp(score, 0, 100), 2)
    risk = "High" if score >= 70 else ("Medium" if score >= 40 else "Low")

    return {
        "type": "predictive_maintenance",
        "risk": risk,
        "risk_score": score,
        "maintenanceRequired": score >= 40,
        "reasons": reasons if reasons else ["No significant maintenance risk detected"],
        "model_type": "Predictive maintenance analytics",
        "updated_at": iso_now(),
    }


def usage_forecast(data: Dict[str, Any], history: List[Dict[str, Any]]) -> Dict[str, Any]:
    current = safe_float(data.get("occupancy_count"))
    values = [safe_float(item.get("occupancy_count", item.get("occupancy")), 0) for item in history if isinstance(item, dict)]
    values.append(current)

    samples = len(values)
    recent = values[-10:]
    predicted = (sum(recent) / len(recent) * 0.7) + (current * 0.3)

    return {
        "type": "usage_forecast",
        "current_usage": round(current, 2),
        "predicted_usage": round(predicted, 2),
        "trend": "stable",
        "confidence": 85 if samples >= 30 else 50,
        "historical_samples": samples,
        "model_type": "Historical occupancy forecasting",
        "updated_at": iso_now(),
    }


def multisensor_anomaly(data: Dict[str, Any], history: List[Dict[str, Any]], pci: float) -> Dict[str, Any]:
    anomalies: List[str] = []
    score = 0.0

    if safe_float(data.get("gas")) >= HIGH_GAS:
        anomalies.append("High gas/ammonia level"); score += 30
    if safe_float(data.get("humidity")) >= HIGH_HUMIDITY:
        anomalies.append("Abnormally high humidity"); score += 15
    if safe_float(data.get("occupancy_count")) > 0 and safe_float(data.get("water_flow")) <= 0:
        anomalies.append("Occupancy detected but no water flow"); score += 30
    if pci < MODERATE_PCI:
        anomalies.append("Low cleanliness index"); score += 20

    score = round(clamp(score, 0, 100), 2)
    severity = "Critical" if score >= 70 else ("Moderate" if score >= 40 else ("Minor" if score > 0 else "None"))

    return {
        "type": "multisensor_anomaly",
        "anomaly_detected": bool(anomalies),
        "severity": severity,
        "severity_score": score,
        "anomalies": anomalies,
        "sensors_checked": ["temperature", "humidity", "gas", "occupancy", "water_flow", "PCI"],
        "model_type": "Multi-sensor anomaly detection",
        "updated_at": iso_now(),
    }


# ---------------------------------------------------------------------------
# CACHED USERS LOOKUP
# ---------------------------------------------------------------------------

def get_cached_users() -> Dict[str, Any]:
    now = time.time()
    if _users_cache["data"] and (now - _users_cache["ts"] < _USERS_CACHE_TTL):
        return _users_cache["data"]

    users = firebase_get("users") or {}
    if isinstance(users, dict):
        _users_cache["data"] = users
        _users_cache["ts"] = now
        return users
    return _users_cache["data"] or {}


def get_available_staff() -> List[Dict[str, Any]]:
    users = get_cached_users()
    available = []
    for uid, info in users.items():
        if not isinstance(info, dict):
            continue
        if str(info.get("role", "")).lower() != "staff" or info.get("isActive") is False:
            continue

        status = str(info.get("availability", info.get("status", "available"))).lower()
        if status in {"available", "on_duty", "onduty", "active", ""}:
            available.append({
                "uid": str(uid),
                "name": info.get("name", "Staff Member"),
                "email": info.get("email", ""),
                "role": "staff",
            })
    return available


# ---------------------------------------------------------------------------
# ALERTS & ASSIGNMENTS
# ---------------------------------------------------------------------------

def alert_key(facility_id: str, block_id: str, cubicle_id: str, alert_type: str) -> str:
    raw = f"{facility_id}_{block_id}_{cubicle_id}_{alert_type}"
    return "".join(c if c.isalnum() or c == "_" else "_" for c in raw)


def upsert_alert(
    normalized: Dict[str, Any],
    alert: Dict[str, Any],
    pci: float,
    maintenance: Dict[str, Any],
    anomaly: Dict[str, Any],
) -> Optional[str]:
    facility_id = normalized["facility_id"]
    block_id = normalized["block_id"]
    cubicle_id = normalized["cubicle_id"]
    deb_key = f"{facility_id}_{block_id}_{cubicle_id}"

    if not alert["active"] or alert["type"] == "None":
        _normal_reading_counts[deb_key] = _normal_reading_counts.get(deb_key, 0) + 1
        if _normal_reading_counts[deb_key] >= NORMAL_DEBOUNCE_THRESHOLD:
            _normal_reading_counts[deb_key] = 0
            for a_type in ["Danger_Zone", "Bad_Smell", "Flush_Issue", "Needs_Cleaning", "Air_Quality"]:
                aid = alert_key(facility_id, block_id, cubicle_id, a_type)
                existing = firebase_get(f"alerts/{aid}")
                if existing and existing.get("status") == "active":
                    firebase_patch(f"alerts/{aid}", {
                        "status": "resolved",
                        "resolvedAt": iso_now(),
                        "resolvedBy": "gateway",
                        "lastUpdatedAt": iso_now(),
                    })
        return None

    _normal_reading_counts[deb_key] = 0
    alert_id = alert_key(facility_id, block_id, cubicle_id, alert["type"])
    path = f"alerts/{alert_id}"

    packet = {
        "alert_id": alert_id,
        "facility_id": facility_id,
        "area_id": normalized["area_id"],
        "block_id": block_id,
        "cubicle_id": cubicle_id,
        "alert_type": alert["type"],
        "severity": alert["severity"],
        "message": alert["message"],
        "reason": alert["reason"],
        "status": "active",
        "source": "gateway",
        "createdAt": iso_now(),
        "lastUpdatedAt": iso_now(),
        "firstPCI": pci,
        "lastPCI": pci,
        "maintenanceRisk": maintenance["risk"],
        "maintenanceRiskScore": maintenance["risk_score"],
        "anomalySeverity": anomaly["severity"],
    }

    firebase_patch(path, packet)
    return alert_id


def create_critical_assignment(
    normalized: Dict[str, Any],
    alert_id: Optional[str],
    alert: Dict[str, Any],
    pci: float,
    maintenance: Dict[str, Any],
) -> Optional[str]:
    if not AUTO_ASSIGN_CRITICAL or alert["severity"] != "Critical":
        return None

    facility_id = normalized["facility_id"]
    block_id = normalized["block_id"]
    cubicle_id = normalized["cubicle_id"]

    staff_list = get_available_staff()
    selected = staff_list[0] if staff_list else None

    duty_id = f"DUTY-{now_ms()}"

    packet = {
        "duty_id": duty_id,
        "id": duty_id,
        "facility_id": facility_id,
        "area_id": normalized["area_id"],
        "block_id": block_id,
        "cubicle_id": cubicle_id,
        "alert_id": alert_id,
        "alert_type": alert["type"],
        "alert_at_dispatch": alert["message"],
        "priority": "Critical",
        "pci_at_dispatch": pci,
        "maintenance_risk_score": maintenance["risk_score"],
        "assigned_by": "CleanNode Gateway",
        "status": "Dispatched" if selected else "Escalated",
        "staff": selected["name"] if selected else "Unassigned",
        "staff_name": selected["name"] if selected else "Unassigned",
        "assigned_staff_name": selected["name"] if selected else None,
        "staff_uid": selected["uid"] if selected else "",
        "assigned_staff_id": selected["uid"] if selected else None,
        "staff_response": "Pending",
        "assigned_time": iso_now(),
        "assignedAt": iso_now(),
        "createdAt": iso_now(),
        "timeline": [
            {
                "step": "dispatched_to_staff" if selected else "escalated_no_staff",
                "staff": selected["name"] if selected else "System",
                "timestamp": iso_now(),
            }
        ],
    }

    if firebase_put(f"assignments/{duty_id}", packet):
        print(f"\n🚨 [CRITICAL ALERT] Task Auto-Created: {duty_id} -> {facility_id} ({cubicle_id})", flush=True)
        return duty_id

    return None


# ---------------------------------------------------------------------------
# SAFE REALTIME WRITES
# ---------------------------------------------------------------------------

def write_live_data(
    normalized: Dict[str, Any],
    pci: float,
    status: str,
    alert: Dict[str, Any],
    maintenance: Dict[str, Any],
    usage: Dict[str, Any],
    anomaly: Dict[str, Any],
    pci_model_type: str,
    alert_id: Optional[str],
    duty_id: Optional[str],
) -> bool:
    facility_id = normalized["facility_id"]
    block_id = normalized["block_id"]
    cubicle_id = normalized["cubicle_id"]

    packet = {
        "area_id": normalized["area_id"],
        "facility_id": facility_id,
        "block_id": block_id,
        "cubicle_id": cubicle_id,
        "temperature": normalized["temperature"],
        "humidity": normalized["humidity"],
        "gas": normalized["gas"],
        "ammonia_level": normalized["ammonia_level"],
        "occupancy": normalized["occupancy"],
        "occupancy_count": normalized["occupancy_count"],
        "water_flow": normalized["water_flow"],
        "water_status": normalized["water_status"],
        "hours_since_cleaned": normalized["hours_since_cleaned"],
        "PCI": pci,
        "pciScore": pci,
        "cleanlinessStatus": status,
        "hygieneRisk": anomaly["severity"],
        "anomalyDetected": anomaly["anomaly_detected"],
        "maintenanceRequired": maintenance["maintenanceRequired"],
        "recommendedAction": alert["message"] if alert["active"] else "No immediate action required",
        "alert": alert["type"] if alert["active"] else "None",
        "alertSeverity": alert["severity"],
        "alertActive": alert["active"],
        "alertId": alert_id,
        "ml": {
            "pci": {"score": pci, "model_type": pci_model_type},
            "predictive_maintenance": maintenance,
            "usage_forecast": usage,
            "multisensor_anomaly": anomaly,
        },
        "activeDutyId": duty_id,
        "timestamp": normalized["received_at"],
        "last_updated": normalized["received_at"],
        "data_source": normalized["data_source"],
    }

    path = f"facilities/{facility_id}/blocks/{block_id}/cubicles/{cubicle_id}"
    return firebase_patch(path, packet)


def write_processed_data(
    normalized: Dict[str, Any],
    pci: float,
    pci_model_type: str,
    status: str,
    alert: Dict[str, Any],
    maintenance: Dict[str, Any],
    usage: Dict[str, Any],
    anomaly: Dict[str, Any],
    alert_id: Optional[str],
    duty_id: Optional[str],
) -> bool:
    facility_id = normalized["facility_id"]
    block_id = normalized["block_id"]
    cubicle_id = normalized["cubicle_id"]

    packet = {
        "PCI": pci,
        "pciScore": pci,
        "cleanlinessStatus": status,
        "hygieneRisk": anomaly["severity"],
        "anomalyDetected": anomaly["anomaly_detected"],
        "anomaly": anomaly,
        "predictiveMaintenance": maintenance,
        "usageForecast": usage,
        "recommendedAction": alert["message"] if alert["active"] else "No immediate action required",
        "maintenanceRequired": maintenance["maintenanceRequired"],
        "alert": alert["type"] if alert["active"] else "None",
        "alertSeverity": alert["severity"],
        "alertId": alert_id,
        "dutyId": duty_id,
        "pciModel": pci_model_type,
        "lastProcessedAt": iso_now(),
        "source": "CleanNode Gateway",
    }

    path = f"processedData/{facility_id}/{block_id}/{cubicle_id}"
    return firebase_patch(path, packet)


# ---------------------------------------------------------------------------
# PIPELINE ENTRY POINT
# ---------------------------------------------------------------------------

def process_reading(raw: Dict[str, Any]) -> None:
    normalized, error = normalize_payload(raw)
    if normalized is None:
        print(f"\n❌ [REJECTED PACKET]: {error} | Raw: {raw}", flush=True)
        return

    area_id = normalized["area_id"]
    facility_id = normalized["facility_id"]
    block_id = normalized["block_id"]
    cubicle_id = normalized["cubicle_id"]

    history = get_history(area_id, facility_id, block_id, cubicle_id)
    pci, pci_model_type = calculate_pci(normalized)
    status = cleanliness_status(pci)

    maintenance = predictive_maintenance(normalized, history, pci)
    usage = usage_forecast(normalized, history)
    anomaly = multisensor_anomaly(normalized, history, pci)
    alert = detect_alert(normalized, pci, maintenance["risk_score"])

    alert_id = upsert_alert(normalized, alert, pci, maintenance, anomaly)
    duty_id = None
    if alert["active"] and alert["severity"] == "Critical":
        duty_id = create_critical_assignment(normalized, alert_id, alert, pci, maintenance)

    ok1 = write_live_data(
        normalized, pci, status, alert, maintenance, usage, anomaly, pci_model_type, alert_id, duty_id
    )
    ok2 = write_processed_data(
        normalized, pci, pci_model_type, status, alert, maintenance, usage, anomaly, alert_id, duty_id
    )
    ok3 = write_history(
        normalized,
        {
            "PCI": pci,
            "cleanlinessStatus": status,
            "hygieneRisk": anomaly["severity"],
            "alert": alert,
        },
    )

    # DIRECT TERMINAL PRINT (Guaranteed immediate output)
    color = "🟢" if pci >= 75 else ("🟡" if pci >= 55 else ("🟠" if pci >= 35 else "🔴"))
    print("\n" + "=" * 65, flush=True)
    print(f"📡 SENSOR PACKET RECEIVED -> {facility_id} | {block_id} | {cubicle_id}", flush=True)
    print(f"   Temp: {normalized['temperature']}°C | Humidity: {normalized['humidity']}% | Gas: {normalized['gas']} ppm", flush=True)
    print(f"   Water Flow: {normalized['water_flow']} L/min | Occupancy: {normalized['occupancy_count']} | Hours Clean: {normalized['hours_since_cleaned']}h", flush=True)
    print(f"   {color} PCI Score: {pci}/100 ({status}) [{pci_model_type}]", flush=True)
    print(f"   ⚠️  Alert: {alert['type']} (Severity: {alert['severity']})", flush=True)
    if duty_id:
        print(f"   👷 Auto-Dispatched Duty: {duty_id}", flush=True)
    print(f"   ☁️  Firebase Sync Status: {'SUCCESS' if (ok1 and ok2) else 'FAILED'}", flush=True)
    print("=" * 65, flush=True)


# ---------------------------------------------------------------------------
# MQTT EVENT HANDLERS
# ---------------------------------------------------------------------------

def on_connect(client, userdata, flags, reason_code, properties=None):
    if reason_code == 0:
        print(f"\n✅ Connected to MQTT Broker: {MQTT_BROKER}:{MQTT_PORT}", flush=True)
        client.subscribe(MQTT_TOPIC, qos=0)
        print(f"📥 Subscribed to Topic: '{MQTT_TOPIC}' - Waiting for live sensor readings...\n", flush=True)
    else:
        print(f"\n❌ MQTT Connection Failed with code: {reason_code}", flush=True)


def on_message(client, userdata, msg):
    try:
        payload = msg.payload.decode("utf-8")
        raw = json.loads(payload)
        if not isinstance(raw, dict):
            print(f"❌ Invalid MQTT payload: {payload}", flush=True)
            return
        process_reading(raw)
    except Exception as exc:
        print(f"❌ Error parsing MQTT message: {exc}", flush=True)


def create_mqtt_client() -> mqtt.Client:
    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"{MQTT_CLIENT_PREFIX}-{os.getpid()}-{int(time.time()) % 10000}",
    )
    client.on_connect = on_connect
    client.on_message = on_message
    client.reconnect_delay_set(min_delay=1, max_delay=30)
    return client


def main() -> None:
    print("=" * 65, flush=True)
    print("  🚀 CLEANNODE IOT GATEWAY & LIVE SENSOR INGESTION ENGINE", flush=True)
    print(f"  🔗 Firebase RTDB: {FIREBASE_URL}", flush=True)
    print(f"  📡 MQTT Broker:   {MQTT_BROKER}:{MQTT_PORT} (Topic: {MQTT_TOPIC})", flush=True)
    print("=" * 65, flush=True)
    
    client = create_mqtt_client()

    while True:
        try:
            print("Connecting to broker...", flush=True)
            client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
            client.loop_forever(retry_first_connection=True)
        except KeyboardInterrupt:
            print("\nCleanNode Gateway stopped by user.", flush=True)
            break
        except Exception as exc:
            print(f"\n❌ MQTT loop error: {exc}. Retrying in 5 seconds...", flush=True)
            time.sleep(5)


if __name__ == "__main__":
    main()
