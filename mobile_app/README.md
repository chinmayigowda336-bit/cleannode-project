# CleanNode Native Android Mobile Application

The **CleanNode** Android mobile application provides real-time field operations, supervisor audits, and citizen grievance redressal for the CleanNode smart sanitation system.

## 📱 Supported User Roles

1. **Field Cleaning Staff Mode:**
   - Real-time audio-visual task dispatch notifications triggered when cubicle PCI drops below 40.
   - 15-minute countdown SLA timer to complete cleaning.
   - One-tap task completion and verification.

2. **Sanitation Supervisor Mode:**
   - Real-time facility overview and cubicle telemetry inspection.
   - Manual task dispatch and dynamic reassignment when staff members are unavailable.
   - On-site photo audit approvals.

3. **Citizen & Public Mode:**
   - Interactive Google Maps navigation to the nearest clean public restroom.
   - Live cubicle cleanliness status ratings (Green: Excellent, Amber: Moderate, Red: Needs Cleaning).
   - Citizen grievance redressal with in-app camera photo capture and geotagged ticket submission.
   - Trilingual UI localization: **English, Kannada, and Hindi**.

## 🛠️ Tech Stack & Architecture

- **Language:** Kotlin
- **UI Toolkit:** Jetpack Compose (Material 3)
- **Architecture:** Clean Architecture + MVVM (Model-View-ViewModel)
- **Backend / Realtime Sync:** Google Firebase Realtime Database & Firebase Authentication
- **Location Services:** Google Play Services Location API
- **Local Persistence / Offline Caching:** Room / SQLite database with background synchronization

## 🚀 Running the App Locally

1. Open **Android Studio** (Ladybug / Iguana or later).
2. Select **File > Open** and choose this `mobile_app` directory.
3. Allow Gradle to sync all project dependencies.
4. Ensure your Android device has **Developer Options & USB Debugging** enabled (or start an Android Emulator with API Level 31+).
5. Build and launch the application:
   - Click **Run 'app'** (`Shift + F10`) or execute `./gradlew installDebug`.
