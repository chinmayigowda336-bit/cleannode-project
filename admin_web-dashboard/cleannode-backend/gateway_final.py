import json
import logging
import math
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import pandas as pd
import paho.mqtt.client as mqtt
import requests
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# CONFIGURATION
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

# Firebase REST API timeout.
HTTP_TIMEOUT = int(os.getenv("HTTP_TIMEOUT", "10"))

# How long a matching condition must remain present before creating a
# critical staff assignment. This avoids dispatching staff because of a
# single noisy reading.
DANGER_ZONE_PCI = float(os.getenv("DANGER_ZONE_PCI", "20"))
CRITICAL_RISK_SCORE = float(os.getenv("CRITICAL_RISK_SCORE", "80"))

# Cleaning status thresholds. These are status thresholds, not necessarily
# alert thresholds.
CLEAN_PCI = float(os.getenv("CLEAN_PCI", "75"))
MODERATE_PCI = float(os.getenv("MODERATE_PCI", "55"))
DIRTY_PCI = float(os.getenv("DIRTY_PCI", "35"))

# Alert thresholds.
HIGH_GAS = float(os.getenv("HIGH_GAS", "2500"))
ELEVATED_GAS = float(os.getenv("ELEVATED_GAS", "1800"))
HIGH_HUMIDITY = float(os.getenv("HIGH_HUMIDITY", "85"))
HIGH_TEMPERATURE = float(os.getenv("HIGH_TEMPERATURE", "35"))
OVERCROWDED_COUNT = float(os.getenv("OVERCROWDED_COUNT", "3"))
CLEANING_DUE_HOURS = float(os.getenv("CLEANING_DUE_HOURS", "12"))

# Number of recent history readings used by the analytics.
HISTORY_WINDOW = int(os.getenv("HISTORY_WINDOW", "50"))
ANOMALY_WINDOW = int(os.getenv("ANOMALY_WINDOW", "10"))

# If true, the gateway can assign a staff member for a new critical condition.
AUTO_ASSIGN_CRITICAL = os.getenv("AUTO_ASSIGN_CRITICAL", "true").lower() == "true"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger("cleannode-gateway")

session = requests.Session()

# ---------------------------------------------------------------------------
# MODEL
# ---------------------------------------------------------------------------

model = None

try:
    model_file = Path(MODEL_PATH)
    if model_file.exists():
        model = joblib.load(model_file)
        logger.info("Random Forest PCI model loaded: %s", MODEL_PATH)
    else:
        logger.warning(
            "ML model file '%s' was not found. Using clearly labelled "
            "rule-based fallback PCI calculation.",
            MODEL_PATH,
        )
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


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return float(default)
        number = float(value)
        if not math.isfinite(number):
            return float(default)
        return number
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


def firebase_url(path: str) -> str:
    path = path.strip("/")
    return f"{FIREBASE_URL}/{path}.json"


def firebase_get(path: str) -> Any:
    try:
        response = session.get(firebase_url(path), timeout=HTTP_TIMEOUT)
        if response.status_code != 200:
            logger.warning(
                "Firebase GET failed: %s -> HTTP %s",
                path,
                response.status_code,
            )
            return None
        return response.json()
    except requests.RequestException as exc:
        logger.error("Firebase GET error for %s: %s", path, exc)
        return None


def firebase_put(path: str, data: Any) -> bool:
    try:
        response = session.put(
            firebase_url(path),
            json=data,
            timeout=HTTP_TIMEOUT,
        )
        if response.status_code in (200, 201):
            return True

        logger.error(
            "Firebase PUT failed: %s -> HTTP %s %s",
            path,
            response.status_code,
            response.text[:300],
        )
        return False
    except requests.RequestException as exc:
        logger.error("Firebase PUT error for %s: %s", path, exc)
        return False


def firebase_patch(path: str, data: Dict[str, Any]) -> bool:
    try:
        response = session.patch(
            firebase_url(path),
            json=data,
            timeout=HTTP_TIMEOUT,
        )
        if response.status_code in (200, 201):
            return True

        logger.error(
            "Firebase PATCH failed: %s -> HTTP %s %s",
            path,
            response.status_code,
            response.text[:300],
        )
        return False
    except requests.RequestException as exc:
        logger.error("Firebase PATCH error for %s: %s", path, exc)
        return False


def firebase_post(path: str, data: Any) -> Optional[str]:
    try:
        response = session.post(
            firebase_url(path),
            json=data,
            timeout=HTTP_TIMEOUT,
        )
        if response.status_code in (200, 201):
            result = response.json() or {}
            return result.get("name")

        logger.error(
            "Firebase POST failed: %s -> HTTP %s %s",
            path,
            response.status_code,
            response.text[:300],
        )
    except requests.RequestException as exc:
        logger.error("Firebase POST error for %s: %s", path, exc)

    return None


# ---------------------------------------------------------------------------
# MQTT -> CANONICAL CLEANNODE PAYLOAD
# ---------------------------------------------------------------------------

def normalize_payload(raw: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """
    Accept the exact current ESP32 payload and also tolerate the older
    CleanNode field names used by earlier sketches.
    """
    if not isinstance(raw, dict):
        return None, "MQTT payload is not a JSON object."

    area_id = normalize_id(raw.get("area_id"), "")
    facility_id = normalize_id(raw.get("facility_id"), "")
    block_id = normalize_id(raw.get("block_id"), "")
    cubicle_id = normalize_id(raw.get("cubicle_id"), "")

    # Current ESP32 names are preferred.
    # Older sketch names remain supported for backward compatibility.
    if not facility_id:
        facility_id = normalize_id(raw.get("toilet_id"), "")
    if not block_id:
        block_id = "Unknown"
    if not cubicle_id:
        cubicle_id = "Cubicle_1"
    if not area_id:
        area_id = normalize_id(raw.get("area"), "Unknown")

    if not facility_id:
        return None, "Missing facility_id/toilet_id."

    temperature = safe_float(raw.get("temperature"), 0)
    humidity = clamp(safe_float(raw.get("humidity"), 0), 0, 100)

    gas = safe_float(
        raw.get("ammonia_level", raw.get("gas", raw.get("gasLevel", 0))),
        0,
    )

    occupancy = max(
        0,
        safe_int(
            raw.get(
                "occupancy_count",
                raw.get("occupancy", 0),
            )
        ),
    )

    water_flow = max(
        0.0,
        safe_float(
            raw.get(
                "water_flow",
                raw.get("water", 0),
            ),
            0,
        ),
    )

    hours_since_cleaned = max(
        0.0,
        safe_float(raw.get("hours_since_cleaned"), 0),
    )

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
        "occupancy": occupancy,
        "occupancy_count": occupancy,
        "water_flow": round(water_flow, 2),
        "water_status": "Flushed" if water_flow > 0 else "Not Flushed",
        "hours_since_cleaned": round(hours_since_cleaned, 2),
        "received_at": received_at,
        "data_source": "ESP32/MQTT",
    }

    return normalized, None


# ---------------------------------------------------------------------------
# HISTORY
# ---------------------------------------------------------------------------

def history_path(
    area_id: str,
    facility_id: str,
    block_id: str,
    cubicle_id: str,
) -> str:
    date_key = now_utc().strftime("%Y-%m-%d")
    return (
        f"history/{date_key}/{area_id}/{facility_id}/"
        f"{block_id}/{cubicle_id}"
    )


def get_history(
    area_id: str,
    facility_id: str,
    block_id: str,
    cubicle_id: str,
    limit: int = HISTORY_WINDOW,
) -> List[Dict[str, Any]]:
    data = firebase_get(
        history_path(area_id, facility_id, block_id, cubicle_id)
    )

    if not isinstance(data, dict):
        return []

    rows = []
    for reading_id, item in data.items():
        if isinstance(item, dict):
            row = dict(item)
            row["_reading_id"] = str(reading_id)
            rows.append(row)

    # Firebase keys are chronological because the gateway uses UTC
    # timestamps/reading IDs. Sort defensively by timestamp.
    rows.sort(key=lambda x: str(x.get("timestamp", "")))
    return rows[-limit:]


def write_history(
    normalized: Dict[str, Any],
    processed: Dict[str, Any],
) -> bool:
    reading_id = (
        now_utc().strftime("%H-%M-%S-%f")
        + "-"
        + str(int(time.time() * 1000))[-5:]
    )

    packet = {
        **normalized,
        "PCI": processed["PCI"],
        "cleanlinessStatus": processed["cleanlinessStatus"],
        "hygieneRisk": processed["hygieneRisk"],
        "alert": processed["alert"]["type"],
        "alertSeverity": processed["alert"]["severity"],
        "timestamp": iso_now(),
    }

    path = (
        f"{history_path(
            normalized['area_id'],
            normalized['facility_id'],
            normalized['block_id'],
            normalized['cubicle_id'],
        )}/{reading_id}"
    )

    return firebase_put(path, packet)


# ---------------------------------------------------------------------------
# PCI
# ---------------------------------------------------------------------------

def fallback_pci(data: Dict[str, Any]) -> float:
    """
    Transparent fallback only.

    This is NOT presented as a trained ML model. It provides a stable demo
    score when cleanliness_model.pkl is unavailable.
    """
    gas = safe_float(data.get("gas"))
    humidity = safe_float(data.get("humidity"))
    occupancy = safe_float(data.get("occupancy"))
    water = safe_float(data.get("water_flow"))
    hours = safe_float(data.get("hours_since_cleaned"))

    # Gas is normalized so a 0-3000 demo range does not immediately collapse
    # every score to zero.
    gas_penalty = clamp(gas / 3000.0 * 30.0, 0, 30)
    humidity_penalty = clamp(max(0, humidity - 50) * 0.45, 0, 20)
    occupancy_penalty = clamp(occupancy * 4.0, 0, 20)
    cleaning_penalty = clamp(hours * 1.5, 0, 20)

    score = 100.0
    score -= gas_penalty
    score -= humidity_penalty
    score -= occupancy_penalty
    score -= cleaning_penalty

    if occupancy > 0 and water <= 0:
        score -= 15

    return round(clamp(score, 0, 100), 2)


def calculate_pci(data: Dict[str, Any]) -> Tuple[float, str]:
    features = pd.DataFrame(
        [
            {
                "temperature": safe_float(data.get("temperature")),
                "humidity": safe_float(data.get("humidity")),
                "gas": safe_float(data.get("gas")),
                "occupancy": safe_float(data.get("occupancy")),
                "water": safe_float(data.get("water_flow")),
                "hours_since_cleaned": safe_float(
                    data.get("hours_since_cleaned")
                ),
            }
        ]
    )

    if model is not None:
        try:
            prediction = float(model.predict(features)[0])
            pci = round(clamp(prediction, 0, 100), 2)
            return pci, "RandomForestRegressor"
        except Exception:
            logger.exception("Random Forest prediction failed; using fallback.")

    return fallback_pci(data), "Rule-based fallback (model unavailable)"


def cleanliness_status(pci: float) -> str:
    if pci >= CLEAN_PCI:
        return "Clean"
    if pci >= MODERATE_PCI:
        return "Moderate"
    if pci >= DIRTY_PCI:
        return "Dirty"
    return "Danger Zone"


# ---------------------------------------------------------------------------
# ALERT ENGINE
# ---------------------------------------------------------------------------

def detect_alert(
    data: Dict[str, Any],
    pci: float,
    maintenance_risk_score: float,
) -> Dict[str, Any]:
    gas = safe_float(data.get("gas"))
    occupancy = safe_float(data.get("occupancy"))
    water = safe_float(data.get("water_flow"))
    hours = safe_float(data.get("hours_since_cleaned"))
    humidity = safe_float(data.get("humidity"))

    # Highest-priority condition wins. This avoids multiple contradictory
    # alerts being emitted for one reading.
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
            "message": "Occupancy detected but no water flow was recorded.",
            "reason": "Possible flush/water-flow fault",
        }

    if maintenance_risk_score >= CRITICAL_RISK_SCORE:
        return {
            "active": True,
            "type": "Predictive Maintenance",
            "severity": "High",
            "message": "Multiple indicators suggest maintenance is required.",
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

    if hours >= CLEANING_DUE_HOURS:
        return {
            "active": True,
            "type": "Needs Cleaning",
            "severity": "Medium",
            "message": f"Cleaning has been due for about {hours:.1f} hours.",
            "reason": "Cleaning interval exceeded",
        }

    if pci < MODERATE_PCI:
        return {
            "active": True,
            "type": "Needs Cleaning",
            "severity": "Medium",
            "message": f"Cleanliness requires attention (PCI {pci:.1f}).",
            "reason": "PCI below moderate threshold",
        }

    if occupancy > OVERCROWDED_COUNT:
        return {
            "active": True,
            "type": "Overcrowded",
            "severity": "Medium",
            "message": f"High occupancy detected ({occupancy:.0f}).",
            "reason": "Occupancy above configured capacity threshold",
        }

    if humidity >= HIGH_HUMIDITY:
        return {
            "active": True,
            "type": "High Humidity",
            "severity": "Low",
            "message": f"High humidity detected ({humidity:.1f}%).",
            "reason": "Humidity above configured threshold",
        }

    if safe_float(data.get("temperature")) >= HIGH_TEMPERATURE:
        return {
            "active": True,
            "type": "High Temperature",
            "severity": "Low",
            "message": f"High temperature detected ({data['temperature']:.1f}°C).",
            "reason": "Temperature above configured threshold",
        }

    return {
        "active": False,
        "type": "Normal",
        "severity": "None",
        "message": "No active alert.",
        "reason": "",
    }


# ---------------------------------------------------------------------------
# PREDICTIVE MAINTENANCE
# ---------------------------------------------------------------------------

def predictive_maintenance(
    data: Dict[str, Any],
    history: List[Dict[str, Any]],
    pci: float,
) -> Dict[str, Any]:
    gas = safe_float(data.get("gas"))
    humidity = safe_float(data.get("humidity"))
    occupancy = safe_float(data.get("occupancy"))
    water = safe_float(data.get("water_flow"))
    hours = safe_float(data.get("hours_since_cleaned"))

    score = 0.0
    reasons: List[str] = []

    if pci <= 20:
        score += 50
        reasons.append("Very low cleanliness index")
    elif pci <= 40:
        score += 35
        reasons.append("Low cleanliness index")
    elif pci <= 60:
        score += 15
        reasons.append("Moderate cleanliness index")

    if gas >= HIGH_GAS:
        score += 25
        reasons.append("High gas/ammonia level")
    elif gas >= ELEVATED_GAS:
        score += 12
        reasons.append("Elevated gas/ammonia level")

    if humidity >= HIGH_HUMIDITY:
        score += 10
        reasons.append("High humidity")

    if occupancy > OVERCROWDED_COUNT:
        score += 10
        reasons.append("High occupancy")

    if occupancy > 0 and water <= 0:
        score += 25
        reasons.append("Possible flush/water-flow problem")

    if hours >= CLEANING_DUE_HOURS:
        score += 15
        reasons.append("Cleaning interval exceeded")
    elif hours >= 8:
        score += 7
        reasons.append("Cleaning due soon")

    abnormal = 0
    for item in history[-ANOMALY_WINDOW:]:
        item_gas = safe_float(item.get("gas", item.get("ammonia_level")))
        item_occ = safe_float(item.get("occupancy", item.get("occupancy_count")))
        item_water = safe_float(item.get("water_flow", item.get("water")))

        if item_gas >= HIGH_GAS:
            abnormal += 1
        if item_occ > 0 and item_water <= 0:
            abnormal += 1

    if abnormal >= 4:
        score += 15
        reasons.append("Repeated abnormal sensor readings")

    score = round(clamp(score, 0, 100), 2)

    if score >= 70:
        risk = "High"
    elif score >= 40:
        risk = "Medium"
    else:
        risk = "Low"

    if not reasons:
        reasons.append("No significant maintenance risk detected")

    return {
        "type": "predictive_maintenance",
        "risk": risk,
        "risk_score": score,
        "maintenanceRequired": score >= 40,
        "reasons": reasons,
        "model_type": "Prototype predictive maintenance analytics",
        "updated_at": iso_now(),
    }


# ---------------------------------------------------------------------------
# USAGE / FOOTFALL FORECAST
# ---------------------------------------------------------------------------

def usage_forecast(
    data: Dict[str, Any],
    history: List[Dict[str, Any]],
) -> Dict[str, Any]:
    current = safe_float(data.get("occupancy"))

    values: List[float] = []
    for item in history:
        if not isinstance(item, dict):
            continue
        value = safe_float(
            item.get("occupancy", item.get("occupancy_count")),
            -1,
        )
        if value >= 0:
            values.append(value)

    # Include the current reading.
    values.append(current)

    samples = len(values)

    if samples == 0:
        return {
            "type": "usage_forecast",
            "current_usage": current,
            "predicted_usage": current,
            "trend": "stable",
            "confidence": 20,
            "historical_samples": 0,
            "model_type": "Prototype historical occupancy forecasting",
            "updated_at": iso_now(),
        }

    recent = values[-10:]
    recent_average = sum(recent) / len(recent)
    predicted = (recent_average * 0.7) + (current * 0.3)

    if samples >= 20:
        previous = values[-20:-10]
    elif samples >= 5:
        previous = values[:-5]
    else:
        previous = []

    if previous:
        previous_average = sum(previous) / len(previous)
        if recent_average > previous_average * 1.10:
            trend = "rising"
        elif recent_average < previous_average * 0.90:
            trend = "falling"
        else:
            trend = "stable"
    else:
        trend = "stable"

    if samples >= 50:
        confidence = 90
    elif samples >= 30:
        confidence = 80
    elif samples >= 20:
        confidence = 70
    elif samples >= 10:
        confidence = 55
    elif samples >= 5:
        confidence = 40
    else:
        confidence = 30

    return {
        "type": "usage_forecast",
        "current_usage": round(current, 2),
        "predicted_usage": round(predicted, 2),
        "trend": trend,
        "confidence": confidence,
        "historical_samples": samples,
        "model_type": "Prototype historical occupancy forecasting",
        "updated_at": iso_now(),
    }


# ---------------------------------------------------------------------------
# MULTI-SENSOR ANOMALY DETECTION
# ---------------------------------------------------------------------------

def multisensor_anomaly(
    data: Dict[str, Any],
    history: List[Dict[str, Any]],
    pci: float,
) -> Dict[str, Any]:
    temperature = safe_float(data.get("temperature"))
    humidity = safe_float(data.get("humidity"))
    gas = safe_float(data.get("gas"))
    occupancy = safe_float(data.get("occupancy"))
    water = safe_float(data.get("water_flow"))

    anomalies: List[str] = []
    severity_score = 0.0

    if gas >= HIGH_GAS:
        anomalies.append("High gas/ammonia level")
        severity_score += 30
    elif gas >= ELEVATED_GAS:
        anomalies.append("Elevated gas/ammonia level")
        severity_score += 15

    if humidity >= HIGH_HUMIDITY:
        anomalies.append("Abnormally high humidity")
        severity_score += 15

    if temperature >= HIGH_TEMPERATURE:
        anomalies.append("High temperature")
        severity_score += 10

    if occupancy > OVERCROWDED_COUNT:
        anomalies.append("High occupancy")
        severity_score += 20

    if occupancy > 0 and water <= 0:
        anomalies.append("Occupancy detected but no water flow")
        severity_score += 30

    if pci < MODERATE_PCI:
        anomalies.append("Low cleanliness index")
        severity_score += 20

    gas_values = [
        safe_float(item.get("gas", item.get("ammonia_level")), -1)
        for item in history[-ANOMALY_WINDOW:]
        if isinstance(item, dict)
    ]
    gas_values = [x for x in gas_values if x >= 0]

    if gas_values:
        average_gas = sum(gas_values) / len(gas_values)
        if gas > max(500, average_gas * 1.5):
            anomalies.append("Sudden gas increase compared with history")
            severity_score += 20

    severity_score = round(clamp(severity_score, 0, 100), 2)

    if severity_score >= 70:
        severity = "Critical"
    elif severity_score >= 40:
        severity = "Moderate"
    elif severity_score > 0:
        severity = "Minor"
    else:
        severity = "None"

    return {
        "type": "multisensor_anomaly",
        "anomaly_detected": bool(anomalies),
        "severity": severity,
        "severity_score": severity_score,
        "anomalies": anomalies,
        "sensors_checked": [
            "temperature",
            "humidity",
            "gas",
            "occupancy",
            "water_flow",
            "PCI",
        ],
        "model_type": "Prototype multi-sensor anomaly detection",
        "updated_at": iso_now(),
    }


# ---------------------------------------------------------------------------
# ALERT LIFECYCLE
# ---------------------------------------------------------------------------

def alert_key(
    facility_id: str,
    block_id: str,
    cubicle_id: str,
    alert_type: str,
) -> str:
    # Firebase-safe key.
    raw = f"{facility_id}_{block_id}_{cubicle_id}_{alert_type}"
    return (
        raw.replace("/", "_")
        .replace(".", "_")
        .replace("#", "_")
        .replace("$", "_")
        .replace("[", "_")
        .replace("]", "_")
        .replace(" ", "_")
    )


def find_active_alerts(
    facility_id: str,
    block_id: str,
    cubicle_id: str,
) -> Dict[str, Dict[str, Any]]:
    alerts = firebase_get("alerts")
    if not isinstance(alerts, dict):
        return {}

    result = {}
    for key, item in alerts.items():
        if not isinstance(item, dict):
            continue

        if (
            item.get("facility_id") == facility_id
            and item.get("block_id") == block_id
            and item.get("cubicle_id") == cubicle_id
            and item.get("status") == "active"
        ):
            result[key] = item

    return result


def resolve_alerts_when_normal(
    facility_id: str,
    block_id: str,
    cubicle_id: str,
    current_alert_type: str,
) -> None:
    active = find_active_alerts(facility_id, block_id, cubicle_id)

    for alert_id, alert in active.items():
        if alert.get("alert_type") == current_alert_type:
            continue

        # Do not automatically resolve a manually created complaint/task
        # alert unless it was generated by the sensor gateway.
        if alert.get("source") != "gateway":
            continue

        firebase_patch(
            f"alerts/{alert_id}",
            {
                "status": "resolved",
                "resolvedAt": iso_now(),
                "resolvedBy": "gateway",
                "lastUpdatedAt": iso_now(),
            },
        )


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

    if not alert["active"]:
        resolve_alerts_when_normal(
            facility_id,
            block_id,
            cubicle_id,
            "Normal",
        )
        return None

    alert_id = alert_key(
        facility_id,
        block_id,
        cubicle_id,
        alert["type"],
    )

    path = f"alerts/{alert_id}"
    existing = firebase_get(path)

    if isinstance(existing, dict) and existing.get("status") == "active":
        patch = {
            "lastUpdatedAt": iso_now(),
            "lastPCI": pci,
            "latestMessage": alert["message"],
            "severity": alert["severity"],
            "occurrenceCount": safe_int(
                existing.get("occurrenceCount"), 1
            ) + 1,
        }
        firebase_patch(path, patch)
        return alert_id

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
        "resolvedAt": None,
        "firstPCI": pci,
        "lastPCI": pci,
        "maintenanceRisk": maintenance["risk"],
        "maintenanceRiskScore": maintenance["risk_score"],
        "anomalySeverity": anomaly["severity"],
        "occurrenceCount": 1,
    }

    # Write one canonical alert.
    if not firebase_put(path, packet):
        return None

    # If a new alert of this type exists, resolve older sensor-generated
    # alert types for the same cubicle to keep the mobile/dashboard view
    # clean and unambiguous.
    active = find_active_alerts(facility_id, block_id, cubicle_id)
    for old_id, old in active.items():
        if old_id == alert_id:
            continue
        if old.get("source") == "gateway":
            firebase_patch(
                f"alerts/{old_id}",
                {
                    "status": "superseded",
                    "supersededAt": iso_now(),
                    "supersededBy": alert_id,
                },
            )

    return alert_id


# ---------------------------------------------------------------------------
# STAFF / SUPERVISOR / ADMIN LOOKUP
# ---------------------------------------------------------------------------

def get_users_by_role(role: str) -> List[Dict[str, Any]]:
    users = firebase_get("users")
    if not isinstance(users, dict):
        return []

    result = []
    for uid, info in users.items():
        if not isinstance(info, dict):
            continue

        if str(info.get("role", "")).lower() != role.lower():
            continue

        if info.get("isActive", True) is False:
            continue

        result.append(
            {
                "uid": str(uid),
                "name": info.get("name", "Unknown"),
                "email": info.get("email", ""),
                "role": info.get("role", role),
            }
        )

    return result


def get_available_staff() -> List[Dict[str, Any]]:
    """
    Uses the optional availability/status fields if present.
    If no availability field exists, active staff are considered eligible.
    """
    staff = get_users_by_role("staff")

    available = []
    for member in staff:
        uid = member["uid"]
        user = firebase_get(f"users/{uid}") or {}

        availability = str(
            user.get("availability", user.get("status", "available"))
        ).lower()

        if availability in {
            "available",
            "on_duty",
            "onduty",
            "active",
            "",
        }:
            available.append(member)

    return available


def get_supervisors() -> List[Dict[str, Any]]:
    return get_users_by_role("supervisor")


# ---------------------------------------------------------------------------
# ASSIGNMENT LIFECYCLE
# ---------------------------------------------------------------------------

def active_assignment_exists(
    facility_id: str,
    block_id: str,
    cubicle_id: str,
    alert_type: str,
) -> Optional[str]:
    assignments = firebase_get("assignments")
    if not isinstance(assignments, dict):
        return None

    for duty_id, duty in assignments.items():
        if not isinstance(duty, dict):
            continue

        same_location = (
            duty.get("facility_id") == facility_id
            and duty.get("block_id") == block_id
            and duty.get("cubicle_id") == cubicle_id
        )

        active_status = str(
            duty.get("status", "")
        ).lower() not in {
            "completed",
            "cancelled",
            "resolved",
        }

        same_alert = duty.get("alert_type") == alert_type

        if same_location and same_alert and active_status:
            return str(duty_id)

    return None


def create_critical_assignment(
    normalized: Dict[str, Any],
    alert_id: Optional[str],
    alert: Dict[str, Any],
    pci: float,
    maintenance: Dict[str, Any],
) -> Optional[str]:
    if not AUTO_ASSIGN_CRITICAL:
        return None

    facility_id = normalized["facility_id"]
    block_id = normalized["block_id"]
    cubicle_id = normalized["cubicle_id"]

    if alert["severity"] != "Critical":
        return None

    existing = active_assignment_exists(
        facility_id,
        block_id,
        cubicle_id,
        alert["type"],
    )

    if existing:
        return existing

    staff = get_available_staff()
    if not staff:
        logger.warning(
            "No available staff for critical assignment: %s/%s/%s",
            facility_id,
            block_id,
            cubicle_id,
        )

        # Supervisor can see this as an escalation-needed record.
        supervisor = get_supervisors()
        supervisor_uid = supervisor[0]["uid"] if supervisor else ""

        duty_id = (
            "ESC-"
            + str(int(time.time() * 1000))
        )

        packet = {
            "duty_id": duty_id,
            "facility_id": facility_id,
            "area_id": normalized["area_id"],
            "block_id": block_id,
            "cubicle_id": cubicle_id,
            "alert_id": alert_id,
            "alert_type": alert["type"],
            "assigned_by": "CleanNode Gateway",
            "assigned_staff_id": None,
            "assigned_staff_name": None,
            "supervisor_id": supervisor_uid or None,
            "status": "Escalated",
            "priority": "Critical",
            "pci_at_dispatch": pci,
            "maintenance_risk_score": maintenance["risk_score"],
            "createdAt": iso_now(),
            "timeline": {
                "0": {
                    "step": "no_available_staff",
                    "timestamp": iso_now(),
                }
            },
        }

        if firebase_put(f"assignments/{duty_id}", packet):
            return duty_id

        return None

    selected = staff[0]

    duty_id = "DUTY-" + str(int(time.time() * 1000))

    packet = {
        "duty_id": duty_id,
        "facility_id": facility_id,
        "area_id": normalized["area_id"],
        "block_id": block_id,
        "cubicle_id": cubicle_id,
        "alert_id": alert_id,
        "alert_type": alert["type"],
        "assigned_by": "CleanNode Gateway",
        "assigned_staff_id": selected["uid"],
        "assigned_staff_name": selected["name"],
        "staff_response": "Pending",
        "status": "Dispatched",
        "priority": "Critical",
        "pci_at_dispatch": pci,
        "alert_at_dispatch": alert["message"],
        "maintenance_risk_score": maintenance["risk_score"],
        "createdAt": iso_now(),
        "assignedAt": iso_now(),
        "acceptedAt": None,
        "startedAt": None,
        "completedAt": None,
        "remarks": "",
        "proofImageUrl": "",
        "timeline": {
            "0": {
                "step": "dispatched_to_staff",
                "staff": selected["name"],
                "timestamp": iso_now(),
            }
        },
    }

    if firebase_put(f"assignments/{duty_id}", packet):
        logger.warning(
            "CRITICAL TASK DISPATCHED -> %s (%s) for %s/%s/%s",
            selected["name"],
            selected["uid"],
            facility_id,
            block_id,
            cubicle_id,
        )
        return duty_id

    return None


# ---------------------------------------------------------------------------
# PROCESSED DATA
# ---------------------------------------------------------------------------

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
        "recommendedAction": (
            alert["message"]
            if alert["active"]
            else "No immediate action required"
        ),
        "maintenanceRequired": maintenance["maintenanceRequired"],
        "alert": alert["type"],
        "alertSeverity": alert["severity"],
        "alertId": alert_id,
        "dutyId": duty_id,
        "pciModel": pci_model_type,
        "lastProcessedAt": iso_now(),
        "source": "CleanNode Gateway",
    }

    path = (
        f"processedData/{facility_id}/{block_id}/{cubicle_id}"
    )

    return firebase_put(path, packet)


# ---------------------------------------------------------------------------
# LIVE FACILITY WRITE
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
        # Raw/normalized sensor values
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

        # Processed results
        "PCI": pci,
        "pciScore": pci,
        "cleanlinessStatus": status,
        "hygieneRisk": anomaly["severity"],
        "anomalyDetected": anomaly["anomaly_detected"],
        "maintenanceRequired": maintenance["maintenanceRequired"],
        "recommendedAction": (
            alert["message"]
            if alert["active"]
            else "No immediate action required"
        ),

        # Current alert
        "alert": alert["type"],
        "alertSeverity": alert["severity"],
        "alertActive": alert["active"],
        "alertId": alert_id,

        # AI/analytics
        "ml": {
            "pci": {
                "score": pci,
                "model_type": pci_model_type,
            },
            "predictive_maintenance": maintenance,
            "usage_forecast": usage,
            "multisensor_anomaly": anomaly,
        },

        # Task reference
        "activeDutyId": duty_id,

        # Timestamps
        "timestamp": normalized["received_at"],
        "last_updated": iso_now(),
        "data_source": normalized["data_source"],
    }

    path = (
        f"facilities/{facility_id}/blocks/"
        f"{block_id}/cubicles/{cubicle_id}"
    )

    return firebase_patch(path, packet)


# ---------------------------------------------------------------------------
# ONE READING END-TO-END
# ---------------------------------------------------------------------------

def process_reading(raw: Dict[str, Any]) -> None:
    normalized, error = normalize_payload(raw)

    if normalized is None:
        logger.error("Rejected MQTT packet: %s", error)
        return

    area_id = normalized["area_id"]
    facility_id = normalized["facility_id"]
    block_id = normalized["block_id"]
    cubicle_id = normalized["cubicle_id"]

    logger.info(
        "Reading -> %s | %s | %s | %s",
        area_id,
        facility_id,
        block_id,
        cubicle_id,
    )

    history = get_history(
        area_id,
        facility_id,
        block_id,
        cubicle_id,
    )

    pci, pci_model_type = calculate_pci(normalized)
    status = cleanliness_status(pci)

    maintenance = predictive_maintenance(
        normalized,
        history,
        pci,
    )

    usage = usage_forecast(
        normalized,
        history,
    )

    anomaly = multisensor_anomaly(
        normalized,
        history,
        pci,
    )

    alert = detect_alert(
        normalized,
        pci,
        maintenance["risk_score"],
    )

    alert_id = upsert_alert(
        normalized,
        alert,
        pci,
        maintenance,
        anomaly,
    )

    duty_id = None

    if alert["active"] and alert["severity"] == "Critical":
        duty_id = create_critical_assignment(
            normalized,
            alert_id,
            alert,
            pci,
            maintenance,
        )

    write_live_data(
        normalized,
        pci,
        status,
        alert,
        maintenance,
        usage,
        anomaly,
        pci_model_type,
        alert_id,
        duty_id,
    )

    write_processed_data(
        normalized,
        pci,
        pci_model_type,
        status,
        alert,
        maintenance,
        usage,
        anomaly,
        alert_id,
        duty_id,
    )

    write_history(
        normalized,
        {
    "PCI": pci,
    "cleanlinessStatus": status,
    "hygieneRisk": anomaly["severity"],
    "alert": alert,
}
    )

    logger.info(
        "RESULT | PCI=%.2f | Status=%s | Alert=%s/%s | "
        "Maintenance=%s(%.0f) | Anomaly=%s | Duty=%s",
        pci,
        status,
        alert["type"],
        alert["severity"],
        maintenance["risk"],
        maintenance["risk_score"],
        anomaly["severity"],
        duty_id or "-",
    )


# ---------------------------------------------------------------------------
# MQTT CALLBACKS
# ---------------------------------------------------------------------------

def on_connect(
    client,
    userdata,
    flags,
    reason_code,
    properties=None,
):
    if reason_code == 0:
        logger.info(
            "Connected to MQTT broker %s:%s",
            MQTT_BROKER,
            MQTT_PORT,
        )

        result, _mid = client.subscribe(MQTT_TOPIC, qos=0)

        if result == mqtt.MQTT_ERR_SUCCESS:
            logger.info("Subscribed to MQTT topic: %s", MQTT_TOPIC)
        else:
            logger.error(
                "MQTT subscription failed: result=%s",
                result,
            )
    else:
        logger.error(
            "MQTT connection failed. reason_code=%s",
            reason_code,
        )


def on_disconnect(
    client,
    userdata,
    disconnect_flags,
    reason_code,
    properties=None,
):
    logger.warning(
        "MQTT disconnected. reason_code=%s. "
        "Paho will reconnect when loop continues.",
        reason_code,
    )


def on_message(client, userdata, msg):
    try:
        payload = msg.payload.decode("utf-8")
        logger.info("MQTT <- %s", payload)

        raw = json.loads(payload)

        if not isinstance(raw, dict):
            logger.error("MQTT JSON root must be an object.")
            return

        process_reading(raw)

    except UnicodeDecodeError:
        logger.error("MQTT payload is not valid UTF-8.")
    except json.JSONDecodeError as exc:
        logger.error("Invalid MQTT JSON: %s", exc)
    except Exception:
        logger.exception("Unexpected error processing MQTT message.")


# ---------------------------------------------------------------------------
# MQTT CLIENT
# ---------------------------------------------------------------------------

def create_mqtt_client() -> mqtt.Client:
    client_id = (
        f"{MQTT_CLIENT_PREFIX}-"
        f"{os.getpid()}-"
        f"{int(time.time()) % 100000}"
    )

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=client_id,
    )

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message

    # Automatic reconnect delays.
    client.reconnect_delay_set(min_delay=1, max_delay=30)

    return client


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

def main() -> None:
    logger.info("=" * 72)
    logger.info("CLEANNODE GATEWAY STARTING")
    logger.info("=" * 72)
    logger.info("MQTT Broker : %s:%s", MQTT_BROKER, MQTT_PORT)
    logger.info("MQTT Topic  : %s", MQTT_TOPIC)
    logger.info("Firebase    : %s", FIREBASE_URL)
    logger.info(
        "PCI Model   : %s",
        "RandomForestRegressor"
        if model is not None
        else "Fallback rule-based scoring",
    )
    logger.info("Danger PCI  : <= %.1f", DANGER_ZONE_PCI)
    logger.info("Auto assign : %s", AUTO_ASSIGN_CRITICAL)
    logger.info("-" * 72)

    client = create_mqtt_client()

    while True:
        try:
            logger.info("Connecting to MQTT...")
            client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)

            # loop_forever handles normal network traffic and reconnects.
            client.loop_forever(retry_first_connection=True)

        except KeyboardInterrupt:
            logger.info("CleanNode Gateway stopped by user.")
            try:
                client.disconnect()
            except Exception:
                pass
            break

        except Exception as exc:
            logger.error("MQTT loop error: %s", exc)
            logger.info("Retrying MQTT connection in 5 seconds...")
            time.sleep(5)


if __name__ == "__main__":
    main()
