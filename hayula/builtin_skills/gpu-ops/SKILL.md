---
name: gpu-ops
description: Set up, monitor and troubleshoot GPUs for AI work. Use for driver and CUDA problems, out-of-memory errors, multi-GPU builds, power, cooling and PCIe planning, throttling, or a GPU that is missing or slow.
---
# GPU operations

## First look

```bash
nvidia-smi
nvidia-smi -q -d TEMPERATURE,POWER,CLOCK,PERFORMANCE
nvidia-smi topo -m
sudo dmesg -T | grep -iE "xid|nvrm|pcie"
python -c "import torch; print(torch.__version__, torch.version.cuda, torch.cuda.is_available())"
```
The CUDA version in `nvidia-smi` is the highest the driver supports, not what is installed. PyTorch wheels carry their own CUDA runtime, so usually only the driver must be new enough.

On Apple silicon use Activity Monitor or `sudo powermetrics --samplers gpu_power`.

## Out of memory

1. See who holds the memory: `nvidia-smi`. Ask before stopping a process you did not start.
2. Inference: reduce context, parallel requests, then quant size.
3. Training: reduce batch size and use gradient accumulation; enable gradient checkpointing; shorten sequences; use QLoRA.
4. "Reserved but unallocated" is large: try `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`.
5. Memory climbs every step: something keeps tensors alive, often a loss logged without `.item()`.

## Slow GPU

| Finding | Likely cause |
|---|---|
| Low utilization | Data loading, CPU bottleneck, tiny batch |
| High temperature, falling clocks | Cooling, dust, blocked airflow |
| Clocks capped, temperature fine | Power limit |
| PCIe width lower than expected under load | Slot, riser or lane sharing |

Check the PCIe link under load; it drops at idle to save power. GDDR6X cards such as the RTX 3090 can throttle on memory temperature while the core looks fine.

## Planning a multi-GPU machine

Check all of these against the exact card and board manuals before buying:

- **Space:** length, thickness and slot spacing. Open-air cards placed side by side overheat; blower cards or risers help.
- **Lanes:** CPU lanes, and which slots share them. Layer-split inference tolerates few lanes; training and tensor parallelism need more.
- **Power:** GPUs + CPU + 20-30% margin for spikes. Use separate PSU cables per connector; no daisy chains. Never mix modular cables between PSU brands.
- **Wall circuit:** total draw against the breaker, sustained.
- **Heat:** almost all power becomes room heat. Plan cooling for the hottest month.
- **OEM workstations:** proprietary PSUs and connectors, and limited GPU power cables.
- **BIOS:** Above 4G Decoding on.

Power-limiting often costs little speed: `sudo nvidia-smi -pl WATTS`. Benchmark at several limits. The setting resets at reboot.

## Missing or unstable GPU

Reseat the card and power, test it alone, test another slot, and check BIOS. Look up Xid codes in NVIDIA's documentation. Errors that follow the card point to hardware; errors that follow the slot point to the board or riser.

Before a long job, run a 30-60 minute load test while logging temperature, power and clocks. Checkpoint often. Shut down and unplug before touching hardware.
