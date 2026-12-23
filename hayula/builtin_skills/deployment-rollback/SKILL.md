---
name: deployment-rollback
description: Release software safely and reverse it when something goes wrong. Use when planning or running a deployment, choosing a rollout strategy, writing a rollback plan, or deciding whether to roll back or fix forward.
---
# Deployment and rollback

**Rule:** no deployment without a tested way back.

## Before

- [ ] The exact artifact was tested: image digest or commit, not `latest`
- [ ] Previous artifact is still available, and its version is written down
- [ ] Config and secrets exist in the target environment
- [ ] Database change works with both the old and the new code
- [ ] Backup taken, and a restore has been tested
- [ ] Success checks and rollback triggers agreed, with numbers
- [ ] Someone is available to watch, and the timing is sensible

Get explicit approval before touching production.

## Strategy

| Strategy | Use when |
|---|---|
| Rolling | Stateless service, several copies |
| Blue-green | Instant switch back matters, and spare capacity exists |
| Canary | Enough traffic to compare versions |
| Feature flag | Separate release from deployment |
| Stop and replace | Single machine; accept brief downtime |

## Database changes

Use expand and contract, across separate releases:

1. **Expand:** add the new column or table. Old code still works.
2. **Migrate:** write to both, backfill in batches, compare.
3. **Switch:** read from the new one.
4. **Contract:** drop the old one, only once rollback is no longer needed.

Rolling back code does not restore dropped data.

## Deploy

Record the current version. Release to the smallest group. Check health, errors, latency and one real user action. Wait. Widen. Watch for at least one normal busy period.

A process that is running is not proof that it works. Test the real path.

## Roll back when

- a trigger is met, or
- users are hurt and the cause is not known within minutes

Do not debug in production while users wait. Fix forward only if the fix is small and understood, or rollback would lose data.

```bash
kubectl rollout undo deployment/APP
kubectl rollout status deployment/APP
# Compose: set the previous digest in the file, then
docker compose up -d
```
After rollback: confirm the version, repeat the checks, look for data written by the bad version, clear caches, tell people.

## Models and prompts

They are deployments too. Version the weights, quant, chat template, system prompt and sampling settings together. Keep the old model on disk until the new one has proven itself, and compare them on the same evaluation set first.

## Record

Version from and to, time, who approved, checks run, result.
