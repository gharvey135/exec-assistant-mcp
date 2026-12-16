"""Where OAuth tokens live: the OS keyring by default, or a file outside the repo.

Tokens are never written to the working tree. If ``EXEC_ASSISTANT_TOKEN_PATH``
points inside the current project directory we refuse, so a token cannot end
up in a commit by accident.
"""

from __future__ import annotations

import os
from pathlib import Path

SERVICE = "exec-assistant-mcp"


class TokenStoreError(Exception):
    pass


class FileTokenStore:
    def __init__(self, path: str | Path, project_root: str | Path | None = None) -> None:
        self.path = Path(path).expanduser().resolve()
        root = Path(project_root or os.getcwd()).resolve()
        if root == self.path or root in self.path.parents:
            raise TokenStoreError(f"Refusing to store tokens inside the project directory ({root}). Use a path outside it.")

    def load(self, key: str) -> str | None:
        target = self.path / key
        return target.read_text() if target.exists() else None

    def save(self, key: str, value: str) -> None:
        self.path.mkdir(parents=True, exist_ok=True, mode=0o700)
        target = self.path / key
        target.write_text(value)
        target.chmod(0o600)


class KeyringTokenStore:
    def __init__(self) -> None:
        try:
            import keyring
        except ImportError as exc:  # pragma: no cover - depends on optional extra
            raise TokenStoreError("Install the 'real' extra (pip install '.[real]') or set EXEC_ASSISTANT_TOKEN_PATH.") from exc
        self._keyring = keyring

    def load(self, key: str) -> str | None:
        return self._keyring.get_password(SERVICE, key)

    def save(self, key: str, value: str) -> None:
        self._keyring.set_password(SERVICE, key, value)


def default_store() -> FileTokenStore | KeyringTokenStore:
    path = os.environ.get("EXEC_ASSISTANT_TOKEN_PATH")
    return FileTokenStore(path) if path else KeyringTokenStore()
