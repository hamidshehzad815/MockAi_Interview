"""Settings saved from the Settings screen (in-memory keychain, temporary folder)."""

import stat
from pathlib import Path

from conftest import MemoryKeyring
from pydantic import SecretStr

from app.core.config import LLMProviderName, Settings
from app.core.user_settings import (
    KEYRING_SERVICE,
    SavedSettings,
    UserSettingsStore,
    apply_saved,
    key_hint,
)


def base(tmp_path: Path, **values: object) -> Settings:
    return Settings(_env_file=None, data_dir=tmp_path, **values)


def test_nothing_saved_keeps_the_env_settings(tmp_path: Path) -> None:
    store = UserSettingsStore(tmp_path)
    settings = apply_saved(base(tmp_path, gemini_api_key="env-key"), store)
    assert settings.gemini_api_key.get_secret_value() == "env-key"
    assert settings.llm_provider is LLMProviderName.GEMINI


def test_saved_settings_and_keys_win_over_env(
    tmp_path: Path, memory_keychain: MemoryKeyring
) -> None:
    store = UserSettingsStore(tmp_path)
    store.save(SavedSettings(llm_provider="openai_compatible", openai_model="qwen3:8b"))
    store.set_secret("openai_api_key", "  sk-saved-key-1234  ")
    store.set_secret("gemini_api_key", "saved-gemini-key-abcd")
    assert store.keychain

    settings = apply_saved(base(tmp_path, gemini_api_key="env-key"), store)
    assert settings.llm_provider is LLMProviderName.OPENAI_COMPATIBLE
    assert settings.openai_model == "qwen3:8b" and settings.llm_configured
    assert settings.gemini_api_key.get_secret_value() == "saved-gemini-key-abcd"
    assert settings.openai_api_key.get_secret_value() == "sk-saved-key-1234"  # trimmed

    # keys live in the keychain, never in the settings file
    assert memory_keychain.items[(KEYRING_SERVICE, "openai_api_key")] == "sk-saved-key-1234"
    text = (tmp_path / "settings.json").read_text()
    assert "sk-saved" not in text and "qwen3:8b" in text
    assert not (tmp_path / "secrets.json").exists()


def test_removing_a_key(tmp_path: Path) -> None:
    store = UserSettingsStore(tmp_path)
    store.set_secret("gemini_api_key", "saved-gemini-key-abcd")
    store.set_secret("gemini_api_key", "")
    store.set_secret("gemini_api_key", None)  # removing twice is fine
    assert store.get_secret("gemini_api_key") is None


def test_without_a_keychain_keys_go_in_a_private_file(tmp_path: Path) -> None:
    store = UserSettingsStore(tmp_path, use_keychain=False)
    assert not store.keychain
    store.set_secret("gemini_api_key", "file-key-123456789")
    path = tmp_path / "secrets.json"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert UserSettingsStore(tmp_path, use_keychain=False).get_secret("gemini_api_key") == (
        "file-key-123456789"
    )
    store.set_secret("gemini_api_key", None)
    assert "file-key" not in path.read_text()


def test_broken_files_fall_back_to_defaults(tmp_path: Path) -> None:
    (tmp_path / "settings.json").write_text("{not json")
    (tmp_path / "secrets.json").write_text("[1, 2]")
    store = UserSettingsStore(tmp_path, use_keychain=False)
    assert store.load() == SavedSettings()
    assert store.get_secret("gemini_api_key") is None


def test_key_hint_shows_only_the_end() -> None:
    assert key_hint(SecretStr("AIzaSyExampleKey9f2x")) == "…9f2x"
    assert key_hint(SecretStr("short")) == "…"
    assert key_hint(None) is None
