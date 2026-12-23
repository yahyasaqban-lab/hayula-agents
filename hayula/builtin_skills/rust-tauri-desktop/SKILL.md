---
name: rust-tauri-desktop
description: "Build, secure, and package cross-platform desktop apps with Rust and Tauri v2."
---

# Rust & Tauri v2 Desktop Workflow

1. **Typed IPC Commands:** Expose Rust backend logic via `#[tauri::command]` returning `Result<T, String>` (serializable errors, never unwrap on untrusted IPC inputs). Share async state safely with `tauri::State` (`Arc`/`tokio::sync::Mutex`).
2. **Least-Privilege Security:** Configure `src-tauri/capabilities/*.json` with only required permissions (scope `fs`, `shell`, and `http` tightly). Set a strict Content Security Policy (CSP) in `tauri.conf.json` and avoid exposing raw shell execution to untrusted webviews.
3. **Frontend & Backend Sync:** Keep version numbers synchronized across `src-tauri/tauri.conf.json`, `src-tauri/Cargo.toml`, and `package.json`. Emit typed events for streaming progress rather than blocking IPC calls.
4. **Verify & Package:** Run `cargo check` / `cargo test` in `src-tauri/` plus frontend build checks, then verify platform bundles (`.deb`, `.rpm`, `.AppImage`, `.dmg`, `.msi`) with `tauri build --bundles <fmt>`.
