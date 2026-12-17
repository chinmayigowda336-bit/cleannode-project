"""
dataset_generator.py (v2 — facility/cubicle structure)
--------------------------------------------------------
Change from v1: instead of 5 independent "toilets", we now generate
data matching the real hardware design — one facility block has
SHARED temperature/humidity/gas readings (one sensor set for the
whole block), but each cubicle inside it has its OWN occupancy,
water flow, and hours_since_cleaned (per-cubicle sensors).

IMPORTANT: the 6 ML feature columns are IDENTICAL to v1
(temperature, humidity, gas, occupancy, water, hours_since_cleaned).
train_model.py and predict.py do NOT need to change — this file is
the only one that needed a real rewrite.

facility_id / cubicle_id are descriptive columns only (like toilet_id
was before) — not fed into the model, just used for routing in
gateway.py and grouping on the dashboard.
"""

import pandas as pd
import numpy as np
import random

random.seed(42)
np.random.seed(42)

# Facility blocks and how many cubicles each one has —
# matches the "one ESP32 per facility block" hardware design.
FACILITIES = {
    "Cubbon_Park":    ["Cubicle_1", "Cubicle_2", "Cubicle_3", "Cubicle_4"],
    "MG_Road_Block":  ["Cubicle_1", "Cubicle_2", "Cubicle_3"],
    "Lalbagh_Block":  ["Cubicle_1", "Cubicle_2", "Cubicle_3", "Cubicle_4"],
}

NUM_TICKS = 800  # one "tick" = one shared reading for one facility, fanned out to its cubicles

data = []

# Tracks hours-since-cleaned per cubicle so it climbs realistically
# instead of being a fresh random number every row.
hours_state = {
    facility: {cubicle: random.randint(0, 2) for cubicle in cubicles}
    for facility, cubicles in FACILITIES.items()
}

for tick in range(NUM_TICKS):
    facility = random.choice(list(FACILITIES.keys()))
    cubicles = FACILITIES[facility]

    # ---------------------------------------------------
    # SHARED reading for this facility at this moment
    # (one DHT22 + one gas sensor per block, per the diagram)
    # ---------------------------------------------------
    temperature = round(random.uniform(24, 36), 1)
    humidity = round(random.uniform(50, 90), 1)
    gas_base = random.randint(400, 3000)

    # ---------------------------------------------------
    # PER-CUBICLE readings, riding on top of the shared values
    # ---------------------------------------------------
    for cubicle in cubicles:
        occupancy = random.choice([0, 0, 1, 1, 1, 2])  # mostly 0/1, occasional queue of 2

        # Per-cubicle water-flow sensor (Design B — see earlier discussion):
        # usually flushes when occupied, ~12% chance it doesn't (Flush Issue candidate)
        if occupancy >= 1:
            water = 0 if random.random() < 0.12 else 1
        else:
            water = random.choice([0, 1])

        # Occupied cubicles nudge the shared gas reading up slightly —
        # still realistic since the sensor is shared but responds to any activity
        gas = gas_base + (occupancy * random.randint(50, 150))

        if random.random() < 0.05:
            hours_state[facility][cubicle] = 0  # simulates a cleaning event
        else:
            hours_state[facility][cubicle] = min(
                12, hours_state[facility][cubicle] + random.choice([0, 0, 1])
            )
        hours_since_cleaned = hours_state[facility][cubicle]

        cleanliness = (
            100
            - gas * 0.02
            - humidity * 0.15
            - occupancy * 8
            - hours_since_cleaned * 4
        )
        if water == 0:
            cleanliness -= 15
        cleanliness += np.random.normal(0, 3)
        cleanliness = max(0, min(100, round(cleanliness, 2)))

        data.append({
            "facility_id": facility,
            "cubicle_id": cubicle,
            "temperature": temperature,
            "humidity": humidity,
            "gas": gas,
            "occupancy": occupancy,
            "water": water,
            "hours_since_cleaned": hours_since_cleaned,
            "cleanliness_score": cleanliness,
        })

df = pd.DataFrame(data)
df.to_csv("sensor_data.csv", index=False)

print(df.head())
print("\nDataset Generated Successfully!")
print("Total Records:", len(df))
print("Facilities:", list(FACILITIES.keys()))
