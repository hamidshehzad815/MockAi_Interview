"""get_provider() and the check command, without network."""

import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.llm import GeminiProvider, LLMNotConfigured, LLMRateLimited, get_provider
from app.llm import check as check_module
from app.llm.check import CheckReply, run_check
from app.llm.fake import FakeProvider

FAKE_KEY = "test-key-123-not-real"


def make_settings(**values: object) -> Settings:
    return Settings(_env_file=None, **values)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("GEMINI_API_KEY", "GEMINI_MODEL"):
        monkeypatch.delenv(name, raising=False)


# --- get_provider --------------------------------------------------------------


def test_get_provider_without_key_raises_not_configured() -> None:
    with pytest.raises(LLMNotConfigured, match="GEMINI_API_KEY"):
        get_provider(make_settings())


def test_get_provider_builds_gemini_with_the_configured_model() -> None:
    settings = make_settings(gemini_api_key=SecretStr(FAKE_KEY), gemini_model="gemini-test")
    provider = get_provider(settings)
    assert isinstance(provider, GeminiProvider)
    assert provider.model == "gemini-test"
    assert FAKE_KEY not in repr(provider)


def test_default_model_is_current_flash() -> None:
    assert make_settings().gemini_model == "gemini-3.8-flash"


# --- check command -------------------------------------------------------------


@pytest.mark.anyio
async def test_run_check_reports_model_and_time() -> None:
    provider = FakeProvider(CheckReply(ok=True), model="fake-1")
    message = await run_check(provider)
    assert message.startswith("Fake OK (model fake-1, ")
    assert provider.calls[0].temperature == 0


def test_main_without_key_prints_clear_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(check_module, "effective_settings", make_settings)
    assert check_module.main() == 1
    err = capsys.readouterr().err
    assert "LLM check failed" in err
    assert "GEMINI_API_KEY" in err


def test_main_success_and_failure_never_print_the_key(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        check_module,
        "effective_settings",
        lambda: make_settings(gemini_api_key=SecretStr(FAKE_KEY)),
    )
    responses = iter([FakeProvider(CheckReply(ok=True)), FakeProvider(LLMRateLimited("quota"))])
    monkeypatch.setattr(check_module, "get_provider", lambda _settings, **_: next(responses))

    assert check_module.main() == 0
    assert check_module.main() == 1
    out = capsys.readouterr()
    assert "Fake OK" in out.out
    assert "quota" in out.err
    assert FAKE_KEY not in out.out + out.err


def test_check_uses_a_short_timeout_and_no_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, object] = {}

    def fake_get_provider(_settings: Settings, **options: object) -> FakeProvider:
        seen.update(options)
        return FakeProvider(CheckReply(ok=True))

    monkeypatch.setattr(
        check_module,
        "effective_settings",
        lambda: make_settings(gemini_api_key=SecretStr(FAKE_KEY)),
    )
    monkeypatch.setattr(check_module, "get_provider", fake_get_provider)
    assert check_module.main() == 0
    assert seen == {"timeout_s": 20.0, "transient_retries": 0}


def test_get_provider_passes_timeout_and_retries() -> None:
    settings = make_settings(gemini_api_key=SecretStr(FAKE_KEY))
    provider = get_provider(settings, timeout_s=5, transient_retries=0)
    assert provider._timeout_s == 5
    assert provider._transient_retries == 0
    default = get_provider(settings)
    assert default._timeout_s == 45.0
    assert default._transient_retries == 2
