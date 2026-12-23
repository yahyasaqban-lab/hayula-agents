---
name: local-llm-gguf
description: "Configure, quantize, and benchmark local GGUF models and multimodal mmproj pipelines with llama.cpp."
---

# Local LLM & GGUF Workflow

1. **Size Memory Budget:** Estimate runtime memory before downloading: `weights_gb + kv_cache_gb + ~1–2 GB overhead`. Prefer `Q4_K_M` for tight VRAM/RAM, `Q6_K`/`Q8_0` when quality matters and memory allows, and `imatrix` quantization for smaller (`<= 8B`) models.
2. **Quantize Safely:** Keep an unquantized source or `F16`/`BF16` GGUF when possible, then run:
   - `llama-quantize model-f16.gguf model-q4_k_m.gguf Q4_K_M`
   - Pass `--imatrix imatrix.dat` when quantizing aggressively (`IQ4_XS`, `Q3_K_M`).
3. **Run `llama-server` & Vision (`mmproj`):** Tune GPU offload (`-ngl`), context size (`-c`), flash attention (`-fa`), and KV-cache quantization (`--cache-type-k q8_0 --cache-type-v q8_0`). Attach vision projectors explicitly with `--mmproj mmproj-*.gguf`.
4. **Verify Performance:** Benchmark prompt processing and token generation before deploying:
   - `llama-bench -m model-q4_k_m.gguf -ngl 99 -p 512 -n 128`
   - Run a short smoke query against `/v1/chat/completions` and verify tool-call/stop-token behavior.
