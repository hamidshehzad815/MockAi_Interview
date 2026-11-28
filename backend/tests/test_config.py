from pathlib import Path

import pytest

from app.core.config import REPO_ROOT, Settings

FAKE_KEY = "test-key-123-not-real"
SETTING_VARS = ["GEMINI_API_KEY", "GEMINI_MODEL", "DATA_DIR", "HOST", "PORT"]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make sure the developer's own shell variables don't leak into the tests."""
    for name in SETTING_VARS:
        monkeypatch.delenv(name, raising=False)


def make_settings(**kwargs: object) -> Settings:
    # _env_file=None: don't read the real `.env` on this machine.
    return Settings(_env_file=None, **kwargs)


def test_defaults_without_any_config() -> None:
    s = make_settings()
    assert s.gemini_api_key is None
    assert s.llm_configured is False
    assert s.host == "127.0.0.1"
    assert s.port == 8000
    assert s.data_dir == REPO_ROOT / "data"


def test_values_load_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_KEY)
    monkeypatch.setenv("GEMINI_MODEL", "some-model")
    monkeypatch.setenv("PORT", "9000")
    s = make_settings()
    assert s.llm_configured is True
    assert s.gemini_api_key is not None
    assert s.gemini_api_key.get_secret_value() == FAKE_KEY
    assert s.gemini_model == "some-model"
    assert s.port == 9000


def test_values_load_from_env_file(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(f"GEMINI_API_KEY={FAKE_KEY}\n")
    s = Settings(_env_file=env_file)
    assert s.llm_configured is True


def test_blank_key_counts_as_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "   ")
    assert make_settings().llm_configured is False


def test_key_never_shown_when_settings_are_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_KEY)
    s = make_settings()
    assert FAKE_KEY not in repr(s)
    assert FAKE_KEY not in str(s)
    assert FAKE_KEY not in s.model_dump_json()


def test_relative_data_dir_is_relative_to_repo_root(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_DIR", "my-data")
    assert make_settings().data_dir == REPO_ROOT / "my-data"
