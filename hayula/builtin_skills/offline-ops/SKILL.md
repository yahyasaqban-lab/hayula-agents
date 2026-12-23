---
name: offline-ops
description: Install, run and update software and models without internet access. Use for air-gapped machines, offline package and model bundles, local mirrors, moving updates by removable media, or proving that a system makes no outside calls.
---
# Offline operations

## Build the bundle (connected machine)

Match the target's OS, CPU architecture, Python version and GPU driver. Most failures come from a mismatch here.

```bash
# Python
pip download -r requirements.lock -d bundle/wheels --only-binary=:all: \
  --platform manylinux2014_x86_64 --python-version 3.12
# Containers
docker pull --platform linux/amd64 IMAGE@sha256:DIGEST
docker save IMAGE@sha256:DIGEST -o bundle/images/app.tar
# Models
hf download ORG/MODEL --revision COMMIT --local-dir bundle/models/MODEL
# Integrity
cd bundle && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS
```
Pin everything: lock files, image digests, model commits. Include the docs, licenses, installers and a rollback copy of the current version. Sign `SHA256SUMS`, since a checksum alone does not prove who made the bundle.

## Install (offline machine)

```bash
sha256sum -c SHA256SUMS                # macOS: shasum -a 256 -c SHA256SUMS
pip install --no-index --find-links wheels -r requirements.lock
docker load -i images/app.tar
export HF_HUB_OFFLINE=1
```
Images saved by digest may load without a tag; re-tag them by image ID. Scan removable media before use, and record who moved what and when.

## Prove that it is offline

Do not trust a setting. Test it:

1. Run in a network namespace or container with no network: `docker run --network none ...`
2. Run the full workflow, including first start and error paths.
3. Watch for DNS queries and outbound connections for a realistic period.

Common hidden calls: telemetry, update checks, web fonts, CDN scripts, tokenizer or model downloads, license checks, certificate revocation, time sync.

## Design for poor connectivity

- Write locally first; sync later through a queue.
- Give each operation a unique ID so retries do no harm.
- Decide the conflict rule before building: last write wins, merge, or ask a person.
- Use resumable transfers and show the user the last sync time.
- Run a local time source. Clock drift breaks TLS, tokens and conflict handling.

## Update cycle

Schedule bundles, test each on a matching staging machine, keep the previous one for rollback, and track security fixes. An offline system still needs patches: USB drives and insiders remain risks.
