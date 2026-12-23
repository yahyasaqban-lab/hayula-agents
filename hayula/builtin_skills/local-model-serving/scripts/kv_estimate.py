#!/usr/bin/env python3
"""Estimate memory for a standard-attention LLM: weights + KV cache + overhead."""
import argparse, json

BYTES = {"f16": 2.0, "bf16": 2.0, "q8_0": 34 / 32, "q4_0": 18 / 32}

def kv_gib(cfg, ctx, parallel, dtype):
    cfg = cfg.get("text_config", cfg)
    layers = cfg["num_hidden_layers"]
    heads = cfg["num_attention_heads"]
    kv_heads = cfg.get("num_key_value_heads") or heads
    head_dim = cfg.get("head_dim") or cfg["hidden_size"] // heads
    return 2 * layers * kv_heads * head_dim * ctx * parallel * BYTES[dtype] / 2**30

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", required=True, help="Hugging Face config.json")
    p.add_argument("--weights-gb", type=float, required=True, help="weight file size in GiB")
    p.add_argument("--ctx", type=int, default=8192, help="context per request")
    p.add_argument("--parallel", type=int, default=1, help="concurrent requests")
    p.add_argument("--kv-type", choices=BYTES, default="f16")
    p.add_argument("--overhead-gb", type=float, default=1.5)
    p.add_argument("--memory-gb", type=float, help="usable memory, for a fit verdict")
    a = p.parse_args()
    with open(a.config, encoding="utf-8") as f:
        kv = kv_gib(json.load(f), a.ctx, a.parallel, a.kv_type)
    total = a.weights_gb + kv + a.overhead_gb
    print(f"weights {a.weights_gb:.1f} + kv {kv:.1f} + overhead {a.overhead_gb:.1f} = {total:.1f} GiB")
    if a.memory_gb:
        print("FITS" if total <= a.memory_gb else "DOES NOT FIT", f"in {a.memory_gb:.1f} GiB")

if __name__ == "__main__":
    main()
