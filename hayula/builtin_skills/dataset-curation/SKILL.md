---
name: dataset-curation
description: Build and check training or evaluation datasets for language models. Use when collecting, cleaning, deduplicating, formatting or splitting data, applying chat templates, generating synthetic examples, or checking for test-set leakage.
---
# Dataset curation

## Order of work

1. **Write the spec.** What should the model do afterwards? Which inputs, languages and dialects? What does a bad answer look like?
2. **Record the source** of every item: origin, license, date, transformation. Drop items you cannot account for.
3. **Clean.** Fix encoding, strip boilerplate, drop empty or truncated items, remove personal data and secrets.
4. **Deduplicate, then split.** Splitting first leaks near-duplicates into the test set.
5. **Check** with the script, then read 50 random samples yourself.
6. **Freeze and hash** each version. Never edit a released one in place.

```bash
python scripts/check_dataset.py train.jsonl valid.jsonl test.jsonl
```
It reports malformed rows, role errors, empty replies, duplicates inside a file, and overlap between files. It catches exact matches after normalization only. For near-duplicates, add MinHash or embedding similarity.

## Format

One JSON object per line:
```json
{"messages": [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}]}
```
- Store messages, not pre-rendered template text, so the data survives a change of model.
- Render a few rows with the target tokenizer's `apply_chat_template` and read the output. Look for doubled BOS tokens and missing end-of-turn tokens.
- Keep system prompts varied, or the model will depend on one.

## Splitting

Group by source (document, author, conversation), then split the groups. A random row split leaks when one document yields many rows. Use a time split if the model will face newer data.

## Synthetic data

- Check that the generator model's license permits training on its output.
- Vary the seeds, personas and difficulty. Repeating one prompt gives one style.
- Filter with something other than the generator: rules, code execution or a different model. Then sample by hand.
- Label synthetic rows and track their share. Keep the test set human-written or human-verified.

## Arabic data

Use `arabic-nlp-rtl` for normalization. Tag each row's variety (MSA, Gulf, Levantine, Egyptian, Maghrebi), report counts for each, and do not count translated English as native Arabic.

## Deliver

The dataset files plus a card: purpose, sources, licenses, row counts by split and category, cleaning steps, known gaps, hash.
