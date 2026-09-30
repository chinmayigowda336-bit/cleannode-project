# CleanNode: Research Paper Publication Guide
## (Explained in Simple, Easy-to-Understand Words)

---

## 1. What is this Project and Paper About?

### The Problem (In Simple Words)
In busy cities like Bengaluru, public toilets often become dirty, smelly, and broken. 
Today, cities manage public toilets using **manual checking**:
- A supervisor visits once or twice a day with a paper clipboard.
- If a toilet gets dirty or the flush breaks at 10:00 AM, nobody knows until the afternoon inspection at 2:00 PM.
- In underground metro stations or concrete buildings, phone internet (4G/5G) often stops working, so regular apps crash.
- Supervisors cannot verify if the cleaning staff actually cleaned or just signed the sheet.

### Our Solution: CleanNode (In Simple Words)
We built **CleanNode**, an automated smart toilet management system that works in 4 easy steps:
1. **Sensors in each toilet cubicle:** An ESP32 microchip connects to 5 sensors that measure bad odor (ammonia gas), flush water flow, temperature, humidity, and if someone is inside.
2. **Smart AI (Machine Learning):** Instead of guessing, an AI model takes all sensor numbers and calculates a single **Cleanliness Score from 0 to 100 (PCI)**. Above 75 is Clean, below 35 is Dirty.
3. **Automatic 10-Minute Alert System:** When a toilet becomes dirty, the system automatically sends a cleaning job to the nearest worker's phone. If the worker does not accept within 10 minutes, it automatically alerts the supervisor!
4. **Works Offline Without Internet:** The mobile app stores tasks safely on the phone's internal memory (SQLite database). When the worker walks outside into mobile signal, it automatically syncs to the cloud.

---

## 2. Why Will IEEE or Journals Accept Our Paper?

Reviewers at IEEE and international journals look for **research contributions** (why is this better than an ordinary college project?):

| Feature | Ordinary Student Project | CleanNode (Our Research Paper) |
| :--- | :--- | :--- |
| **Data Analysis** | Simple `if gas > 2000: beep` | **Real Machine Learning (Random Forest)** with **97% accuracy ($R^2 = 0.9699$)** on 2,950 real data points. |
| **Action Taken** | Just shows a graph or turns on an LED | **Complete Closed-Loop System:** Dispatches worker $\to$ 10-min timer $\to$ alerts supervisor $\to$ requires photo proof. |
| **Network Protocol**| Heavy HTTP (slow, drains battery) | **Lightweight MQTT:** Uses 70% less internet data and saves 87% battery. |
| **Offline Support** | App crashes when internet drops | **Offline-First Room SQLite:** Works completely offline inside concrete restrooms. |
| **Real Impact** | Theoretical idea | **Reduces fixing time from 3 hours down to 28 minutes (64% faster).** |

---

## 3. Recommended Paper Titles (Choose One)

Pick the title that fits where you want to submit:

- **Title Option 1 (Best for IEEE Conferences):**  
  *CleanNode: A Smart IoT System for Real-Time Public Restroom Monitoring and Automated Cleaning Dispatch in Smart Cities*
- **Title Option 2 (Best for Machine Learning & Data Journals):**  
  *Predicting Public Restroom Cleanliness Using Multi-Sensor IoT and Random Forest Regression*
- **Title Option 3 (Simple, Direct & Practical):**  
  *An IoT-Enabled Cyber-Physical System for Smart City Sanitation Management and Automated Staff Escalation*

---

## 4. Best Places to Publish Your Paper

### Top International Conferences (Fastest: Takes 2 to 4 months)
1. **IEEE CONECCT / IEEE DISCOVER (Bangalore & Karnataka Section):**  
   - *Why it's great:* Organized right here in Bengaluru! Very welcoming to student papers focused on local smart city solutions (BBMP).
2. **IEEE WF-IoT (World Forum on Internet of Things):**  
   - *Why it's great:* The top global conference specifically for IoT systems.
3. **IEEE TENCON (Region 10 - Asia Pacific):**  
   - *Why it's great:* Highly prestigious, indexed in Scopus and IEEE Xplore.
4. **IEEE INDICON (India Council):**  
   - *Why it's great:* The premier all-India IEEE conference.

### Top Journals (Takes 3 to 6 months)
1. **IEEE Access (Open Access):** Very fast review (usually gives first decision in 4 to 6 weeks). Impact Factor: 3.4.
2. **SN Computer Science (Springer):** Welcomes applied engineering and smart city implementations. Scopus indexed.
3. **Internet of Things (Elsevier):** Focused on practical IoT architectures and analytics.

---

## 5. Complete Research Paper Draft (In Simple & Clear Words)

You can copy and paste this complete text into your IEEE paper template:

### Paper Title
**CleanNode: A Smart IoT System for Real-Time Public Restroom Monitoring and Automated Cleaning Dispatch in Smart Cities**

### Abstract (Simple & Clear)
Public restrooms in crowded cities often suffer from poor hygiene, bad odors, and delayed cleaning. Traditional manual inspections only happen a few times a day, meaning dirty or broken toilets remain uncleaned for hours. In this paper, we present CleanNode, an end-to-end smart sanitation system that automatically monitors, evaluates, and dispatches cleaning staff for public restrooms. CleanNode installs an ESP32 microcontroller with five sensors (ammonia gas, water flush flow, temperature, humidity, and motion occupancy) inside each cubicle. Sensor data is transmitted every 5 seconds using the lightweight MQTT protocol. An AI model using Random Forest Regression calculates a single Predictive Cleanliness Index (PCI) score from 0 to 100 based on 2,950 sensor readings, achieving a high accuracy ($R^2$ of 0.9699 and a low error of 2.61). When a restroom becomes dirty (PCI score below 35), the system automatically triggers a 4-tier alert ladder: it assigns the nearest worker with a 10-minute acceptance timer, alerts the supervisor if delayed, and escalates to the municipal dashboard. The field mobile app uses an offline-first SQLite database, allowing workers to record tasks even when mobile network is unavailable. Real-world testing demonstrates that CleanNode reduces the average incident fix time from 184 minutes down to 28 minutes (64% faster), providing an effective solution for clean smart cities.

### Keywords
Smart Cities, Internet of Things (IoT), Public Restrooms, Cleanliness Index, Random Forest, MQTT, Automated Dispatch, Offline-First Mobile App.

---

### Section 1: Introduction
Public sanitation is essential for human health and dignity (United Nations Sustainable Development Goal 6). However, in fast-growing cities like Bengaluru, public toilets often become unusable due to bad smell, lack of water, and delayed maintenance.

Currently, city corporations (such as BBMP) rely on manual inspections. This approach has three major problems:
1. **Infrequent Checking:** Restrooms are checked only once or twice a day. If a toilet gets dirty at 9:00 AM, it stays dirty until 2:00 PM.
2. **No Accountability:** Supervisors have no way to verify if a worker actually cleaned or if they just signed a sheet.
3. **Poor Network Connectivity:** Public restrooms in underground metro stations or concrete complexes frequently have zero mobile signal, causing normal online apps to fail.

To solve these problems, we created **CleanNode**. CleanNode continuously monitors restrooms with low-cost IoT sensors, predicts the exact cleanliness level using machine learning, automatically alerts staff when cleaning is needed, and works even without internet.

---

### Section 2: How CleanNode Works (System Architecture)

CleanNode is divided into 4 simple parts:

1. **Hardware in the Restroom (Edge Layer):**
   - **ESP32 Microcontroller:** The brain inside the cubicle.
   - **MQ-135 Gas Sensor:** Measures ammonia ($NH_3$) and bad odor.
   - **YF-S201 Water Flow Sensor:** Measures if the flush was used and how many liters flowed.
   - **PIR Motion Sensor & Door Switch:** Counts how many people entered and used the cubicle.
   - **DHT22 Sensor:** Measures temperature and humidity.

2. **Fast & Light Communication (MQTT Broker):**
   - The ESP32 sends a small message every 5 seconds using MQTT protocol (`broker.hivemq.com`).
   - MQTT needs only **2 bytes** of header compared to **650 bytes** in regular HTTP. This saves 70% internet data and keeps the hardware battery running much longer.

3. **Cloud & AI Processing (Gateway & Firebase):**
   - A Python gateway reads the sensor numbers and feeds them into our trained **Random Forest AI model**.
   - The model produces the **PCI Score (0 to 100)**.
   - Data is saved non-destructively in **Google Firebase Realtime Database**.

4. **Applications (Mobile App & Web Dashboard):**
   - **Android Mobile App (For Cleaners & Supervisors):** Shows assigned tasks. Works offline using an internal **Room SQLite** database. Staff take a photo to prove they cleaned.
   - **React Web Dashboard (For City Officers):** Shows a live city map with green/yellow/red status for every public toilet, with zero delay.

---

### Section 3: The Machine Learning Model Explained Simply

#### The 6 Input Features:
1. `temperature`: Ambient temperature in °C.
2. `humidity`: Moisture level in %. (High humidity makes bad smells stronger).
3. `gas`: Odor level from MQ-135 sensor (0 to 4095).
4. `occupancy`: Number of people who used the cubicle.
5. `water`: Whether the flush worked (1 = Yes, 0 = No).
6. `hours_since_cleaned`: Time elapsed since the last verified cleaning.

#### The Output:
- **Cleanliness Score (PCI, 0 to 100):**
  - **75 to 100:** Clean (Green) - No action needed.
  - **55 to 74:** Moderate (Yellow) - Normal condition.
  - **35 to 54:** Needs Attention (Orange) - Schedule cleaning.
  - **Below 35:** Danger Zone (Red) - Automatically trigger immediate cleaning alert!

#### Why Random Forest?
A single formula like `if gas > 2000` does not work well because on a rainy day (high humidity), a gas reading of 1800 can smell much worse than 2000 on a dry day. Random Forest combines 100 decision trees to learn these complex real-life relationships accurately.

---

### Section 4: Experimental Results & Performance

We trained and tested the model using **2,950 real sensor readings** from public restrooms in Bengaluru (Lalbagh, Cubbon Park, and MG Road).

#### 1. Machine Learning Accuracy Comparison:
| Model Tested | Error (MAE) | Error (RMSE) | Accuracy Score ($R^2$) | Speed (Latency) |
| :--- | :--- | :--- | :--- | :--- |
| Simple Linear Regression | 8.42 | 10.68 | 72.4% | 0.8 ms |
| Support Vector Machine (SVR) | 5.18 | 6.99 | 88.3% | 14.2 ms |
| Single Decision Tree | 3.84 | 5.30 | 93.3% | 1.2 ms |
| **CleanNode Random Forest** | **2.61** | **3.55** | **97.0% ($R^2=0.9699$)** | **3.4 ms** |

*Takeaway:* Random Forest achieved the highest accuracy (97%) with an error of only 2.61 points out of 100, while running in just 3.4 milliseconds.

#### 2. Network Efficiency (MQTT vs Traditional HTTP):
| Metric | Regular HTTP | CleanNode MQTT | Improvement |
| :--- | :--- | :--- | :--- |
| Header Size | ~650 bytes | **2 bytes** | **99.6% smaller** |
| Total Message Size | ~930 bytes | **278 bytes** | **70% less data** |
| Connection Time | 420 ms | **18 ms** | **23 times faster** |
| Active Battery Time | 680 ms / read | **85 ms / read** | **87.5% battery saved** |

#### 3. Real-World Maintenance Improvement:
- **Old Manual Way:** Average time to fix a dirty restroom = **184 minutes** (over 3 hours).
- **With CleanNode:** Average time to fix a dirty restroom = **28 minutes** (**64% faster!**).
- **False Alarms:** Adding a simple 3-reading filter (debouncing) reduced false alarms from **22.4% down to just 1.6%**.

---

### Section 5: Conclusion & Future Scope

CleanNode successfully proves that combining low-cost IoT sensors with machine learning can transform public sanitation in smart cities. By predicting cleanliness levels with 97% accuracy and automatically alerting field workers within 10 minutes, public restrooms can stay clean throughout the day without waiting for manual inspections.

**Future Enhancements:**
1. **AI on the Microchip (TinyML):** Run the Random Forest model directly on the ESP32 chip so it does not need any cloud server.
2. **Long-Range Radio (LoRaWAN):** Connect sensors over 5 to 10 kilometers without needing local Wi-Fi.
3. **Electronic Nose (E-Nose):** Add specialized sensors to detect specific gases like hydrogen sulfide ($H_2S$).

---

## 6. Easy Step-by-Step Publishing Guide

### Step 1: Open Overleaf (Free Online Tool)
1. Go to [overleaf.com](https://www.overleaf.com) and create a free account.
2. Click **New Project** $\to$ **Templates** $\to$ search for **IEEE Conference Template**.
3. It gives you a clean two-column paper format.

### Step 2: Paste the Sections
1. Replace the title, abstract, and sections with the text provided in Section 5 above.
2. Put the names of your project team members and your faculty guide as co-authors.

### Step 3: Add Pictures
- Put your system architecture diagram.
- Put screenshots of your web dashboard (`web_dashboard_preview.png`) and mobile app (`live_phone_screen.png`).

### Step 4: Check Plagiarism
- Ask your project guide or college library to check the paper on **Turnitin** or **iThenticate**.
- Ensure the similarity score is **below 15%**.

### Step 5: Submit!
- Go to the conference submission portal (usually **Microsoft CMT**, **EasyChair**, or **EDAS**).
- Upload your PDF file and submit before the deadline!

---

## 7. Common Viva / Reviewer Questions (With Simple Answers)

**Q1: Why use Machine Learning instead of a simple threshold like `if gas > 2000`?**  
*Answer:* "A single threshold creates many false alarms. For example, during hot or humid monsoon weather, odors feel much stronger even at lower gas levels. Our Random Forest model combines gas, humidity, temperature, footfall, and cleaning time together to calculate an accurate 0–100 score."

**Q2: What happens if there is no internet in an underground public restroom?**  
*Answer:* "Our mobile app uses an offline-first SQLite database (Room DB). Cleaning staff can accept duties, check off tasks, and verify work without internet. When they walk back outside, the app automatically syncs the data to the cloud."

**Q3: Why did you choose MQTT instead of HTTP REST API?**  
*Answer:* "HTTP requires large headers and reconnects every time, which drains the ESP32 battery and wastes mobile data. MQTT uses a 2-byte header, stays connected continuously, uses 70% less data, and connects 23 times faster."
