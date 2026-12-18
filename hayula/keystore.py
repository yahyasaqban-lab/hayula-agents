"""API key storage.

Lookup order: environment variable -> OS keychain (if `keyring` is installed)
-> ~/hayula-agents/secrets.env (mode 600) -> legacy `model.api_key` in the
config file (still honoured, with a warning, so old installs keep working).
"""

from __future__ import annotations

import os
import stat
import sys
from pathlib import Path

from hayula.config import PROVIDERS, hayula_home

SERVICE = "hayula-agents"
_warned_legacy = False


def _keyring():
    try:
        import keyring  # type: ignore

        keyring.get_keyring()
        return keyring
    except Exception:
        return None


def secrets_file() -> Path:
    return hayula_home() / "secrets.env"


def _read_file() -> dict[str, str]:
    p = secrets_file()
    out: dict[str, str] = {}
    if not p.is_file():
        return out
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def _write_file(values: dict[str, str]) -> None:
    p = secrets_file()
    p.parent.mkdir(parents=True, exist_ok=True)
    body = "# Hayula Agents API keys. Keep this file private.\n" + "".join(f"{k}={v}\n" for k, v in values.items())
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(body)
    if sys.platform != "win32":
        os.chmod(p, stat.S_IRUSR | stat.S_IWUSR)


def env_name(provider: str) -> str | None:
    return PROVIDERS.get(provider, {}).get("env")


def get_api_key(provider: str, cfg: dict | None = None) -> str | None:
    global _warned_legacy
    env = env_name(provider)
    if env and os.environ.get(env):
        return os.environ[env]
    if provider == "gemini" and os.environ.get("GOOGLE_API_KEY"):
        return os.environ["GOOGLE_API_KEY"]
    kr = _keyring()
    if kr:
        try:
            val = kr.get_password(SERVICE, provider)
            if val:
                return val
        except Exception:
            pass
    if env:
        val = _read_file().get(env)
        if val:
            return val
    legacy = (cfg or {}).get("model", {}).get("api_key")
    if legacy:
        if not _warned_legacy:
            print(
                "warning: an API key is stored in plain text in your config file. "
                "Run `hayula setup` to move it to secure storage.",
                file=sys.stderr,
            )
            _warned_legacy = True
        return legacy
    return None


def set_api_key(provider: str, key: str) -> str:
    """Store a key. Returns where it went ('keychain' or the secrets file path)."""
    kr = _keyring()
    if kr:
        try:
            kr.set_password(SERVICE, provider, key)
            return "keychain"
        except Exception:
            pass
    env = env_name(provider)
    if not env:
        raise ValueError(f"Provider {provider!r} does not use an API key")
    values = _read_file()
    values[env] = key
    _write_file(values)
    return str(secrets_file())


def has_api_key(provider: str, cfg: dict | None = None) -> bool:
    return bool(get_api_key(provider, cfg))
