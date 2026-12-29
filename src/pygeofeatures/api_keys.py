"""API keys, never written in code: the argument, the source's environment variable, then a JSON file ``{"<key name>": "<key>"}``.

Files read, the first with the key wins: ``API_KEYS_FILE``, ``PYGEOFEATURES_API_KEYS_FILE``, ``~/.config/ptlos/api_keys.json``.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

FILE_ENV_VARS = ("API_KEYS_FILE", "PYGEOFEATURES_API_KEYS_FILE")
STANDARD_PATH = Path.home() / ".config" / "ptlos" / "api_keys.json"


def _read(path: Path) -> dict:
    """The keys of a file; empty when it is missing or unreadable."""
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        logger.warning("API keys file %s not read: %s", path, exc)
        return {}
    return data if isinstance(data, dict) else {}


def resolve_api_key(name: str, env_var: Optional[str] = None, explicit: Optional[str] = None) -> Optional[str]:
    """The key of a source.

    Args:
        name: Key name in the files.
        env_var: Environment variable read first.
        explicit: A key given directly (wins).

    Returns:
        The key, or None.
    """
    if explicit:
        return explicit
    if env_var and os.getenv(env_var):
        return os.getenv(env_var)
    for path in (*(Path(os.environ[v]) for v in FILE_ENV_VARS if os.getenv(v)), STANDARD_PATH):
        value = _read(path).get(name)
        if value:
            return str(value)
    return None


def save_api_key(name: str, key: str, path: Optional[Path] = None) -> Path:
    """Store a key, keeping the others (file readable only by the user).

    Args:
        name: Key name.
        key: The key.
        path: Keys file; default ``STANDARD_PATH``.

    Returns:
        The keys file.
    """
    path = Path(path) if path else STANDARD_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    keys = {**_read(path), name: key}
    path.touch(mode=0o600, exist_ok=True)
    path.write_text(json.dumps(keys, indent=1), encoding="utf-8")
    path.chmod(0o600)
    return path
