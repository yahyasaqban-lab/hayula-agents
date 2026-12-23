---
name: model-release
description: Package and publish a trained model with a model card, license, version, checksums and evaluation results. Use when releasing or updating weights, adapters or quantized files on Hugging Face or an internal registry.
---
# Model release

## Gate: do not publish until all pass

- [ ] Base model license read. Naming, attribution and use restrictions met.
- [ ] Dataset licenses permit this use, including any synthetic-data generator's terms.
- [ ] Evaluated against the base model on held-out data. Regressions are written down.
- [ ] Checked for memorized personal data and secrets.
- [ ] Fresh download loads and answers correctly on a clean machine.
- [ ] No tokens, private paths, hostnames or optimizer states in the folder.
- [ ] The owner approved publishing. A public release can be copied and never fully recalled.

## Version

- Major: new base model or incompatible chat template.
- Minor: retrained or new data.
- Patch: card, config or packaging fix with unchanged weights.

Tag the release. Never replace weights under an existing tag.

## Files

`README.md`, license, config, tokenizer files, chat template, `*.safetensors`, checksums. Put GGUF builds in a separate repo or folder with the quant in each file name. Prefer safetensors; pickle files can run code when loaded.

## Model card

```markdown
---
license: <id>
base_model: <org/model>
language: [ar, en]
pipeline_tag: text-generation
---
# Name and version
One sentence: what it is and who it is for.
## Intended use and out of scope
## Quick start         (a snippet that was actually run)
## Training            (data, method, key settings, hardware)
## Evaluation          (table: base vs this model, with test-set size)
## Limitations         (known failures, weak dialects, safety gaps)
## License and attribution
```

Rules for claims: every number has a dataset, sample size and command. Compare with the base model. Training loss is not an evaluation result. Never write "state of the art" without a cited comparison.

## Publish

```bash
hf auth whoami
hf upload ORG/MODEL ./release . --commit-message "v2.0.0"
```
Upload to a **private** repo first, test the download, then make it public. Afterwards, record the commit hash and announce only what the card supports.

## If something is wrong

Put a notice at the top of the card, publish a fixed version, and explain what changed. For leaked secrets or personal data, take the files down, rotate the credentials and follow `incident-response`.
