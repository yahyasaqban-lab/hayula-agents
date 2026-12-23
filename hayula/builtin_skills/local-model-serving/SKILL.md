---
name: local-model-serving
description: Serve LLMs on local hardware with llama.cpp, Ollama, vLLM or MLX. Use when choosing an engine, checking whether a model fits in memory, starting or tuning an inference server, serving LoRA adapters, or fixing slow or failing local inference.
---
# Local model serving

## 1. Pick the engine

| Situation | Engine |
|---|---|
| Mac, or mixed CPU/GPU, or GGUF file | llama.cpp (`llama-server`) |
| Mac, safetensors/MLX weights, MLX adapters | `mlx_lm.server` |
| NVIDIA, many concurrent requests | vLLM |
| Quick single-user setup | Ollama |

vLLM needs the weights and KV cache in GPU memory. If the model does not fit, use llama.cpp with offload rather than forcing vLLM.

## 2. Check that it fits before downloading

Total = weights (file size) + KV cache + about 1-2 GB overhead.

```bash
python scripts/kv_estimate.py --config path/to/config.json --weights-gb 4.7 --ctx 32768 --parallel 4
```

The script assumes standard attention. It overestimates for models with latent, sliding-window or hybrid attention; for those, trust the server's startup log. On Apple silicon the GPU cannot use all unified memory, so leave a clear margin.

If it does not fit, in this order: shorten context, reduce parallel slots, quantize the KV cache to q8_0, choose a smaller weight quant, offload layers.

## 3. Start it

**llama.cpp**
```bash
llama-server -m model.gguf -c 32768 -np 4 -ngl auto --metrics
```
- `-ngl auto` is the default; use `all` to demand full offload and fail loudly.
- `-ctk q8_0 -ctv q8_0` shrinks the KV cache.
- `-ncmoe N` keeps the MoE weights of the first N layers on CPU. Try this first for large MoE models.
- `-sm layer -ts 3,1` splits across unequal GPUs.
- `--lora adapter.gguf` loads an adapter in GGUF format.
- Check the log for context per slot. Do not assume each slot gets the full `-c`.

**vLLM**
```bash
vllm serve MODEL --max-model-len 32768 --gpu-memory-utilization 0.9 --tensor-parallel-size 2
```
- The GPU count for tensor parallelism must divide the attention heads evenly.
- Adapters: `--enable-lora --lora-modules name=path --max-lora-rank 64`. The rank limit must be at least the adapter's rank.
- `VLLM_ALLOW_RUNTIME_LORA_UPDATING=True` lets API callers load adapters from paths. Never set it on an endpoint untrusted users can reach.

**Ollama**
```
FROM ./model.gguf
PARAMETER num_ctx 16384
```
`ollama create NAME -f Modelfile`, then `ollama ps` to confirm GPU placement and allocated context. Set `num_ctx` explicitly; a small default silently truncates prompts.

**MLX**: `mlx_lm.server --model PATH --adapter-path adapters/`

## 4. Verify

1. Call the endpoint once and read the actual text. Garbage output usually means a wrong chat template.
2. Benchmark: `llama-bench -m model.gguf -p 512 -n 128 -r 5`. Record prompt and generation speed separately, with the engine build, quant, context and hardware.
3. Load test at the concurrency you expect. Single-stream speed does not predict it.

## Troubleshooting

| Symptom | Check |
|---|---|
| Slow generation | Layers on CPU, swap in use, thermal throttling |
| Slow first token | Long prompt, no prefix cache, tiny batch |
| Endless output | Stop token or chat template mismatch |
| Forgets early text | Context truncated; read the allocated size |
| OOM after a while | KV cache grew with concurrency; lower slots or context |

## Security

Servers bind to localhost by default. To expose one on a LAN, set an API key (`--api-key-file`, not a key on the command line, which shows in process lists) and firewall the port. Never publish a raw inference port to the internet.

Flags change often. If one is rejected, run `--help` on the installed build instead of guessing.
