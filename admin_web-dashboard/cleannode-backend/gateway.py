import json
import os
import time
import signal
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import joblib
import pandas as pd
import paho.mqtt.client as mqtt
import requests
from dotenv import load_dotenv


# ============================================================
# CLEANNODE GATEWAY
#
# ESP32/Wokwi
#      ↓
# HiveMQ MQTT
#      ↓
# CleanNode Gateway
#      ↓
# ML / Analytics
#      ↓
# Firebase Realtime Database
#      ↓
# Flutter / React Dashboard
# ============================================================


load_dotenv()


# ============================================================
# CONFIGURATION
# ============================================================

FIREBASE_URL = os.getenv(
    "FIREBASE_URL",
    "https://cleannode-smartsanitation-default-rtdb.firebaseio.com"
).rstrip("/")

# Optional Firebase database auth token.
# Leave empty if your Firebase rules allow the required REST access.
FIREBASE_AUTH_TOKEN = os.getenv("FIREBASE_AUTH_TOKEN", "").strip()

MQTT_BROKER = os.getenv(
    "MQTT_BROKER",
    "broker.hivemq.com"
)

MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))

MQTT_TOPIC = os.getenv(
    "MQTT_TOPIC",
    "pes/cleannode/iot"
)

MODEL_PATH = os.getenv(
    "MODEL_PATH",
    "cleanliness_model.pkl"
)


# ============================================================
# PCI THRESHOLDS
# ============================================================

PCI_CLEAN = 75
PCI_MODERATE = 60
PCI_ATTENTION = 40
PCI_DANGER = 20


# ============================================================
# SENSOR THRESHOLDS
#
# These values are intentionally centralized so that they can
# be calibrated later using actual sensor measurements.
# ============================================================

GAS_ELEVATED = 1500
GAS_CRITICAL = 2500

HUMIDITY_HIGH = 80
TEMPERATURE_HIGH = 35

OCCUPANCY_HIGH = 3


# ============================================================
# LOGGING
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("cleannode-gateway")


# ============================================================
# GLOBAL STATE
# ============================================================

model = None
mqtt_client = None
running = True


# ============================================================
# MODEL LOADING
# ============================================================

def load_model():
    global model

    try:
        model = joblib.load(MODEL_PATH)

        logger.info(
            "PCI ML model loaded successfully: %s",
            MODEL_PATH
        )

        if hasattr(model, "feature_names_in_"):
            logger.info(
                "Model features: %s",
                list(model.feature_names_in_)
            )

    except Exception as exc:
        model = None

        logger.warning(
            "PCI ML model could not be loaded."
        )

        logger.warning(
            "Fallback analytics will be used."
        )

        logger.warning(
            "Reason: %s",
            exc
        )


# ============================================================
# TIME HELPERS
# ============================================================

def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def today_string() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def history_key() -> str:
    return datetime.now().strftime(
        "%H-%M-%S-%f"
    )


# ============================================================
# NUMBER HELPERS
# ============================================================

def get_number(
    data: Dict[str, Any],
    *keys,
    default: float = 0
) -> float:

    if not isinstance(data, dict):
        return float(default)

    for key in keys:

        value = data.get(key)

        if value is None:
            continue

        try:
            return float(value)

        except (
            TypeError,
            ValueError
        ):
            continue

    return float(default)


def get_occupancy(data):
    return get_number(
        data,
        "occupancy",
        "occupancy_count",
        default=0
    )


def get_water_flow(data):
    return get_number(
        data,
        "water_flow",
        "water",
        default=0
    )


def get_gas(data):
    return get_number(
        data,
        "gas",
        "gasLevel",
        "ammonia_level",
        "ammonia",
        default=0
    )


# ============================================================
# FIREBASE HELPERS
# ============================================================

def firebase_url(path: str) -> str:

    path = path.strip("/")

    url = f"{FIREBASE_URL}/{path}.json"

    if FIREBASE_AUTH_TOKEN:
        url += f"?auth={FIREBASE_AUTH_TOKEN}"

    return url


def firebase_get(path: str):

    try:

        response = requests.get(
            firebase_url(path),
            timeout=10
        )

        if response.status_code != 200:

            logger.error(
                "Firebase GET failed [%s]: %s",
                response.status_code,
                response.text
            )

            return None

        return response.json()

    except requests.RequestException as exc:

        logger.error(
            "Firebase GET error: %s",
            exc
        )

        return None


def firebase_put(
    path: str,
    data: Any
) -> bool:

    try:

        response = requests.put(
            firebase_url(path),
            json=data,
            timeout=10
        )

        if response.status_code in (200, 201):

            return True

        logger.error(
            "Firebase PUT failed [%s]: %s",
            response.status_code,
            response.text
        )

        return False

    except requests.RequestException as exc:

        logger.error(
            "Firebase PUT error: %s",
            exc
        )

        return False


def firebase_patch(
    path: str,
    data: Dict[str, Any]
) -> bool:

    try:

        response = requests.patch(
            firebase_url(path),
            json=data,
            timeout=10
        )

        if response.status_code in (200, 201):

            return True

        logger.error(
            "Firebase PATCH failed [%s]: %s",
            response.status_code,
            response.text
        )

        return False

    except requests.RequestException as exc:

        logger.error(
            "Firebase PATCH error: %s",
            exc
        )

        return False


# ============================================================
# LOCATION IDENTIFICATION
# ============================================================

def get_location(data):

    area_id = (
        data.get("area_id")
        or data.get("areaId")
        or "default_area"
    )

    facility_id = (
        data.get("facility_id")
        or data.get("facilityId")
        or data.get("toilet_id")
        or "facility_001"
    )

    block_id = (
        data.get("block_id")
        or data.get("blockId")
        or "block_001"
    )

    cubicle_id = (
        data.get("cubicle_id")
        or data.get("cubicleId")
        or "cubicle_001"
    )

    return (
        str(area_id),
        str(facility_id),
        str(block_id),
        str(cubicle_id)
    )


# ============================================================
# PCI STATUS
# ============================================================

def pci_status(pci):

    if pci >= PCI_CLEAN:
        return "Clean"

    if pci >= PCI_MODERATE:
        return "Moderate"

    if pci >= PCI_ATTENTION:
        return "Needs Attention"

    if pci >= PCI_DANGER:
        return "Dirty"

    return "Danger Zone"


# ============================================================
# FALLBACK PCI
#
# This is NOT called a trained ML prediction.
# It is a transparent fallback analytics calculation.
# ============================================================

def fallback_pci(data):

    temperature = get_number(
        data,
        "temperature"
    )

    humidity = get_number(
        data,
        "humidity"
    )

    gas = get_gas(data)

    occupancy = get_occupancy(data)

    water = get_water_flow(data)

    hours = get_number(
        data,
        "hours_since_cleaned",
        default=0
    )

    score = 100.0

    # Gas penalty
    if gas >= GAS_CRITICAL:

        score -= 30

    elif gas >= GAS_ELEVATED:

        score -= 18

    elif gas >= 800:

        score -= 8

    # Humidity penalty
    if humidity >= 90:

        score -= 15

    elif humidity >= HUMIDITY_HIGH:

        score -= 8

    elif humidity >= 70:

        score -= 3

    # Temperature
    if temperature >= 40:

        score -= 10

    elif temperature >= TEMPERATURE_HIGH:

        score -= 5

    # Occupancy
    if occupancy >= OCCUPANCY_HIGH:

        score -= 10

    elif occupancy >= 2:

        score -= 4

    # Cleaning age
    if hours >= 24:

        score -= 20

    elif hours >= 12:

        score -= 12

    elif hours >= 8:

        score -= 6

    # Flush/water issue
    if occupancy >= 1 and water <= 0:

        score -= 15

    return round(
        max(0, min(100, score)),
        2
    )


# ============================================================
# ML PCI
# ============================================================

def calculate_pci(data):

    if model is None:

        return fallback_pci(data), "fallback"

    features = {
        "temperature": get_number(
            data,
            "temperature"
        ),

        "humidity": get_number(
            data,
            "humidity"
        ),

        "gas": get_gas(data),

        "occupancy": get_occupancy(
            data
        ),

        "water": get_water_flow(
            data
        ),

        "hours_since_cleaned": get_number(
            data,
            "hours_since_cleaned",
            default=0
        )
    }

    try:

        if hasattr(
            model,
            "feature_names_in_"
        ):

            expected = list(
                model.feature_names_in_
            )

            row = {}

            for feature in expected:

                if feature in features:

                    row[feature] = features[
                        feature
                    ]

                elif feature.lower() in features:

                    row[feature] = features[
                        feature.lower()
                    ]

                else:

                    # Support models trained with
                    # capitalized feature names.
                    aliases = {
                        "Temperature":
                            features["temperature"],

                        "Humidity":
                            features["humidity"],

                        "Gas":
                            features["gas"],

                        "Occupancy":
                            features["occupancy"],

                        "Water Flow":
                            features["water"],

                        "Water":
                            features["water"],

                        "Hours Since Cleaned":
                            features[
                                "hours_since_cleaned"
                            ]
                    }

                    if feature in aliases:

                        row[feature] = aliases[
                            feature
                        ]

                    else:

                        raise ValueError(
                            f"Unsupported model feature: {feature}"
                        )

            frame = pd.DataFrame(
                [row]
            )

        else:

            frame = pd.DataFrame(
                [features]
            )

        prediction = float(
            model.predict(frame)[0]
        )

        prediction = max(
            0,
            min(100, prediction)
        )

        return round(
            prediction,
            2
        ), "random_forest"

    except Exception as exc:

        logger.error(
            "ML prediction failed: %s",
            exc
        )

        return fallback_pci(
            data
        ), "fallback"


# ============================================================
# SENSOR ALERTS
# ============================================================

def detect_alerts(
    data,
    pci
):

    gas = get_gas(data)

    occupancy = get_occupancy(data)

    water = get_water_flow(data)

    humidity = get_number(
        data,
        "humidity"
    )

    temperature = get_number(
        data,
        "temperature"
    )

    alerts = []

    # --------------------------------------------------------
    # GAS
    # --------------------------------------------------------

    if gas >= GAS_CRITICAL:

        alerts.append({
            "type": "bad_smell",
            "severity": "Critical",
            "message":
                "High gas/ammonia level detected.",
            "sensor": "gas"
        })

    elif gas >= GAS_ELEVATED:

        alerts.append({
            "type": "bad_smell",
            "severity": "Moderate",
            "message":
                "Elevated gas/ammonia level detected.",
            "sensor": "gas"
        })

    # --------------------------------------------------------
    # FLUSH
    # --------------------------------------------------------

    if occupancy >= 1 and water <= 0:

        alerts.append({
            "type": "flush_issue",
            "severity": "High",
            "message":
                "Occupancy detected but no water flow.",
            "sensor": "water_flow"
        })

    # --------------------------------------------------------
    # CROWDING
    # --------------------------------------------------------

    if occupancy > OCCUPANCY_HIGH:

        alerts.append({
            "type": "overcrowding",
            "severity": "Moderate",
            "message":
                "High occupancy detected.",
            "sensor": "occupancy"
        })

    # --------------------------------------------------------
    # HUMIDITY
    # --------------------------------------------------------

    if humidity >= HUMIDITY_HIGH:

        alerts.append({
            "type": "high_humidity",
            "severity": "Moderate",
            "message":
                "High humidity detected.",
            "sensor": "humidity"
        })

    # --------------------------------------------------------
    # TEMPERATURE
    # --------------------------------------------------------

    if temperature >= TEMPERATURE_HIGH:

        alerts.append({
            "type": "high_temperature",
            "severity": "Moderate",
            "message":
                "High temperature detected.",
            "sensor": "temperature"
        })

    # --------------------------------------------------------
    # PCI
    # --------------------------------------------------------

    if pci < PCI_DANGER:

        alerts.append({
            "type": "danger_zone",
            "severity": "Critical",
            "message":
                "Cleanliness Index is in the Danger Zone.",
            "sensor": "PCI"
        })

    elif pci < PCI_ATTENTION:

        alerts.append({
            "type": "cleaning_required",
            "severity": "High",
            "message":
                "Facility requires cleaning.",
            "sensor": "PCI"
        })

    elif pci < PCI_MODERATE:

        alerts.append({
            "type": "attention_required",
            "severity": "Moderate",
            "message":
                "Cleanliness requires attention.",
            "sensor": "PCI"
        })

    return alerts


# ============================================================
# HISTORY
# ============================================================

def get_history(
    area_id,
    facility_id,
    block_id,
    cubicle_id
):

    path = (
        f"history/{today_string()}/"
        f"{area_id}/{facility_id}/"
        f"{block_id}/{cubicle_id}"
    )

    result = firebase_get(path)

    if isinstance(result, dict):

        return [
            value
            for value in result.values()
            if isinstance(value, dict)
        ]

    if isinstance(result, list):

        return [
            value
            for value in result
            if isinstance(value, dict)
        ]

    return []


# ============================================================
# PREDICTIVE MAINTENANCE
# ============================================================

def predictive_maintenance(
    data,
    history,
    pci
):

    gas = get_gas(data)

    humidity = get_number(
        data,
        "humidity"
    )

    occupancy = get_occupancy(
        data
    )

    water = get_water_flow(
        data
    )

    hours = get_number(
        data,
        "hours_since_cleaned"
    )

    score = 0

    reasons = []

    # PCI
    if pci < 20:

        score += 45
        reasons.append(
            "Critical cleanliness level"
        )

    elif pci < 40:

        score += 30
        reasons.append(
            "Low cleanliness level"
        )

    elif pci < 60:

        score += 15
        reasons.append(
            "Moderate cleanliness level"
        )

    # Gas
    if gas >= GAS_CRITICAL:

        score += 25
        reasons.append(
            "Critical gas/ammonia level"
        )

    elif gas >= GAS_ELEVATED:

        score += 15
        reasons.append(
            "Elevated gas/ammonia level"
        )

    # Humidity
    if humidity >= HUMIDITY_HIGH:

        score += 10
        reasons.append(
            "High humidity"
        )

    # Occupancy
    if occupancy > OCCUPANCY_HIGH:

        score += 10
        reasons.append(
            "High occupancy"
        )

    # Water
    if occupancy >= 1 and water <= 0:

        score += 20
        reasons.append(
            "Possible flush/water-flow issue"
        )

    # Cleaning age
    if hours >= 24:

        score += 15
        reasons.append(
            "Long time since cleaning"
        )

    elif hours >= 12:

        score += 8
        reasons.append(
            "Cleaning due soon"
        )

    # Historical abnormal readings
    abnormal = 0

    for item in history[-10:]:

        if not isinstance(
            item,
            dict
        ):
            continue

        item_gas = get_gas(
            item
        )

        item_occupancy = get_occupancy(
            item
        )

        item_water = get_water_flow(
            item
        )

        if item_gas >= GAS_CRITICAL:

            abnormal += 1

        if (
            item_occupancy >= 1
            and item_water <= 0
        ):

            abnormal += 1

    if abnormal >= 4:

        score += 15

        reasons.append(
            "Repeated abnormal sensor readings"
        )

    score = min(
        score,
        100
    )

    if score >= 70:

        risk = "High"

    elif score >= 40:

        risk = "Medium"

    else:

        risk = "Low"

    if not reasons:

        reasons.append(
            "No significant maintenance risk detected"
        )

    return {
        "type":
            "predictive_maintenance",

        "risk":
            risk,

        "risk_score":
            score,

        "reasons":
            reasons,

        "model_type":
            "Prototype predictive maintenance analytics",

        "updated_at":
            utc_now()
    }


# ============================================================
# USAGE FORECAST
# ============================================================

def usage_forecast(
    data,
    history
):

    current = get_occupancy(
        data
    )

    values = []

    for item in history:

        if not isinstance(
            item,
            dict
        ):
            continue

        values.append(
            get_occupancy(
                item
            )
        )

    if not values:

        return {
            "type":
                "usage_forecast",

            "current_usage":
                round(current, 2),

            "predicted_usage":
                round(current, 2),

            "trend":
                "stable",

            "confidence":
                20,

            "historical_samples":
                0,

            "model_type":
                "Prototype historical occupancy forecasting",

            "updated_at":
                utc_now()
        }

    recent = values[-10:]

    recent_average = (
        sum(recent)
        / len(recent)
    )

    predicted = (
        recent_average * 0.70
        +
        current * 0.30
    )

    previous = values[-20:-10]

    if previous:

        previous_average = (
            sum(previous)
            / len(previous)
        )

        if (
            recent_average
            > previous_average * 1.10
        ):

            trend = "rising"

        elif (
            recent_average
            < previous_average * 0.90
        ):

            trend = "falling"

        else:

            trend = "stable"

    else:

        trend = "stable"

    samples = len(values)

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
        "type":
            "usage_forecast",

        "current_usage":
            round(current, 2),

        "predicted_usage":
            round(predicted, 2),

        "trend":
            trend,

        "confidence":
            confidence,

        "historical_samples":
            samples,

        "model_type":
            "Prototype historical occupancy forecasting",

        "updated_at":
            utc_now()
    }


# ============================================================
# MULTI-SENSOR ANOMALY
# ============================================================

def multisensor_anomaly(
    data,
    history,
    pci
):

    temperature = get_number(
        data,
        "temperature"
    )

    humidity = get_number(
        data,
        "humidity"
    )

    gas = get_gas(
        data
    )

    occupancy = get_occupancy(
        data
    )

    water = get_water_flow(
        data
    )

    anomalies = []

    severity_score = 0

    if gas >= GAS_CRITICAL:

        anomalies.append(
            "High gas/ammonia level"
        )

        severity_score += 30

    elif gas >= GAS_ELEVATED:

        anomalies.append(
            "Elevated gas/ammonia level"
        )

        severity_score += 15

    if humidity >= HUMIDITY_HIGH:

        anomalies.append(
            "High humidity"
        )

        severity_score += 15

    if temperature >= TEMPERATURE_HIGH:

        anomalies.append(
            "High temperature"
        )

        severity_score += 10

    if occupancy > OCCUPANCY_HIGH:

        anomalies.append(
            "High occupancy"
        )

        severity_score += 20

    if occupancy >= 1 and water <= 0:

        anomalies.append(
            "Occupancy detected without water flow"
        )

        severity_score += 30

    if pci < PCI_ATTENTION:

        anomalies.append(
            "Low cleanliness index"
        )

        severity_score += 20

    # Compare gas with history
    gas_history = [
        get_gas(item)
        for item in history[-10:]
        if isinstance(item, dict)
    ]

    if gas_history:

        average_gas = (
            sum(gas_history)
            / len(gas_history)
        )

        if (
            gas > average_gas * 1.5
            and gas > 500
        ):

            anomalies.append(
                "Sudden gas increase"
            )

            severity_score += 20

    severity_score = min(
        severity_score,
        100
    )

    if severity_score >= 70:

        severity = "Critical"

    elif severity_score >= 40:

        severity = "Moderate"

    elif severity_score > 0:

        severity = "Minor"

    else:

        severity = "None"

    return {
        "type":
            "multisensor_anomaly",

        "anomaly_detected":
            len(anomalies) > 0,

        "severity":
            severity,

        "severity_score":
            severity_score,

        "anomalies":
            anomalies,

        "sensors_checked": [
            "temperature",
            "humidity",
            "gas",
            "occupancy",
            "water_flow",
            "PCI"
        ],

        "model_type":
            "Prototype multi-sensor anomaly detection",

        "updated_at":
            utc_now()
    }


# ============================================================
# ACTIVE ASSIGNMENT CHECK
# ============================================================

def has_active_assignment(
    area_id,
    facility_id,
    block_id,
    cubicle_id
):

    assignments = firebase_get(
        "assignments"
    )

    if not isinstance(
        assignments,
        dict
    ):

        return False

    active_statuses = {
        "Dispatched",
        "Accepted",
        "In Progress",
        "Pending"
    }

    for duty in assignments.values():

        if not isinstance(
            duty,
            dict
        ):
            continue

        same_location = (
            str(duty.get("area_id"))
            == str(area_id)
            and
            str(duty.get("facility_id"))
            == str(facility_id)
            and
            str(duty.get("block_id"))
            == str(block_id)
            and
            str(duty.get("cubicle_id"))
            == str(cubicle_id)
        )

        if (
            same_location
            and duty.get("status")
            in active_statuses
        ):

            return True

    return False


# ============================================================
# AVAILABLE STAFF
# ============================================================

def get_available_staff():

    users = firebase_get(
        "users"
    )

    if not isinstance(
        users,
        dict
    ):

        return []

    staff = []

    for uid, info in users.items():

        if not isinstance(
            info,
            dict
        ):
            continue

        if (
            str(
                info.get("role", "")
            ).lower()
            == "staff"
        ):

            if info.get(
                "isActive",
                True
            ):

                staff.append({
                    "uid":
                        uid,

                    "name":
                        info.get(
                            "name",
                            "Unknown Staff"
                        )
                })

    return staff


# ============================================================
# STAFF ASSIGNMENT
# ============================================================

def create_assignment(
    area_id,
    facility_id,
    block_id,
    cubicle_id,
    alert,
    pci
):

    if has_active_assignment(
        area_id,
        facility_id,
        block_id,
        cubicle_id
    ):

        logger.info(
            "Active assignment already exists."
        )

        return None

    staff = get_available_staff()

    if not staff:

        logger.warning(
            "No active maintenance staff available."
        )

        return None

    # Deterministic selection instead of random selection.
    # Select the first active staff for now.
    # This can later be replaced with workload balancing.
    selected = staff[0]

    now = utc_now()

    duty_id = (
        f"duty_"
        f"{int(time.time() * 1000)}"
    )

    packet = {

        "duty_id":
            duty_id,

        "area_id":
            area_id,

        "facility_id":
            facility_id,

        "block_id":
            block_id,

        "cubicle_id":
            cubicle_id,

        "assigned_by":
            "CleanNode AI Gateway",

        "assigned_time":
            now,

        "staff":
            selected["name"],

        "staff_uid":
            selected["uid"],

        "staff_response":
            "Pending",

        "status":
            "Dispatched",

        "priority":
            "Critical",

        "pci_at_dispatch":
            pci,

        "alert_at_dispatch":
            alert,

        "started_time":
            "",

        "completed_time":
            "",

        "remarks":
            "",

        "escalation_log": {

            "0": {

                "step":
                    "dispatched_to_staff",

                "staff":
                    selected["name"],

                "staff_uid":
                    selected["uid"],

                "timestamp":
                    now
            }
        }
    }

    if firebase_put(
        f"assignments/{duty_id}",
        packet
    ):

        logger.info(
            "Staff assignment created: %s",
            duty_id
        )

        return duty_id

    return None


# ============================================================
# ALERT DEDUPLICATION
# ============================================================

def alert_exists(
    facility_id,
    block_id,
    cubicle_id,
    alert_type
):

    alerts = firebase_get(
        "alerts"
    )

    if not isinstance(
        alerts,
        dict
    ):

        return False

    for alert in alerts.values():

        if not isinstance(
            alert,
            dict
        ):
            continue

        same_location = (
            str(alert.get("facility_id"))
            == str(facility_id)
            and
            str(alert.get("block_id"))
            == str(block_id)
            and
            str(alert.get("cubicle_id"))
            == str(cubicle_id)
            and
            str(alert.get("type"))
            == str(alert_type)
        )

        if (
            same_location
            and alert.get(
                "status",
                "Active"
            )
            in {
                "Active",
                "Acknowledged",
                "In Progress"
            }
        ):

            return True

    return False


# ============================================================
# CREATE ALERT
# ============================================================

def create_alert(
    area_id,
    facility_id,
    block_id,
    cubicle_id,
    alert
):

    alert_type = alert["type"]

    if alert_exists(
        facility_id,
        block_id,
        cubicle_id,
        alert_type
    ):

        logger.info(
            "Existing alert found: %s",
            alert_type
        )

        return None

    alert_id = (
        f"alert_"
        f"{int(time.time() * 1000)}"
    )

    packet = {

        "alertId":
            alert_id,

        "area_id":
            area_id,

        "facilityId":
            facility_id,

        "blockId":
            block_id,

        "cubicleId":
            cubicle_id,

        "type":
            alert_type,

        "severity":
            alert["severity"],

        "message":
            alert["message"],

        "sensor":
            alert.get("sensor"),

        "status":
            "Active",

        "createdAt":
            utc_now(),

        "source":
            "CleanNode Gateway"
    }

    if firebase_put(
        f"alerts/{alert_id}",
        packet
    ):

        logger.info(
            "Alert created: %s",
            alert_type
        )

        return alert_id

    return None


# ============================================================
# PROCESSED DATA
# ============================================================

def write_processed_data(
    area_id,
    facility_id,
    block_id,
    cubicle_id,
    packet
):

    path = (
        f"processedData/"
        f"{facility_id}/"
        f"blocks/{block_id}/"
        f"cubicles/{cubicle_id}"
    )

    processed = {

        "area_id":
            area_id,

        "facility_id":
            facility_id,

        "block_id":
            block_id,

        "cubicle_id":
            cubicle_id,

        "pciScore":
            packet["PCI"],

        "cleanlinessStatus":
            packet["cleanliness_status"],

        "hygieneRisk":
            packet[
                "ml"
            ][
                "predictive_maintenance"
            ][
                "risk"
            ],

        "anomalyDetected":
            packet[
                "ml"
            ][
                "multisensor_anomaly"
            ][
                "anomaly_detected"
            ],

        "maintenanceRequired":
            packet[
                "ml"
            ][
                "predictive_maintenance"
            ][
                "risk"
            ] in {
                "Medium",
                "High"
            },

        "recommendedAction":
            packet[
                "recommended_action"
            ],

        "lastProcessedAt":
            packet["timestamp"],

        "mlModel":
            packet["pci_model"]
    }

    return firebase_patch(
        path,
        processed
    )


# ============================================================
# RECOMMENDED ACTION
# ============================================================

def recommended_action(
    pci,
    alerts,
    maintenance
):

    if pci < PCI_DANGER:

        return (
            "Immediate cleaning and "
            "inspection required."
        )

    if any(
        a["type"] == "flush_issue"
        for a in alerts
    ):

        return (
            "Inspect flush and water "
            "supply system."
        )

    if any(
        a["type"] == "bad_smell"
        for a in alerts
    ):

        return (
            "Inspect sanitation and "
            "ventilation conditions."
        )

    if maintenance["risk"] == "High":

        return (
            "Assign maintenance staff "
            "for immediate inspection."
        )

    if pci < PCI_ATTENTION:

        return (
            "Cleaning required soon."
        )

    if pci < PCI_MODERATE:

        return (
            "Monitor condition and "
            "schedule routine cleaning."
        )

    return (
        "No immediate maintenance action required."
    )


# ============================================================
# PROCESS MQTT SENSOR DATA
# ============================================================

def process_sensor_data(
    data
):

    area_id, facility_id, block_id, cubicle_id = (
        get_location(data)
    )

    logger.info(
        "Processing %s / %s / %s / %s",
        area_id,
        facility_id,
        block_id,
        cubicle_id
    )

    # --------------------------------------------------------
    # PCI
    # --------------------------------------------------------

    pci, pci_model = calculate_pci(
        data
    )

    status = pci_status(
        pci
    )

    # --------------------------------------------------------
    # HISTORY
    # --------------------------------------------------------

    history = get_history(
        area_id,
        facility_id,
        block_id,
        cubicle_id
    )

    # --------------------------------------------------------
    # ALERTS
    # --------------------------------------------------------

    alerts = detect_alerts(
        data,
        pci
    )

    # --------------------------------------------------------
    # ML / ANALYTICS
    # --------------------------------------------------------

    maintenance = predictive_maintenance(
        data,
        history,
        pci
    )

    usage = usage_forecast(
        data,
        history
    )

    anomaly = multisensor_anomaly(
        data,
        history,
        pci
    )

    # --------------------------------------------------------
    # WATER
    # --------------------------------------------------------

    water_flow = get_water_flow(
        data
    )

    water_status = (
        "Flushed"
        if water_flow > 0
        else "Not Flushed"
    )

    # --------------------------------------------------------
    # RECOMMENDATION
    # --------------------------------------------------------

    action = recommended_action(
        pci,
        alerts,
        maintenance
    )

    now = utc_now()

    # --------------------------------------------------------
    # COMPLETE PACKET
    # --------------------------------------------------------

    packet = {

        "area_id":
            area_id,

        "facility_id":
            facility_id,

        "block_id":
            block_id,

        "cubicle_id":
            cubicle_id,

        "temperature":
            get_number(
                data,
                "temperature"
            ),

        "humidity":
            get_number(
                data,
                "humidity"
            ),

        "gas":
            get_gas(data),

        "occupancy":
            get_occupancy(data),

        "occupancy_count":
            get_occupancy(data),

        "water_flow":
            water_flow,

        "water_status":
            water_status,

        "hours_since_cleaned":
            get_number(
                data,
                "hours_since_cleaned"
            ),

        "PCI":
            pci,

        "cleanliness_status":
            status,

        "pci_model":
            pci_model,

        "alerts":
            alerts,

        "alert":
            (
                alerts[0]["message"]
                if alerts
                else "Normal"
            ),

        "recommended_action":
            action,

        "ml": {

            "predictive_maintenance":
                maintenance,

            "usage_forecast":
                usage,

            "multisensor_anomaly":
                anomaly
        },

        "timestamp":
            now,

        "last_updated":
            now,

        "gateway_version":
            "CleanNode Gateway 2.0"
    }

    # ========================================================
    # LIVE FACILITY DATA
    # ========================================================

    live_path = (
        f"facilities/{facility_id}/"
        f"blocks/{block_id}/"
        f"cubicles/{cubicle_id}"
    )

    if not firebase_patch(
        live_path,
        packet
    ):

        logger.error(
            "Live Firebase update failed."
        )

        return

    # ========================================================
    # PROCESSED DATA
    # ========================================================

    write_processed_data(
        area_id,
        facility_id,
        block_id,
        cubicle_id,
        packet
    )

    # ========================================================
    # HISTORY
    # ========================================================

    history_path = (
        f"history/{today_string()}/"
        f"{area_id}/{facility_id}/"
        f"{block_id}/{cubicle_id}/"
        f"{history_key()}"
    )

    firebase_put(
        history_path,
        packet
    )

    # ========================================================
    # ALERTS
    # ========================================================

    created_alerts = []

    for alert in alerts:

        alert_id = create_alert(
            area_id,
            facility_id,
            block_id,
            cubicle_id,
            alert
        )

        if alert_id:

            created_alerts.append(
                alert_id
            )

    # ========================================================
    # DANGER ZONE ASSIGNMENT
    # ========================================================

    if pci < PCI_DANGER:

        logger.warning(
            "DANGER ZONE: PCI=%s",
            pci
        )

        primary_alert = (
            alerts[0]["type"]
            if alerts
            else "danger_zone"
        )

        create_assignment(
            area_id,
            facility_id,
            block_id,
            cubicle_id,
            primary_alert,
            pci
        )

    # ========================================================
    # CONSOLE SUMMARY
    # ========================================================

    print()
    print("=" * 60)

    print(
        "CleanNode Sensor Processing"
    )

    print(
        f"Location    : "
        f"{area_id}/{facility_id}/"
        f"{block_id}/{cubicle_id}"
    )

    print(
        f"Temperature : "
        f"{packet['temperature']:.2f}"
    )

    print(
        f"Humidity    : "
        f"{packet['humidity']:.2f}"
    )

    print(
        f"Gas         : "
        f"{packet['gas']:.2f}"
    )

    print(
        f"Occupancy   : "
        f"{packet['occupancy']:.0f}"
    )

    print(
        f"Water       : "
        f"{packet['water_status']}"
    )

    print(
        f"PCI         : "
        f"{pci:.2f}"
    )

    print(
        f"Status      : "
        f"{status}"
    )

    print(
        f"PCI Model   : "
        f"{pci_model}"
    )

    print(
        f"Alerts      : "
        f"{len(alerts)}"
    )

    print(
        f"Maintenance : "
        f"{maintenance['risk']} "
        f"({maintenance['risk_score']})"
    )

    print(
        f"Usage       : "
        f"{usage['current_usage']:.2f} → "
        f"{usage['predicted_usage']:.2f}"
    )

    print(
        f"Trend       : "
        f"{usage['trend']}"
    )

    print(
        f"Anomaly     : "
        f"{anomaly['severity']}"
    )

    print(
        f"Action      : "
        f"{action}"
    )

    print("=" * 60)
    print()


# ============================================================
# MQTT CONNECT
# ============================================================

def on_connect(
    client,
    userdata,
    flags,
    reason_code,
    properties=None
):

    if reason_code == 0:

        logger.info(
            "Connected to HiveMQ."
        )

        result = client.subscribe(
            MQTT_TOPIC,
            qos=0
        )

        if result[0] == mqtt.MQTT_ERR_SUCCESS:

            logger.info(
                "Subscribed to: %s",
                MQTT_TOPIC
            )

        else:

            logger.error(
                "MQTT subscription failed."
            )

    else:

        logger.error(
            "MQTT connection failed: %s",
            reason_code
        )


# ============================================================
# MQTT MESSAGE
# ============================================================

def on_message(
    client,
    userdata,
    msg
):

    logger.info(
        "MQTT message received."
    )

    try:

        payload = (
            msg.payload
            .decode(
                "utf-8"
            )
        )

        logger.info(
            "Payload: %s",
            payload
        )

        data = json.loads(
            payload
        )

        if not isinstance(
            data,
            dict
        ):

            logger.error(
                "MQTT payload is not a JSON object."
            )

            return

        process_sensor_data(
            data
        )

    except json.JSONDecodeError as exc:

        logger.error(
            "Invalid MQTT JSON: %s",
            exc
        )

    except Exception as exc:

        logger.exception(
            "Unexpected MQTT processing error: %s",
            exc
        )


# ============================================================
# MQTT DISCONNECT
# ============================================================

def on_disconnect(
    client,
    userdata,
    disconnect_flags,
    reason_code,
    properties=None
):

    logger.warning(
        "MQTT disconnected: %s",
        reason_code
    )


# ============================================================
# SHUTDOWN
# ============================================================

def shutdown(
    signum=None,
    frame=None
):

    global running

    logger.info(
        "Stopping CleanNode Gateway..."
    )

    running = False

    try:

        if mqtt_client:

            mqtt_client.disconnect()

    except Exception:

        pass


signal.signal(
    signal.SIGINT,
    shutdown
)

signal.signal(
    signal.SIGTERM,
    shutdown
)


# ============================================================
# START MQTT
# ============================================================

def start_gateway():

    global mqtt_client

    load_model()

    logger.info(
        "========================================"
    )

    logger.info(
        "       CLEANNODE GATEWAY 2.0"
    )

    logger.info(
        "========================================"
    )

    logger.info(
        "MQTT Broker : %s",
        MQTT_BROKER
    )

    logger.info(
        "MQTT Port   : %s",
        MQTT_PORT
    )

    logger.info(
        "MQTT Topic  : %s",
        MQTT_TOPIC
    )

    logger.info(
        "Firebase    : %s",
        FIREBASE_URL
    )

    logger.info(
        "PCI Model   : %s",
        "Loaded"
        if model is not None
        else "Fallback"
    )

    logger.info(
        "========================================"
    )

    mqtt_client = mqtt.Client(
        callback_api_version=
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=
        f"cleannode-gateway-{int(time.time())}"
    )

    mqtt_client.on_connect = on_connect

    mqtt_client.on_message = on_message

    mqtt_client.on_disconnect = on_disconnect

    # Automatic reconnect
    mqtt_client.reconnect_delay_set(
        min_delay=2,
        max_delay=30
    )

    try:

        mqtt_client.connect(
            MQTT_BROKER,
            MQTT_PORT,
            keepalive=60
        )

    except Exception as exc:

        logger.error(
            "Initial MQTT connection failed: %s",
            exc
        )

        return

    while running:

        try:

            mqtt_client.loop(
                timeout=1.0
            )

        except Exception as exc:

            logger.error(
                "MQTT loop error: %s",
                exc
            )

            time.sleep(3)

    logger.info(
        "CleanNode Gateway stopped."
    )


# ============================================================
# MAIN
# ============================================================

if __name__ == "__main__":

    start_gateway()