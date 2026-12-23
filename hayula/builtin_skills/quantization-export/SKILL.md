---
name: quantization-export
description: Convert and quantize models to GGUF for llama.cpp and Ollama, or to 4-bit AWQ for vLLM, and measure the quality lost. Use when shrinking a model, choosing a quant level, building an importance matrix, or debugging a bad quantized model.
---
# Quantization and export

Always quantize from the 16-bit model. Requantizing an already quantized file can badly reduce quality.

## Choose a target

| Need | Start with |
|---|---|
| llama.cpp, Ollama, good default | GGUF Q4_K_M |
| More quality, memory available | GGUF Q5_K_M, Q6_K or Q8_0 |
| Below 4 bits | GGUF with an importance matrix, tested carefully |
| vLLM on NVIDIA | W4A16 through llm-compressor |

Small models lose more at low bit widths than large ones.

## GGUF

```bash
python convert_hf_to_gguf.py ./fused --outfile model-f16.gguf --outtype auto
llama-imatrix -m model-f16.gguf -f calibration.txt -o imatrix.gguf
llama-quantize --imatrix imatrix.gguf model-f16.gguf model-Q4_K_M.gguf Q4_K_M
```
- The importance matrix is optional at Q4 and above, and strongly advised below that.
- Calibration text must resemble real use. For an Arabic model, include Arabic in the relevant dialects; English-only calibration favors English.
- `--dry-run` simulates the run. `--target-size` or `--target-bpw` picks tensor types to meet a budget.
- To ship an adapter separately, use `convert_lora_to_gguf.py --base BASE_DIR ADAPTER_DIR`. It expects PEFT layout, so merge MLX adapters instead.

## AWQ for vLLM

AutoAWQ is deprecated; use llm-compressor.

```python
from llmcompressor import oneshot
from llmcompressor.modifiers.quantization import QuantizationModifier
from llmcompressor.modifiers.transform.awq import AWQModifier

recipe = [AWQModifier(),
          QuantizationModifier(targets=["Linear"], scheme="W4A16_ASYM", ignore=["lm_head"])]
oneshot(model=model, dataset=calib, recipe=recipe,
        max_seq_length=2048, num_calibration_samples=256)
```
The `AWQModifier` import path and arguments have moved between releases. Match the example for the installed version.

## Measure the damage

```bash
llama-perplexity -m model-f16.gguf -f heldout.txt --kl-divergence-base base.kld
llama-perplexity -m model-Q4_K_M.gguf --kl-divergence-base base.kld --kl-divergence
```
Use held-out text, not the calibration text. Then:

1. Run the task evaluation on both the 16-bit and quantized versions (`eval-benchmarking`).
2. Compare fixed prompts at temperature 0, covering Arabic, code, long context and tool calls.
3. Benchmark speed and memory on the target device.

Set the acceptable drop **before** looking at results.

## If the output is broken

Test the 16-bit GGUF first. If that is also broken, the fault is in the conversion, tokenizer or chat template, not the quantization. If only the quant is broken, try the next size up, then an importance matrix.

## Deliver

Quantized file, checksum, exact commands, tool version, and a table of size, speed and quality against 16-bit.
