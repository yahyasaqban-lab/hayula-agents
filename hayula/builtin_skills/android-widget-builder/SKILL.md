---
name: android-widget-builder
description: Build, modify, or fix Android Home Screen widgets (Glance / RemoteViews).
---

# Android Widget Builder

1. **Layout & Sizing:** Design for standard Android launcher grid cells (`2x2`, `4x1`, `4x2`) with responsive padding and Material You (`dynamicColor`) support.
2. **Implementation:** Use Jetpack Glance (`GlanceAppWidget`) or clean `RemoteViews` XML with explicit `PendingIntent` click actions.
3. **Verify:** Check text truncation, contrast in light/dark mode, and battery-safe update intervals (`WorkManager` / `updatePeriodMillis`).
