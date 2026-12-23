---
name: mobile-native-dev
description: "Build, debug, and package native Android (Kotlin/Compose/JNI) and iOS (Swift/SwiftUI) applications."
---

# Native Mobile Dev Workflow

1. **Android (Kotlin / Compose / NDK):** Keep heavy work off the main thread with coroutines (`Dispatchers.IO`/`Default`). In CMake/JNI bridges, release local refs, guard UTF-8 strings (`ReleaseStringUTFChars`), and check ABI targets (`arm64-v8a`, `x86_64`).
2. **iOS (Swift / SwiftUI):** Use structured concurrency (`async`/`await`, `@MainActor`) for UI updates, avoid force unwraps on external data, and keep signing/provisioning config outside source control.
3. **UI & RTL Resilience:** Support dark/light mode, dynamic font scaling, safe-area insets, and bidirectional Arabic RTL layouts (`LayoutDirection.Rtl` / `environment(\.layoutDirection)`).
4. **Verify Builds & Tests:** Run headless checks before delivering:
   - Android: `./gradlew testDebugUnitTest assembleDebug`
   - iOS (macOS): `xcodebuild test -scheme <Scheme> -destination 'platform=iOS Simulator,name=iPhone 16'`
