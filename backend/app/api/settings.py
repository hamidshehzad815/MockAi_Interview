"""The Settings screen: choose the model and enter API keys without editing `.env`.

Keys are stored in the operating system's keychain and never sent back in full: the
screen only sees whether a key is set, where it comes from, and its last 4 characters.
"""

from typing import Annotated, Literal

import httpx2
from fastapi import APIRouter
from pydantic import BaseModel, Field, SecretStr, StringConstraints

from app.api.services import ServicesDep
from app.core.config import LLMProviderName, Settings
from app.core.user_settings import SavedSettings, SecretName, key_hint
from app.llm import LLMError, LLMUnavailable, get_provider
from app.llm.check import CHECK_TIMEOUT_S, run_check

router = APIRouter(prefix="/settings")

MODELS_TIMEOUT_S = 5.0
ModelName = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=200, pattern=r"^[\w.:/@+-]*$")
]
BaseUrl = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=300, pattern=r"^https?://\S+$")
]
# None: keep the saved key; "": remove it. No spaces inside a key.
KeyInput = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=300, pattern=r"^\S*$")
]


class KeyInfo(BaseModel):
    set: bool
    hint: str | None  # "…9f2x"
    source: Literal["app", "env"] | None  # saved in the app, or from .env / environment


class SettingsOut(BaseModel):
    llm_provider: LLMProviderName
    gemini_model: str
    openai_base_url: str
    openai_model: str
    gemini_key: KeyInfo
    openai_key: KeyInfo
    configured: bool
    keychain: bool  # keys are in the OS keychain (else a private file)
    data_dir: str  # where interviews are saved


class SettingsIn(BaseModel):
    llm_provider: LLMProviderName
    gemini_model: ModelName = Field(min_length=1)
    openai_base_url: BaseUrl
    openai_model: ModelName = ""
    gemini_api_key: KeyInput | None = None
    openai_api_key: KeyInput | None = None


class TestOut(BaseModel):
    ok: bool
    message: str


class ModelsIn(BaseModel):
    base_url: BaseUrl
    api_key: KeyInput | None = None  # None: use the saved key


class ModelsOut(BaseModel):
    models: list[str]


def _key_info(services: ServicesDep, name: SecretName) -> KeyInfo:
    effective: SecretStr | None = getattr(services.settings, name)
    if services.user_settings.get_secret(name):
        source: Literal["app", "env"] | None = "app"
    elif getattr(services.base_settings, name) is not None:
        source = "env"
    else:
        source = None
    return KeyInfo(set=effective is not None, hint=key_hint(effective), source=source)


def _out(services: ServicesDep) -> SettingsOut:
    s = services.settings
    return SettingsOut(
        llm_provider=s.llm_provider,
        gemini_model=s.gemini_model,
        openai_base_url=s.openai_base_url,
        openai_model=s.openai_model,
        gemini_key=_key_info(services, "gemini_api_key"),
        openai_key=_key_info(services, "openai_api_key"),
        configured=s.llm_configured,
        keychain=services.user_settings.keychain,
        data_dir=str(services.base_settings.data_dir),
    )


def _candidate(services: ServicesDep, body: SettingsIn) -> Settings:
    """The settings as they would be with `body` applied (not saved)."""
    update: dict[str, object] = {
        "llm_provider": body.llm_provider,
        "gemini_model": body.gemini_model,
        "openai_base_url": body.openai_base_url,
        "openai_model": body.openai_model,
    }
    for name in ("gemini_api_key", "openai_api_key"):
        value = getattr(body, name)
        if value is not None:  # "" means no key
            update[name] = SecretStr(value) if value else None
    return services.settings.model_copy(update=update)


def http_client() -> httpx2.AsyncClient:
    return httpx2.AsyncClient(timeout=MODELS_TIMEOUT_S)


@router.get("")
def get_settings_view(services: ServicesDep) -> SettingsOut:
    return _out(services)


@router.put("")
def save_settings(services: ServicesDep, body: SettingsIn) -> SettingsOut:
    store = services.user_settings
    store.save(
        SavedSettings(
            llm_provider=body.llm_provider,
            gemini_model=body.gemini_model,
            openai_base_url=body.openai_base_url,
            openai_model=body.openai_model or None,
        )
    )
    for name in ("gemini_api_key", "openai_api_key"):
        value = getattr(body, name)
        if value is not None:
            store.set_secret(name, value)  # "" removes it
    services.reload()
    return _out(services)


@router.post("/test")
async def test_settings(services: ServicesDep, body: SettingsIn) -> TestOut:
    """One tiny request with these settings (saved or not)."""
    try:
        provider = get_provider(
            _candidate(services, body), timeout_s=CHECK_TIMEOUT_S, transient_retries=0
        )
        return TestOut(ok=True, message=await run_check(provider))
    except LLMError as exc:
        return TestOut(ok=False, message=str(exc))


@router.post("/models")
async def list_models(services: ServicesDep, body: ModelsIn) -> ModelsOut:
    """The models an OpenAI-compatible server offers (e.g. what Ollama has pulled)."""
    key = body.api_key
    if key is None:
        saved = services.settings.openai_api_key
        key = saved.get_secret_value() if saved else ""
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    url = body.base_url.rstrip("/") + "/models"
    try:
        async with http_client() as client:
            response = await client.get(url, headers=headers)
    except httpx2.HTTPError as exc:
        raise LLMUnavailable(
            f"Could not reach {body.base_url}. Is the server (for example Ollama) running?"
        ) from exc
    if response.status_code >= 400:
        raise LLMUnavailable(f"The server answered with an error ({response.status_code})")
    try:
        items = response.json().get("data", [])
        models = sorted({str(m["id"]) for m in items if isinstance(m, dict) and m.get("id")})
    except (ValueError, AttributeError) as exc:
        raise LLMUnavailable("The server's model list had an unexpected shape") from exc
    return ModelsOut(models=models)
