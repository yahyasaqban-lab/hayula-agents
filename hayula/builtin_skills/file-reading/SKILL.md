---
name: file-reading
description: Safely inspect large or binary files from disk without flooding the context window.
---

# Disk File Inspection Rules

- Never `cat` an unknown or huge file straight into stdout.
- Check size and line count first: `ls -lh <path> && wc -l <path>`.
- For large text/logs/trees, inspect selectively with `head`, `tail`, `sed -n 'start,endp'`, `rg` (ripgrep), or `awk`.
- For binary office files, route to the matching skill (`pdf`, `docx`, `xlsx`, `pptx`).
- When summarizing, report exact counts, ranges, and file paths.
