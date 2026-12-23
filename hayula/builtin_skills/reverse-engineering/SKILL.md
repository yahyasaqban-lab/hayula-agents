---
name: reverse-engineering
description: "Perform static and dynamic reverse engineering on native binaries, libraries, and mobile APKs."
---

# Reverse Engineering Workflow

1. **Isolate First:** Analyze untrusted binaries/APKs only inside an isolated VM or sandbox container. Record SHA-256 hashes before touching the artifact.
2. **Initial Triage:** Inspect format, architecture, symbols, protections, and strings:
   - `file <bin> && rabin2 -I <bin>` or `readelf -hS <bin>` (`otool -hv` on macOS)
   - `checksec --file=<bin>` and `strings -n 6 <bin> | head -n 200`
3. **Static Analysis:**
   - Native binaries: `objdump -d`, `rizin`/`radare2`, or Ghidra headless (`analyzeHeadless`) to recover control flow and key functions.
   - Android APKs: decompile with `jadx -d out/ app.apk` and inspect `AndroidManifest.xml`, exported components, and JNI native libraries.
4. **Dynamic Tracing:** Run under controlled inputs using `strace`/`ltrace` for syscalls/library calls and `gdb` (or `lldb`) for breakpoints, registers, and memory inspection. Document offsets, addresses, and reproducible steps clearly.
