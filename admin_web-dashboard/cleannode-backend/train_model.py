import pandas as pd
import joblib
import math

from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

# =====================================
# LOAD DATASET
# =====================================

print("Loading dataset...\n")

df = pd.read_csv("sensor_data.csv")

print("Dataset Loaded Successfully!\n")
print(df.head())

# =====================================
# SELECT FEATURES (INPUTS)
# =====================================

X = df[[
    "temperature",
    "humidity",
    "gas",
    "occupancy",
    "water",
    "hours_since_cleaned"
]]

# =====================================
# TARGET VARIABLE
# =====================================

y = df["cleanliness_score"]

# =====================================
# SPLIT DATASET
# =====================================

X_train, X_test, y_train, y_test = train_test_split(
    X,
    y,
    test_size=0.20,
    random_state=42
)

print("\n==============================")
print("Dataset Split Completed")
print("==============================")
print("Training Samples :", len(X_train))
print("Testing Samples  :", len(X_test))

# =====================================
# CREATE RANDOM FOREST MODEL
# =====================================

model = RandomForestRegressor(
    n_estimators=100,
    random_state=42
)

print("\nTraining Random Forest Model...")

# =====================================
# TRAIN MODEL
# =====================================

model.fit(X_train, y_train)

print("Model Training Completed!")

# =====================================
# MAKE PREDICTIONS
# =====================================

predictions = model.predict(X_test)

# =====================================
# EVALUATE MODEL
# =====================================

mae = mean_absolute_error(y_test, predictions)

mse = mean_squared_error(y_test, predictions)

rmse = math.sqrt(mse)

r2 = r2_score(y_test, predictions)

print("\n======================================")
print("MODEL PERFORMANCE")
print("======================================")

print(f"Mean Absolute Error (MAE) : {mae:.2f}")
print(f"Mean Squared Error (MSE)  : {mse:.2f}")
print(f"Root Mean Squared Error   : {rmse:.2f}")
print(f"R² Score                  : {r2:.4f}")

# =====================================
# SAVE MODEL
# =====================================

joblib.dump(model, "cleanliness_model.pkl")

print("\n======================================")
print("Machine Learning Model Saved!")
print("File Name : cleanliness_model.pkl")
print("======================================")

# =====================================
# SHOW SAMPLE PREDICTIONS
# =====================================

comparison = pd.DataFrame({
    "Actual Score": y_test.values,
    "Predicted Score": predictions
})

print("\nSample Predictions\n")
print(comparison.head(10))
import pickle

with open("cleanliness_model.pkl", "wb") as file:
    pickle.dump(model, file)

print("Model saved successfully!")