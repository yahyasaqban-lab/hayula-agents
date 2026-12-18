"""Approval policy for actions that touch the host: shell commands and Python code."""

from __future__ import annotations

import re
import sys
import threading
from typing import Callable

_COMMAND_RULES: list[tuple[str, str]] = [
    (r"\brm\s+(-[a-zA-Z]*[rRf][a-zA-Z]*\s+)+", "recursive or forced delete"),
    (r"\bsudo\b|\bdoas\b|\bsu\s+-", "runs as administrator"),
    (r"\b(curl|wget|iwr|Invoke-WebRequest)\b[^|;&]*\|\s*(ba|z|k)?sh\b", "pipes a download into a shell"),
    (r"\b(curl|wget)\b[^|;&]*\|\s*(python|perl|ruby|node)\b", "pipes a download into an interpreter"),
    (r"\b(iex|Invoke-Expression)\b", "evaluates a string as PowerShell"),
    (r"\bmkfs(\.\w+)?\b|\bdiskutil\s+(erase|partition)|\bformat\s+[a-zA-Z]:", "formats a disk"),
    (r"\bdd\s+.*\bof=/dev/", "writes raw to a device"),
    (r">\s*/dev/(sd|nvme|disk)", "writes raw to a device"),
    (r"\bchmod\s+(-R\s+)?[0-7]*777\b|\bchown\s+-R\b", "broad permission change"),
    (r":\(\)\s*\{\s*:\|:&\s*\};:", "fork bomb"),
    (r"\b(shutdown|reboot|halt|poweroff)\b", "shuts down or restarts the machine"),
    (r"\bgit\s+push\b.*(--force|-f\b)|\bgit\s+reset\s+--hard\b|\bgit\s+clean\s+-[a-z]*f", "destructive git operation"),
    (r"\bRemove-Item\b.*-Recurse|\brmdir\s+/s\b|\bdel\s+/[sq]", "recursive delete"),
    (r"\b(launchctl|systemctl|crontab|schtasks)\b", "changes services or scheduled tasks"),
    (r"(~|\$HOME|%USERPROFILE%)/?\.(ssh|aws|gnupg|config/gcloud)|id_rsa|id_ed25519", "touches credentials"),
    (r"\b(pip|pip3|npm|brew|apt|apt-get|yum|dnf|choco|winget)\s+(install|uninstall|remove)\b", "installs or removes software"),
    (r">>?\s*~?/?\.(bash|zsh)(rc|_profile)|\.profile\b", "edits shell startup files"),
]

_PYTHON_RULES: list[tuple[str, str]] = [
    (r"\bshutil\.rmtree\b|\bos\.(remove|unlink|rmdir|removedirs)\b|\.unlink\(", "deletes files"),
    (r"\bsubprocess\b|\bos\.(system|popen|exec\w*|spawn\w*)\b|\bpty\.spawn\b", "runs shell commands"),
    (r"\b(ctypes|winreg)\b", "low-level system access"),
    (r"\.(ssh|aws|gnupg)\b|id_rsa|id_ed25519", "touches credentials"),
]

_cmd_res = [(re.compile(p, re.IGNORECASE), r) for p, r in _COMMAND_RULES]
_py_res = [(re.compile(p), r) for p, r in _PYTHON_RULES]


def assess_command(command: str) -> list[str]:
    return sorted({reason for rx, reason in _cmd_res if rx.search(command)})


def assess_python(code: str) -> list[str]:
    return sorted({reason for rx, reason in _py_res if rx.search(code)})


POLICIES = ("ask", "always", "never")


class Approver:
    """Decides whether an action may run. Subclasses implement `ask`."""

    def __init__(self, policy: str = "ask"):
        if policy not in POLICIES:
            raise ValueError(f"safety.approval must be one of {POLICIES}, got {policy!r}")
        self.policy = policy
        self._lock = threading.Lock()  # sub-agents run in threads; ask one question at a time

    def needs_approval(self, reasons: list[str]) -> bool:
        if self.policy == "never":
            return False
        if self.policy == "always":
            return True
        return bool(reasons)

    def check(self, kind: str, detail: str, reasons: list[str]) -> tuple[bool, str]:
        if not self.needs_approval(reasons):
            return True, ""
        with self._lock:
            return self.ask(kind, detail, reasons or ["approval policy is 'always'"])

    def ask(self, kind: str, detail: str, reasons: list[str]) -> tuple[bool, str]:
        return False, "denied"


class AllowAll(Approver):
    def __init__(self):
        super().__init__("never")


class TerminalApprover(Approver):
    def __init__(self, policy: str = "ask", t: Callable[..., str] | None = None, interactive: bool | None = None):
        super().__init__(policy)
        self.t = t or (lambda key, **kw: key)
        self.interactive = sys.stdin.isatty() if interactive is None else interactive

    def ask(self, kind, detail, reasons):
        if not self.interactive:
            return False, self.t("approve_denied_noninteractive")
        shown = detail if len(detail) < 600 else detail[:600] + " …"
        try:
            answer = input(self.t("approve_q", kind=kind, detail=shown, reasons=", ".join(reasons)))
        except EOFError:
            answer = ""
        if answer.strip().lower() in ("y", "yes", "نعم", "ن"):
            return True, ""
        return False, "The user declined this action."
