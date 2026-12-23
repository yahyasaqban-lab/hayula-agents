---
name: nostr-bitcoin-protocols
description: "Implement and test Nostr NIP protocols (Schnorr events, relays, NIP-34) and Bitcoin script/Taproot workflows."
---

# Nostr & Bitcoin Protocols Workflow

1. **Test Safely Only:** Always develop and test Bitcoin scripts/transactions on `regtest` or `signet`—never handle mainnet private keys or mnemonics in code, logs, or prompts.
2. **Nostr Events & Relays:** Serialize events canonically as `[0, pubkey, created_at, kind, tags, content]`, hash with SHA-256, and verify BIP-340 Schnorr signatures on every received event. Handle WebSocket reconnects, `EOSE`, duplicate event IDs, and relay `OK` responses cleanly.
3. **NIP-34 Git Workflows:** Validate NIP-34 repository announcement (`30617`), patch (`1617`), and status tags carefully, verifying commit hashes and patch application inside a clean git repo.
4. **Bitcoin Script / Taproot:** Double-check endianness (txid display vs internal byte order), sighash flags, fee rates (sat/vB), and dust limits. Verify script execution with `bitcoin-cli -regtest` or dedicated protocol unit tests.
