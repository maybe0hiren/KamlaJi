# Kamla Android Application — Setup & Build Guide (Phase 1)

## 1. Prerequisites
- Flutter SDK (`>=3.24` / Dart `>=3.4`)
- Android SDK (API 35) & JDK 17
- Target Android smartphone (Android 8.0+ / API 26+, optimised for 4 GB RAM)

Verify your Flutter toolchain:
```bash
flutter doctor
```

## 2. Installing Dependencies & Running Static Analysis
```bash
cd android_app
flutter pub get
flutter analyze
flutter test
```

## 3. Building & Installing the APK
Debug APK (for direct USB testing via `adb`):
```bash
flutter build apk --debug
adb install -r build/app/outputs/flutter-apk/app-debug.apk
```
Release APK (smaller memory & storage footprint on 4 GB RAM / 64 GB storage devices):
```bash
flutter build apk --release
adb install -r build/app/outputs/flutter-apk/app-release.apk
```

## 4. First-Run Configuration on Android
1. Open **Kamla** on your Android phone.
2. Tap the **Settings** icon (top right).
3. Enter your Debian Host LAN address (e.g., `http://192.168.1.100:8765`) and the `KAMLA_API_TOKEN` configured in `host/.env`.
4. Tap **Save & Connect**. The status chip should turn green (**Host Online**).
5. Grant **Microphone** permission (and **Notifications** permission on Android 13+ if enabling the wake-word foreground service).

## 5. Wake-Word ("Kamlaji") Setup
- Android 14+ requires an explicit foreground microphone service (`FOREGROUND_SERVICE_TYPE_MICROPHONE`) and a visible ongoing notification while background wake-word listening is active.
- The native Kotlin `WakeWordForegroundService` is pre-wired via `MethodChannel` / `EventChannel`.
- To enable offline custom wake-word detection for **"Kamlaji"**:
  1. Train a `"Kamlaji"` keyword model via Picovoice Console (`kamlaji_android.ppn`) or `openWakeWord` (`kamlaji.onnx`).
  2. Place the model file in `android_app/assets/wakeword/`.
  3. Uncomment the corresponding dependency in `android_app/android/app/build.gradle.kts` and connect its `AudioRecord` detection callback in `WakeWordForegroundService.kt` to broadcast `MainActivity.ACTION_WAKEWORD_DETECTED`.
- Push-to-Talk works immediately without any extra wake-word model asset and uses the exact same voice pipeline.

## 6. Testing Voice Interaction
1. Tap or hold **Hold or Tap to Talk** and ask *"What time is it?"* — should answer almost instantly from the Debian Host clock.
2. Ask *"Tell me about reinforcement learning"* followed by *"What about PPO?"* — verifies streaming female voice playback and conversational context.
3. Ask *"What is the weather like in Pune?"* — verifies Google Search invocation and clickable source chips in the transcript card.

