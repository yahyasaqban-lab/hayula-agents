---
name: lora-finetuning
description: Fine-tune language models with LoRA or QLoRA using MLX on Apple silicon or TRL and PEFT on NVIDIA. Use when planning a training run, choosing hyperparameters, diagnosing loss curves or overfitting, or merging an adapter into its base model.
---
# LoRA fine-tuning

## Before training

Answer these first; stop if any is missing.

1. **Is fine-tuning the right tool?** It teaches behavior, format, style and dialect. For facts that change, use retrieval (`rag-indexing`).
2. **Is there a baseline?** Score the base model, with a good prompt, on a held-out set.
3. **Is the data checked?** Run `dataset-curation`.
4. **Does the base model's license allow it?** See `model-release`.

## Starting values

Starting points, not rules. Change one thing at a time.

| Setting | Start | Notes |
|---|---|---|
| Rank | 16 | Raise to 32-64 only if train loss plateaus high |
| Learning rate | 1e-4 | Halve it if loss spikes |
| Epochs | 1-3 | Small datasets overfit quickly |
| Max length | 95th percentile of the data | Check what truncation removes |
| Loss | Assistant tokens only | See below |

Do a smoke test first: overfit about 20 examples. If the model cannot memorize them, the pipeline is broken.

## MLX (Apple silicon)

```bash
pip install "mlx-lm[train]"
mlx_lm.lora --model BASE --train --data data/ --iters 1000 --mask-prompt --adapter-path adapters/run1
mlx_lm.lora --model BASE --adapter-path adapters/run1 --data data/ --test
```
- `data/` holds `train.jsonl`, `valid.jsonl` and `test.jsonl`.
- Pointing `--model` at a quantized model makes the run QLoRA.
- `--mask-prompt` counts only the final message of a chat as the completion. Split multi-turn chats if earlier replies should count.
- Set rank in a YAML file passed with `-c`.
- Out of memory: smaller batch, fewer `--num-layers`, `--grad-checkpoint`, shorter sequences.

## TRL and PEFT (NVIDIA)

```python
from peft import LoraConfig
from trl import SFTConfig, SFTTrainer

trainer = SFTTrainer(
    model="BASE",
    train_dataset=train, eval_dataset=valid,
    args=SFTConfig(output_dir="runs/r1", learning_rate=1e-4, num_train_epochs=2,
                   max_length=2048, assistant_only_loss=True,
                   eval_strategy="steps", eval_steps=100, seed=42),
    peft_config=LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, target_modules="all-linear"),
)
trainer.train()
```
`assistant_only_loss` needs `{% generation %}` markers in the chat template. TRL patches some known families; for others, add them or use prompt-completion data.

## Reading the curves

| Pattern | Meaning | Action |
|---|---|---|
| Train down, validation up | Overfitting | Use an earlier checkpoint, more data, lower rank |
| Both flat and high | Not learning | Check masking and template, then learning rate |
| Spikes or NaN | Unstable | Lower learning rate, inspect that batch |
| Very low from the start | Leak or duplicates | Dedup across splits |

Loss close between train and validation is not proof of quality. Near-duplicates across the splits produce the same picture. Judge on the held-out task and by reading outputs.

## Merge

- MLX: `mlx_lm.fuse --model BASE --adapter-path adapters/run1 --save-path fused/`. Its own GGUF export covers only Mistral, Mixtral and Llama style models at fp16; for others, convert the fused folder with llama.cpp. Add `--dequantize` if the base was quantized.
- PEFT: load the base in 16-bit, then `PeftModel.from_pretrained(base, path).merge_and_unload()` and save the model **and tokenizer**.
- After QLoRA, prefer merging into the full-precision base, then quantize once.

Confirm that merged output matches base-plus-adapter on fixed prompts at temperature 0, then go to `quantization-export`.

## Record per run

Base model and revision, dataset hash, config, seed, library versions, best checkpoint, held-out scores against baseline. Check general ability and safety behavior too: narrow tuning can damage both.
