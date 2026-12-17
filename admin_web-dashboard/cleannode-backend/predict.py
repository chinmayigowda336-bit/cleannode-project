import joblib
import numpy as np

# Load trained model only once
model = joblib.load("cleanliness_model.pkl")


def predict_cleanliness(sensor_data):
    """
    sensor_data should be a dictionary:
    {
        "temperature": 30,
        "humidity": 62,
        "gas": 240,
        "occupancy": 3,
        "water": 1,
        "hours_since_cleaned": 5
    }
    """

    features = np.array([[
        sensor_data["temperature"],
        sensor_data["humidity"],
        sensor_data["gas"],
        sensor_data["occupancy"],
        sensor_data["water"],
        sensor_data["hours_since_cleaned"]
    ]])

    pci = float(model.predict(features)[0])

    # Keep score between 0 and 100
    pci = max(0, min(100, round(pci, 2)))

    # AI Status
    if pci >= 80:
        status = "Excellent"
    elif pci >= 60:
        status = "Good"
    elif pci >= 40:
        status = "Needs Cleaning"
    else:
        status = "Critical"

    # AI Alerts
    alerts = []

    if sensor_data["gas"] > 350:
        alerts.append("Bad Smell Detected")

    if sensor_data["occupancy"] >= 4:
        alerts.append("Overcrowded")

    if sensor_data["water"] == 0:
        alerts.append("Flush / Water Issue")

    if not alerts:
        alerts.append("Normal")

    return {
        "pci": pci,
        "status": status,
        "alerts": alerts
    }