---
name: scheduled-tasks
description: Create and debug jobs that run later or on a schedule with cron, systemd timers, launchd or Windows Task Scheduler. Use for recurring agent runs, backups and reports, services that must start at boot, or jobs that silently fail to run.
---
# Scheduled tasks

## Confirm first

What runs, when and in which **time zone**, on which machine, as which user, what it may change, and who is told when it fails. Check for an existing job that does the same.

## Every job needs

- **Absolute paths.** Schedulers do not load your shell profile.
- **A lock**, so runs never overlap.
- **A timeout.**
- **Safe repeats:** running twice causes no harm.
- **Logs** with rotation.
- **A failure alert**, plus a check that notices when it did not run at all.

## Choose

| System | Use |
|---|---|
| Linux | systemd timer: logs, missed-run catch-up, dependencies. Cron for simple jobs |
| macOS | launchd |
| Windows | Task Scheduler |

**cron**
```
CRON_TZ=Asia/Kuwait
15 7 * * 0-4 /usr/bin/flock -n /tmp/report.lock /usr/bin/timeout 600 /opt/app/report.sh >> /var/log/report.log 2>&1
```
`CRON_TZ` is not supported by every cron. Check yours. In a crontab, `%` must be written `\%`.

**systemd timer**
```ini
[Timer]
OnCalendar=Sun..Thu 07:15 Asia/Kuwait
Persistent=true
RandomizedDelaySec=60
[Install]
WantedBy=timers.target
```
Check with `systemd-analyze calendar "..."` and `systemctl list-timers`.

**launchd**
```bash
plutil -lint ~/Library/LaunchAgents/com.example.job.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.example.job.plist
launchctl kickstart -k gui/$(id -u)/com.example.job
launchctl print gui/$(id -u)/com.example.job
```

## launchd service that hangs at boot

Check in this order:

1. **Agent or daemon?** LaunchAgents start only after login. A boot service belongs in `/Library/LaunchDaemons`, owned by root, mode 644.
2. **Does it daemonize itself?** It must stay in the foreground.
3. **Is a dependency missing?** Network and external volumes may not be ready. launchd has no simple dependency order, so make the program wait and retry with a limit.
4. **Environment:** set `EnvironmentVariables` and `WorkingDirectory`; use full paths.
5. **Output:** set `StandardOutPath` and `StandardErrorPath`, and read them.
6. **Privacy permissions:** a background job may be blocked from protected folders or removable volumes with no visible prompt.
7. **FileVault:** the data volume stays locked until someone logs in after a reboot.

## Agent jobs

A scheduled agent has no one to ask. Write a complete standalone prompt, allow only the tools it needs, cap time and spend, and stop at anything irreversible. Report "nothing to do" clearly, so silence always means a fault.

## Verify

Run it once by hand **through the scheduler**, not directly. Confirm the output, the log and the next run time. Then make it fail on purpose and confirm the alert arrives.
