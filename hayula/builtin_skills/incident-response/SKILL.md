---
name: incident-response
description: Handle a live outage, security breach or data loss, then write the postmortem. Use when a production service is down or badly degraded, a system may be compromised, or someone asks for an incident timeline, status update or postmortem.
---
# Incident response

**Order:** protect people and data, restore service, then find the root cause.

## First 10 minutes

1. Confirm it is real and state the impact: who, what, since when.
2. Set the severity.
3. Name one lead. Start a timeline with timestamps and time zone.
4. Ask: **what changed?** Deploys, config, certificates, traffic, disk, dependencies.
5. Post the first update, even if the cause is unknown.

| Severity | Meaning | Updates |
|---|---|---|
| 1 | Main service down, data loss or active breach | Every 30 min |
| 2 | Major feature broken or many users affected | Hourly |
| 3 | Limited impact, workaround exists | Daily |

## Stabilize

Prefer the fastest reversible action: roll back, turn off the feature, fail over, add capacity, limit traffic. Change one thing at a time and record it.

Before restarting anything, save logs and state if that takes under a minute. A restart destroys evidence.

An agent may read logs and metrics freely. It must get approval before restarts, rollbacks, deletions, access changes or messages to customers, unless a runbook already grants them.

## If it may be a security incident

- Do not power off or wipe the machine. Isolate it from the network.
- Discuss it on a channel the attacker cannot read.
- Preserve evidence: disk or VM snapshot, logs, hashes, who handled them.
- Revoke sessions and rotate credentials from a **clean** machine.
- Look for persistence: new accounts, keys, scheduled jobs, startup items, OAuth grants.
- Tell the security, legal and management contacts early. Notification deadlines may apply and differ by country and contract; a lawyer decides.
- Rebuild from known-good sources instead of cleaning.

## Status update

```
[Severity] Service - Investigating | Identified | Monitoring | Resolved
Impact: who is affected and how
Known: confirmed facts only
Doing: current action
Next update: time
```
Never guess at causes in public.

## Close

Resolved means metrics are normal, users confirm, and it has held for an agreed time. Remove temporary fixes or give each an owner.

## Postmortem, within a week

Summary, impact in numbers, timeline, root and contributing causes, what worked, what did not, actions with owner and date.

Blameless: ask why the system allowed the mistake. "Be more careful" is not an action. Include at least one that improves detection.
