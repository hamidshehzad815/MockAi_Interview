"""Settings chosen on the Settings screen.

- Plain choices (provider, model, server address) go in `settings.json` in the data folder.
- API keys go in the operating system's keychain (macOS Keychain, Windows Credential
  Manager, Secret Service on Linux). If there is no keychain, they go in `secrets.json`
  in the data folder, readable only by the user (mode 0600).
- Saved settings win over `.env` and environment variables, which stay available for
  developers. Keys are never logged and never sent back to the screens in full.
"""

import json
import logging
import os
from pathlib import Path
from typing import Literal

import keyring
import keyring.backend
import keyring.errors
from pydantic import BaseModel, SecretStr

from app.core.config import LLMProviderName, Settings, get_settings

logger = logging.getLogger(__name__)

SETTINGS_FILE = "settings.json"
SECRETS_FILE = "secrets.json"
KEYRING_SERVICE = "ai-mock-interviewer"
SecretName = Literal["gemini_api_key", "openai_api_key"]
SECRET_NAMES: tuple[SecretName, ...] = ("gemini_api_key", "openai_api_key")


class SavedSettings(BaseModel):
    """What the user saved (None = not set here, use `.env` or the default)."""

    llm_provider: LLMProviderName | None = None
    gemini_model: str | None = None
    openai_base_url: str | None = None
    openai_model: str | None = None


def _usable_keyring() -> keyring.backend.KeyringBackend | None:
    backend = keyring.get_keyring()
    name = type(backend).__module__ + "." + type(backend).__name__
    if "fail" in name or "null" in name or getattr(backend, "priority", 0) <= 0:
        return None
    return backend


class UserSettingsStore:
    def __init__(self, data_dir: Path, *, use_keychain: bool = True) -> None:
        self.data_dir = data_dir
        self._keyring = _usable_keyring() if use_keychain else None

    @property
    def keychain(self) -> bool:
        """True if keys are kept in the operating system's keychain."""
        return self._keyring is not None

    # --- plain settings ---------------------------------------------------------

    def load(self) -> SavedSettings:
        path = self.data_dir / SETTINGS_FILE
        if not path.is_file():
            return SavedSettings()
        try:
            return SavedSettings.model_validate_json(path.read_text(encoding="utf-8"))
        except ValueError:
            logger.warning("settings file is unreadable; using defaults")
            return SavedSettings()

    def save(self, saved: SavedSettings) -> None:
        self._write(self.data_dir / SETTINGS_FILE, saved.model_dump_json(indent=2))

    # --- secrets --------------------------------------------------------------------

    def get_secret(self, name: SecretName) -> str | None:
        if self._keyring is not None:
            try:
                return self._keyring.get_password(KEYRING_SERVICE, name) or None
            except keyring.errors.KeyringError:
                logger.warning("keychain read failed for %s", name)
                return None
        return self._file_secrets().get(name) or None

    def set_secret(self, name: SecretName, value: str | None) -> None:
        """Store `value`, or remove the secret when `value` is None or empty."""
        value = (value or "").strip() or None
        if self._keyring is not None:
            try:
                if value is None:
                    try:
                        self._keyring.delete_password(KEYRING_SERVICE, name)
                    except keyring.errors.PasswordDeleteError:
                        pass  # wasn't there
                else:
                    self._keyring.set_password(KEYRING_SERVICE, name, value)
                return
            except keyring.errors.KeyringError as exc:
                raise RuntimeError("The keychain refused to store the key") from exc
        secrets = self._file_secrets()
        if value is None:
            secrets.pop(name, None)
        else:
            secrets[name] = value
        self._write(self.data_dir / SECRETS_FILE, json.dumps(secrets, indent=2))

    def _file_secrets(self) -> dict[str, str]:
        path = self.data_dir / SECRETS_FILE
        if not path.is_file():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            return {}
        if not isinstance(data, dict):
            return {}
        return {k: v for k, v in data.items() if k in SECRET_NAMES and isinstance(v, str)}

    def _write(self, path: Path, text: str) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp, path)


def apply_saved(base: Settings, store: UserSettingsStore) -> Settings:
    """`base` (from `.env` and the environment) with the saved settings on top."""
    saved = store.load()
    update: dict[str, object] = {
        k: v for k, v in saved.model_dump().items() if v is not None and v != ""
    }
    for name in SECRET_NAMES:
        secret = store.get_secret(name)
        if secret:
            update[name] = SecretStr(secret)
    if "llm_provider" in update:
        update["llm_provider"] = LLMProviderName(update["llm_provider"])
    return base.model_copy(update=update)


def effective_settings() -> Settings:
    """The settings the app runs with (for command-line tools)."""
    base = get_settings()
    return apply_saved(base, UserSettingsStore(base.data_dir))


def key_hint(value: SecretStr | None) -> str | None:
    """'…x9f2': enough to recognise a key, never enough to use it."""
    if value is None:
        return None
    raw = value.get_secret_value()
    return f"…{raw[-4:]}" if len(raw) >= 12 else "…"
